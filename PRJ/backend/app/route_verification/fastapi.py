"""Static FastAPI routes. Only unconditional module-level declarations are followed."""

import ast
import posixpath
import re
from dataclasses import dataclass, field

from .model import MAX_STEPS, MAX_STRING, Route, normalize_path

VERBS = {"get", "post", "put", "patch", "delete"}
CONVERTERS = {"int", "str", "float", "uuid"}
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


def _collect_bindings(module: Module):
    def bind(name):
        module.bindings[name] = module.bindings.get(name, 0) + 1

    for node in _module_scope(module.tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            bind(node.name)
        elif isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Store, ast.Del)):
            bind(node.id)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            for alias in node.names:
                if alias.name == "*":
                    raise Unresolved  # may replace any name
                bind(alias.asname or alias.name.split(".")[0])
        elif isinstance(node, (ast.ExceptHandler, ast.MatchAs, ast.MatchStar)) and node.name:
            bind(node.name)
    for node in ast.walk(module.tree):
        if isinstance(node, ast.Global):
            module.changed.update(node.names)
        elif isinstance(node, ast.Attribute) and isinstance(node.ctx, (ast.Store, ast.Del)):
            target = node.value
            while isinstance(target, ast.Attribute):
                target = target.value
            if isinstance(target, ast.Name):
                module.changed.add(target.id)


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
        self.blocked_names: set[str] = set()
        self.steps = 0
        self.cycles: dict[tuple[str, str], bool] = {}
        self._find_mounts()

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

    def _find_mounts(self):
        # A mounted app's real path has another prefix, so it is never used as a root app.
        for path, module in self.modules.items():
            aliases = {a.asname: a.name for n in ast.walk(module.tree) if isinstance(n, ast.ImportFrom)
                       for a in n.names if a.asname}
            for call in ast.walk(module.tree):
                if not isinstance(call, ast.Call):
                    continue
                name = getattr(call.func, "attr", getattr(call.func, "id", ""))
                if name not in ("mount", "Mount"):
                    continue
                for value in [*call.args, *(k.value for k in call.keywords)]:
                    for node in ast.walk(value):
                        if not isinstance(node, (ast.Name, ast.Attribute)):
                            continue
                        target = self.find(path, node)
                        if target:
                            self.blocked.add(target)
                        else:
                            raw = node.id if isinstance(node, ast.Name) else node.attr
                            self.blocked_names |= {raw, aliases.get(raw, raw)}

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
            self.steps += 1
            if self.steps > MAX_STEPS:
                raise RuntimeError("too many route steps")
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
            if kind != "FastAPI" or (path, name) in project.blocked or name in project.blocked_names:
                continue
            for file, event, full in project.collect(path, name, float("inf"), ""):
                cleaned = _clean(full)
                if cleaned:
                    routes.append(Route("fastapi", f"fastapi:{path}:{name}", event.methods, cleaned, file, *event.lines))
    return routes
