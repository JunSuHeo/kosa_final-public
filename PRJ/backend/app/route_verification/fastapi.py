"""Static FastAPI routes. Only unconditional module-level declarations are followed."""

import ast
import posixpath
import re
from collections import Counter
from dataclasses import dataclass, field

from .model import MAX_STEPS, MAX_STRING, Route, normalize_path

VERBS = {"get", "post", "put", "patch", "delete"}
CONVERTERS = {"int", "str", "float", "uuid"}
MOUNTS = {"mount", "Mount"}
# Calling these on an app never hands the app itself to other code.
APP_METHODS = VERBS | MOUNTS | {"api_route", "include_router", "add_middleware", "middleware", "exception_handler",
                                "add_exception_handler", "on_event", "websocket", "head", "options"}
BY_NAME = {"getattr", "attrgetter", "methodcaller", "__getattribute__"}
STATIC_FILES = {(package, 0, "StaticFiles") for package in ("fastapi.staticfiles", "starlette.staticfiles")}
SCOPES = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)


class Unresolved(Exception):
    pass


@dataclass
class Event:
    index: int
    owner: str
    path: str  # route path or include prefix
    methods: frozenset[str] = frozenset()
    lines: tuple[int, int] = (0, 0)
    child: ast.expr | None = None


@dataclass
class Module:
    path: str
    tree: ast.Module
    bindings: dict[str, int] = field(default_factory=dict)
    changed: set[str] = field(default_factory=set)
    constants: dict[str, ast.expr] = field(default_factory=dict)
    values: dict[str, str | None] = field(default_factory=dict)
    # name -> (dotted module, relative level, imported attribute or None)
    imports: dict[str, tuple[str, int, str | None]] = field(default_factory=dict)
    objects: dict[str, tuple[str, str]] = field(default_factory=dict)  # name -> (class, prefix)
    events: list[Event] = field(default_factory=list)

    def usable(self, name: str) -> bool:
        return self.bindings.get(name) == 1 and name not in self.changed


def _is_test(path: str) -> bool:
    *folders, name = path.split("/")
    return bool({"test", "tests"} & set(folders)) or name.startswith(("test_", "conftest")) or name.endswith("_test.py")


def _module_scope(tree):
    """Nodes that run at module level; function and class bodies only bind their own name."""
    stack = list(tree.body)
    while stack:
        node = stack.pop()
        yield node
        if not isinstance(node, SCOPES):
            stack.extend(ast.iter_child_nodes(node))


def _string(module: Module, node) -> str:
    value = None
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        value = node.value
    elif isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        value = _string(module, node.left) + _string(module, node.right)
    elif isinstance(node, ast.Name) and module.usable(node.id):
        if node.id not in module.values and node.id in module.constants:
            module.values[node.id] = None  # unresolved while in progress, so cycles stop here
            module.values[node.id] = _string(module, module.constants[node.id])
        value = module.values.get(node.id)
    if value is None or len(value) > MAX_STRING:
        raise Unresolved
    return value


def _keywords(call: ast.Call) -> dict[str, ast.expr]:
    if any(k.arg is None for k in call.keywords) or any(isinstance(a, ast.Starred) for a in call.args):
        raise Unresolved
    return {k.arg: k.value for k in call.keywords}


def _prefix(module: Module, keywords: dict[str, ast.expr]) -> str:
    prefix = _string(module, keywords["prefix"]) if "prefix" in keywords else ""
    if prefix and (not prefix.startswith("/") or prefix.endswith("/")):
        raise Unresolved
    return prefix


def _fastapi_class(module: Module, node) -> str | None:
    name = None
    if isinstance(node, ast.Name) and module.usable(node.id):
        dotted, level, name = module.imports.get(node.id, ("", 0, None))
    elif isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and module.usable(node.value.id):
        dotted, level, attribute = module.imports.get(node.value.id, ("", 0, None))
        name = None if attribute else node.attr
    else:
        return None
    return name if (dotted, level) == ("fastapi", 0) and name in ("FastAPI", "APIRouter") else None


def _bound_names(node) -> list[str]:
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        return [node.name]
    if isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Store, ast.Del)):
        return [node.id]
    if isinstance(node, (ast.Import, ast.ImportFrom)):
        return [alias.asname or alias.name.split(".")[0] for alias in node.names]
    if isinstance(node, (ast.ExceptHandler, ast.MatchAs, ast.MatchStar)) and node.name:
        return [node.name]
    if isinstance(node, ast.MatchMapping) and node.rest:
        return [node.rest]
    return [node.arg] if isinstance(node, ast.arg) else []


def _collect_bindings(module: Module):
    for node in _module_scope(module.tree):
        for name in _bound_names(node):
            if name == "*":
                raise Unresolved  # may replace any name
            module.bindings[name] = module.bindings.get(name, 0) + 1
    for node in ast.walk(module.tree):
        if isinstance(node, ast.Global):
            module.changed.update(node.names)
        elif isinstance(node, ast.Attribute) and isinstance(node.ctx, (ast.Store, ast.Del)):
            target = node.value
            while isinstance(target, ast.Attribute):
                target = target.value
            if isinstance(target, ast.Name):
                module.changed.add(target.id)


def _function_name(node) -> str | None:
    return getattr(node.func, "id", getattr(node.func, "attr", None)) if isinstance(node, ast.Call) else None


def _receivers(tree: ast.Module) -> dict[str, dict[str, bool]]:
    """function -> parameter -> True when the function only calls methods on it and never keeps or returns it."""
    result = {}
    for function in tree.body:
        if not isinstance(function, (ast.FunctionDef, ast.AsyncFunctionDef)) or function.decorator_list:
            continue
        loads, safe = Counter(), Counter()
        for node in ast.walk(function):
            owner = None
            if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
                loads[node.id] += 1
            elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in APP_METHODS:
                owner = node.func.value
            elif isinstance(node, ast.Expr) and isinstance(node.value, ast.Call):
                lookup = node.value.func  # getattr(app, name)(...) with its result unused
                if _function_name(lookup) == "getattr" and isinstance(lookup.func, ast.Name) and lookup.args:
                    owner = lookup.args[0]
            if isinstance(owner, ast.Name):
                safe[owner.id] += 1
        result[function.name] = {a.arg: loads[a.arg] == safe[a.arg]
                                 for a in (*function.args.posonlyargs, *function.args.args)}
    return result


def _looks_like_mount(call: ast.Call) -> bool:
    """mount() needs a path and an app; a literal path is empty or starts with a slash."""
    if any(isinstance(a, ast.Starred) for a in call.args) or any(k.arg is None for k in call.keywords):
        return True
    if not 2 <= len(call.args) + len(call.keywords) <= 4:
        return False
    if {k.arg for k in call.keywords} - {"path", "app", "name", "routes"}:
        return False
    path = call.args[0] if call.args else None
    return not isinstance(path, ast.Constant) or isinstance(path.value, str) and path.value[:1] in ("", "/")


def _route(module: Module, index: int, function, decorator) -> Event | None:
    if not (isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Attribute)
            and isinstance(decorator.func.value, ast.Name)
            and decorator.func.attr in VERBS | {"api_route"}):
        return None
    keywords = _keywords(decorator)
    path = decorator.args[0] if decorator.args else keywords.get("path")
    if path is None:
        raise Unresolved
    methods = {decorator.func.attr.upper()}
    if decorator.func.attr == "api_route":
        value = keywords.get("methods")
        if not isinstance(value, (ast.List, ast.Tuple, ast.Set)):
            raise Unresolved
        methods = {_string(module, item).upper() for item in value.elts}
    return Event(index, decorator.func.value.id, _string(module, path), frozenset(methods),
                 (min(d.lineno for d in function.decorator_list), function.end_lineno))


def _read(path: str, text: str) -> Module:
    module = Module(path, ast.parse(text))
    _collect_bindings(module)
    for index, node in enumerate(module.tree.body):
        try:
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.asname or "." not in alias.name:
                        module.imports[alias.asname or alias.name] = (alias.name, 0, None)
            elif isinstance(node, ast.ImportFrom):
                for alias in node.names:
                    module.imports[alias.asname or alias.name] = (node.module or "", node.level, alias.name)
            elif isinstance(node, (ast.Assign, ast.AnnAssign)):
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                if len(targets) != 1 or not isinstance(targets[0], ast.Name) or node.value is None:
                    continue
                name, value = targets[0].id, node.value
                kind = _fastapi_class(module, value.func) if isinstance(value, ast.Call) else None
                if not kind:
                    module.constants[name] = value
                elif module.usable(name):
                    keywords = _keywords(value)
                    if value.args:
                        raise Unresolved
                    module.objects[name] = (kind, _prefix(module, keywords) if kind == "APIRouter" else "")
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                for decorator in node.decorator_list:
                    try:
                        event = _route(module, index, node, decorator)
                    except Unresolved:
                        continue
                    if event:
                        module.events.append(event)
            elif (isinstance(node, ast.Expr) and isinstance(node.value, ast.Call)
                    and isinstance(node.value.func, ast.Attribute) and node.value.func.attr == "include_router"
                    and isinstance(node.value.func.value, ast.Name)):
                keywords = _keywords(node.value)
                child = node.value.args[0] if node.value.args else keywords.get("router")
                if child is not None:
                    module.events.append(
                        Event(index, node.value.func.value.id, _prefix(module, keywords), child=child))
        except Unresolved:
            continue
    return module


class _Project:
    def __init__(self, files: dict[str, str]):
        self.modules: dict[str, Module] = {}
        self.paths = {path for path in files if path.endswith(".py") and not _is_test(path)}
        for path in self.paths:
            try:
                self.modules[path] = _read(path, files[path])
            except (SyntaxError, ValueError, RecursionError, MemoryError, Unresolved):
                continue
        self.blocked: set[tuple[str, str]] = set()
        self.steps = 0
        self.cycles: dict[tuple[str, str], bool] = {}
        self.unknown_mount = False
        self.unknown_lookup = self.mount_text = False
        self.used: dict[str, set[str]] = {}  # file -> names used as values
        self.shared: set[str] = set()  # names other files can reach
        for path in self.paths:
            self._read_mounts(path, files[path])
        # A lookup kept in a variable is called later, so a "mount" string may be its name.
        self.unknown_mount |= self.unknown_lookup and self.mount_text

    def _step(self):
        self.steps += 1
        if self.steps > MAX_STEPS:
            raise RuntimeError("too many route steps")

    def file(self, current: str, dotted: str, level: int) -> str | None:
        folder = posixpath.dirname(current)
        roots = [folder]
        if level:
            for _ in range(level - 1):
                if not folder:
                    return None
                folder = posixpath.dirname(folder)
            roots = [folder]
        else:
            while folder:
                folder = posixpath.dirname(folder)
                roots.append(folder)
        relative = dotted.replace(".", "/")
        found = set()
        for base in roots:
            stem = posixpath.join(base, relative) if relative else base
            names = [posixpath.join(stem, "__init__.py")] + ([stem + ".py"] if relative else [])
            found.update(name for name in names if name in self.paths)
        return found.pop() if len(found) == 1 else None

    def submodule(self, current: str, imported: tuple[str, int, str | None]) -> str | None:
        dotted, level, name = imported
        return self.file(current, dotted if name is None else f"{dotted}.{name}" if dotted else name, level)

    def find(self, path: str | None, node, seen=()) -> tuple[str, str] | None:
        """Resolve an expression to the file and name of a FastAPI or APIRouter object."""
        self._step()
        module = self.modules.get(path or "")
        if module is None:
            return None
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
            imported = module.imports.get(node.value.id)
            if not imported or not module.usable(node.value.id):
                return None
            return self.find(self.submodule(path, imported), ast.Name(node.attr), seen)
        if not isinstance(node, ast.Name) or not module.usable(node.id) or (path, node.id) in seen:
            return None
        if node.id in module.objects:
            return path, node.id
        imported = module.imports.get(node.id)
        if not imported or imported[2] is None:
            return None
        return self.find(self.file(path, imported[0], imported[1]), ast.Name(imported[2]), (*seen, (path, node.id)))

    def is_root(self, path: str, name: str) -> bool:
        """A mounted app's real path has another prefix. An unknown mount may hold any app used as a value."""
        return (path, name) not in self.blocked and not (
            self.unknown_mount and (name in self.used[path] or name in self.shared))

    def _read_mounts(self, path: str, text: str):
        module = self.modules.get(path)
        if module is None:
            words = set(re.findall(r"\w+", text))
            self.unknown_mount |= bool(words & MOUNTS)
            self.shared |= words
            return
        bound = Counter(name for node in ast.walk(module.tree) for name in _bound_names(node))
        receivers = _receivers(module.tree)
        calls, called, used = [], set(), self.used.setdefault(path, set())
        for node in ast.walk(module.tree):  # visits a call before its function name
            name = getattr(node, "id", getattr(node, "attr", None))
            if isinstance(node, ast.Call):
                function = _function_name(node)
                if function in MOUNTS:
                    calls.append(node)
                    called.add(id(node.func))
                elif function in BY_NAME:
                    self.unknown_mount |= self._may_name_mount(module, bound, node)
                elif _function_name(node.func) in ("getattr", "__getattribute__") and _looks_like_mount(node):
                    self.unknown_mount |= self._may_name_mount(module, bound, node.func, invoked=True)
                if isinstance(node.func, ast.Attribute) and function in APP_METHODS:
                    called.add(id(node.func.value))
                if (isinstance(node.func, ast.Name) and bound[function] == 1 and function in receivers
                        and not any(isinstance(a, ast.Starred) for a in node.args)):
                    passed = [*zip(receivers[function], node.args), *((k.arg, k.value) for k in node.keywords)]
                    called |= {id(value) for param, value in passed if receivers[function].get(param)}
            elif isinstance(node, ast.alias):
                self.shared.add(node.name)
                self.unknown_mount |= node.name.split(".")[-1] in MOUNTS and node.asname not in (None, node.name)
            elif isinstance(node, ast.Subscript):
                # vars(app)["mount"] and app.__dict__["mount"]
                owner = node.value.func if isinstance(node.value, ast.Call) else node.value
                if getattr(owner, "id", getattr(owner, "attr", None)) in ("vars", "__dict__"):
                    self.unknown_mount |= isinstance(node.slice, ast.Constant) and node.slice.value in MOUNTS
            elif isinstance(node, ast.Constant) and isinstance(node.value, str):
                self.mount_text |= node.value in MOUNTS
                # globals()["app"] or "package.main:app"
                self.shared.add(node.value[max(node.value.rfind(":"), node.value.rfind(".")) + 1:])
            elif name and id(node) not in called and isinstance(node.ctx, ast.Load):
                self.unknown_mount |= name in MOUNTS
                (used if isinstance(node, ast.Name) else self.shared).add(name)
        for call in calls:
            try:
                self.unknown_mount |= not self._read_mount(module, bound, call)
            except Unresolved:
                self.unknown_mount = True

    def _may_name_mount(self, module: Module, bound: Counter, call: ast.Call, invoked=False) -> bool:
        if getattr(call.func, "id", None) == "getattr":
            owner, names = call.args[:1], call.args[1:2] or call.args
        else:
            owner, names = [getattr(call.func, "value", call.func)], call.args
        for name in names:
            try:
                text = _string(module, name)  # rejects nested calls, so the walk below stays small
                if any(isinstance(n, ast.Name) and bound[n.id] != 1 for n in ast.walk(name)):
                    raise Unresolved  # a parameter or local variable may hide the constant
                if text.split(".")[-1] in MOUNTS:
                    return True
            except Unresolved:
                self.unknown_lookup = True
                if invoked or any(self.find(module.path, item) or _fastapi_class(module, item) for item in owner):
                    return True
        return False

    def _read_mount(self, module: Module, bound: Counter, call: ast.Call) -> bool:
        keywords = _keywords(call)
        prefix = call.args[0] if call.args else keywords.get("path")
        if isinstance(prefix, ast.Constant) and str(prefix.value).startswith(("http://", "https://")):
            return True  # requests.Session.mount
        app = call.args[1] if len(call.args) > 1 else keywords.get("app")
        if len(call.args) > 3 or set(keywords) - {"path", "app", "name"}:
            return False

        def single(node):
            # One binding in the whole file, so no parameter or local variable can hide the module-level name.
            return isinstance(node, ast.Name) and module.usable(node.id) and bound[node.id] == 1

        if single(app.value if isinstance(app, ast.Attribute) else app):
            target = self.find(module.path, app)
            if target:
                self.blocked.add(target)
                return True
            if isinstance(app, ast.Name):
                app = module.constants.get(app.id)
        return isinstance(app, ast.Call) and single(app.func) and module.imports.get(app.func.id) in STATIC_FILES

    def imports_back(self, start: str, target: str) -> bool:
        if (start, target) not in self.cycles:
            self.cycles[start, target] = self._imports_back(start, target)
        return self.cycles[start, target]

    def _imports_back(self, start: str, target: str) -> bool:
        seen, stack = set(), [start]
        while stack:
            path = stack.pop()
            if path in seen or path not in self.modules:
                continue
            seen.add(path)
            for node in _module_scope(self.modules[path].tree):
                found = []
                if isinstance(node, ast.Import):
                    found = [self.file(path, a.name, 0) for a in node.names]
                elif isinstance(node, ast.ImportFrom):
                    base = (node.module or "", node.level)
                    found = [self.file(path, *base)] + [self.submodule(path, (*base, a.name)) for a in node.names]
                if target in found:
                    return True
                stack.extend(item for item in found if item)
        return False

    def collect(self, path: str, name: str, limit: float, prefix: str, parents=()):
        """Yield (file, event, full path). Later same-file declarations are not part of an earlier include."""
        if (path, name) in parents:
            return
        module = self.modules[path]
        prefix += module.objects[name][1]
        if len(prefix) > MAX_STRING:
            return
        for event in module.events:
            self._step()
            if event.owner != name or event.index >= limit:
                continue
            if event.child is None:
                yield path, event, prefix + event.path
                continue
            child = self.find(path, event.child)
            if not child or self.modules[child[0]].objects[child[1]][0] != "APIRouter":
                continue
            if child[0] != path and self.imports_back(child[0], path):
                continue
            yield from self.collect(*child, event.index if child[0] == path else float("inf"),
                                    prefix + event.path, (*parents, (path, name)))


def _clean(path: str) -> str | None:
    for converter in re.findall(r"\{[^{}:]*:([^{}]*)\}", path):
        if converter not in CONVERTERS:
            return None
    path = re.sub(r"\{([^{}:]*):[^{}]*\}", r"{\1}", path)
    return path if path.startswith("/") and normalize_path(path) is not None else None


def extract_fastapi(files: dict[str, str]) -> list[Route]:
    project = _Project(files)
    routes = []
    for path, module in project.modules.items():
        for name, (kind, _) in module.objects.items():
            if kind != "FastAPI" or not project.is_root(path, name):
                continue
            for file, event, full in project.collect(path, name, float("inf"), ""):
                cleaned = _clean(full)
                if cleaned:
                    routes.append(Route("fastapi", f"fastapi:{path}:{name}", event.methods, cleaned, file, *event.lines))
    return routes
