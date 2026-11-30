"""Conservative Java controller extraction. Anything that cannot be resolved statically is left out."""

import json
import re
from dataclasses import dataclass
from typing import Literal

import tree_sitter_java
from tree_sitter import Language, Parser

from .model import MAX_STEPS, MAX_STRING, normalize_path

LANGUAGE = Language(tree_sitter_java.language())
WEB = "org.springframework.web.bind.annotation."
CONTROLLER = "org.springframework.stereotype.Controller"
REST_CONTROLLER = WEB + "RestController"
BOOT = "org.springframework.boot.autoconfigure.SpringBootApplication"
MODEL_AND_VIEW = "org.springframework.web.servlet.ModelAndView"
BODY_TYPES = {"org.springframework.http.ResponseEntity", "org.springframework.http.HttpEntity"}
VERBS = {"GET", "POST", "PUT", "PATCH", "DELETE"}
REQUEST_METHODS = VERBS | {"HEAD", "OPTIONS", "TRACE"}
SHORTCUTS = {f"{WEB}{verb.title()}Mapping": verb for verb in VERBS}
MAPPINGS = {WEB + "RequestMapping", *SHORTCUTS}
KNOWN = {CONTROLLER, REST_CONTROLLER, BOOT, MODEL_AND_VIEW, WEB + "ResponseBody", *BODY_TYPES, *MAPPINGS}
UNSAFE_BOOT = ("addPathPrefix", "RequestMappingHandlerMapping", "WebMvcRegistrations", "ComponentScan",
               "scanBasePackageClasses")
# Other stereotypes may be excluded by XML filters, so a class with both is ambiguous.
EXCLUDING = {"Profile", "FeignClient", "Service", "Repository"}


class Unresolved(Exception):
    pass


@dataclass(frozen=True)
class JavaMapping:
    methods: frozenset[str] | None
    path: str
    start_line: int
    end_line: int
    response: Literal["body", "json_view", "unknown"]


@dataclass(frozen=True)
class JavaController:
    module: str
    package: str
    file: str
    rest: bool
    mappings: tuple[JavaMapping, ...]


@dataclass(frozen=True)
class BootApp:
    module: str
    package: str
    scan_packages: tuple[str, ...]
    file: str


@dataclass(frozen=True)
class JavaIndex:
    controllers: tuple[JavaController, ...]
    boot_apps: tuple[BootApp, ...]
    unsafe_boot_modules: frozenset[str]


def package_contains(base: str, package: str) -> bool:
    return bool(base) and (package == base or package.startswith(base + "."))


def _module(path: str) -> str | None:
    match = re.match(r"(?:(.*)/)?src/main/java/", path)
    return None if not match or "src/test/" in path or not path.endswith(".java") else match.group(1) or ""


def _text(node) -> str:
    return node.text.decode()


def _children(node) -> list:
    return [n for n in node.named_children if n.type not in ("line_comment", "block_comment")] if node else []


def _walk(node, skip=()):
    stack = [node]
    while stack:
        current = stack.pop()
        yield current
        stack.extend(n for n in _children(current) if n.type not in skip)


class _JavaFile:
    def __init__(self, root, declared: set[tuple[str, str]]):
        self.declared = declared
        self.package = ""
        self.imports: dict[str, str] = {}
        self.wildcards: set[str] = set()
        self.static_methods = False
        self.constants: dict[tuple[str, str], object] = {}
        self.values: dict[tuple[str, str], str | None] = {}
        self.classes = [n for n in _children(root) if n.type == "class_declaration"]
        for node in _children(root):
            if node.type == "package_declaration":
                self.package = _text(_children(node)[-1])
            elif node.type == "import_declaration":
                value = re.sub(r"\s+", " ", _text(node).removeprefix("import").rstrip(";")).strip()
                if value.startswith("static "):
                    self.static_methods |= value.startswith(f"static {WEB}RequestMethod.")
                elif value.endswith(".*"):
                    self.wildcards.add(value[:-2])
                else:
                    self.imports[value.rsplit(".", 1)[-1]] = value
        for cls in self.classes:
            name = _text(cls.child_by_field_name("name"))
            for field in _children(cls.child_by_field_name("body")):
                modifiers = next((n for n in _children(field) if n.type == "modifiers"), None)
                words = {_text(n) for n in modifiers.children} if modifiers else set()
                if field.type == "field_declaration" and {"static", "final"} <= words:
                    for item in field.children_by_field_name("declarator"):
                        value = item.child_by_field_name("value")
                        if value:
                            self.constants[name, _text(item.child_by_field_name("name"))] = value

    def qualified(self, name: str) -> str:
        if "." in name:
            return name
        if name in self.imports:
            return self.imports[name]
        if (self.package, name) in self.declared:
            return f"{self.package}.{name}"
        return next((known for known in KNOWN
                     if known.rsplit(".", 1)[1] == name and known.rsplit(".", 1)[0] in self.wildcards), name)

    def string(self, node, cls: str) -> str:
        value = self._evaluate(node, cls)
        if len(value) > MAX_STRING:
            raise Unresolved
        return value

    def _evaluate(self, node, cls: str) -> str:
        if node.type == "string_literal":
            try:
                value = json.loads(_text(node))
            except ValueError:
                raise Unresolved from None
            if isinstance(value, str):
                return value
        elif node.type == "parenthesized_expression":
            return self.string(_children(node)[0], cls)
        elif node.type == "binary_expression" and _text(node.child_by_field_name("operator")) == "+":
            return (self.string(node.child_by_field_name("left"), cls)
                    + self.string(node.child_by_field_name("right"), cls))
        elif node.type in ("identifier", "field_access"):
            owner, _, name = _text(node).rpartition(".")
            key = (owner or cls, name)
            if key not in self.values and key in self.constants:
                self.values[key] = None  # unresolved while in progress, so cycles stop here
                self.values[key] = self.string(self.constants[key], key[0])
            if self.values.get(key) is not None:
                return self.values[key]
        raise Unresolved

    def annotations(self, node) -> dict[str, list]:
        found: dict[str, list] = {}
        modifiers = next((n for n in _children(node) if n.type == "modifiers"), None)
        for item in _children(modifiers):
            if item.type in ("annotation", "marker_annotation"):
                found.setdefault(self.qualified(_text(item.child_by_field_name("name"))), []).append(item)
        return found


def _arguments(annotation) -> dict[str, list]:
    result = {}
    for item in _children(annotation.child_by_field_name("arguments")):
        key, value = "value", item
        if item.type == "element_value_pair":
            key, value = _text(item.child_by_field_name("key")), item.child_by_field_name("value")
        result[key] = _children(value) if value.type == "element_value_array_initializer" else [value]
    return result


def _mapping(java: _JavaFile, name: str, annotation, cls: str) -> tuple[frozenset[str], list[str]]:
    arguments = _arguments(annotation)
    if "path" in arguments and "value" in arguments:
        raise Unresolved
    paths = [java.string(n, cls) for n in arguments.get("path", arguments.get("value", []))] or [""]
    if any("$" + "{" in path or "#{" in path for path in paths):
        raise Unresolved
    if name in SHORTCUTS:
        return frozenset({SHORTCUTS[name]}), paths
    methods = set()
    for node in arguments.get("method", []):
        owner, _, verb = _text(node).rpartition(".")
        known_owner = owner in ("RequestMethod", WEB + "RequestMethod") or (not owner and java.static_methods)
        if not known_owner or verb not in REQUEST_METHODS:
            raise Unresolved
        methods.add(verb)
    return frozenset(methods), paths


def _combine(base: str, path: str) -> str:
    full = base.rstrip("/") + "/" + path.lstrip("/") if base and path else base or path
    full = "/" + full.lstrip("/") if full else ""
    if not full or "{*" in full or normalize_path(full) is None:
        raise Unresolved
    return full


def _returns_json_view(java: _JavaFile, method, cls: str, return_type: str) -> bool:
    body = method.child_by_field_name("body")
    if body is None or return_type not in (MODEL_AND_VIEW, "String"):
        return False

    def creates_view(node) -> bool:
        if node is None or node.type != "object_creation_expression" or any(n.type == "class_body" for n in _children(node)):
            return False
        arguments = _children(node.child_by_field_name("arguments"))
        return (java.qualified(_text(node.child_by_field_name("type"))) == MODEL_AND_VIEW
                and bool(arguments) and java.string(arguments[0], cls) == "jsonView")

    def safe_local(name: str) -> bool:
        declared = 0
        for node in _walk(body):
            if node.type != "identifier" or _text(node) != name:
                continue
            parent = node.parent
            if parent.type == "variable_declarator" and parent.child_by_field_name("name") == node:
                declared += 1
                if not creates_view(parent.child_by_field_name("value")):
                    return False
            elif parent.type == "method_invocation" and parent.child_by_field_name("object") == node:
                if _text(parent.child_by_field_name("name")) in ("setView", "setViewName", "clear"):
                    return False
            elif parent.type != "return_statement":
                return False
        return declared == 1

    locals_checked: dict[str, bool] = {}
    returns = [n for n in _walk(body, ("lambda_expression", "class_body")) if n.type == "return_statement"]
    try:
        for item in returns:
            value = next(iter(_children(item)), None)
            if value is None:
                return False
            if return_type == "String":
                if java.string(value, cls) != "jsonView":
                    return False
            elif value.type == "identifier":
                name = _text(value)
                if name not in locals_checked:
                    locals_checked[name] = safe_local(name)
                if not locals_checked[name]:
                    return False
            elif not creates_view(value):
                return False
    except Unresolved:
        return False
    return bool(returns)


def _blocked(annotations: dict[str, list], custom: set[str]) -> bool:
    names = {name.rsplit(".", 1)[-1] for name in annotations}
    return bool(names & (EXCLUDING | custom)) or any(name.startswith("Conditional") for name in names)


def _controller(java: _JavaFile, cls, path: str, module: str, custom: set[str]) -> JavaController | None:
    annotations = java.annotations(cls)
    rest = REST_CONTROLLER in annotations
    modifiers = next((n for n in _children(cls) if n.type == "modifiers"), None)
    abstract = modifiers is not None and any(n.type == "abstract" for n in modifiers.children)
    if not (rest or CONTROLLER in annotations) or abstract or _blocked(annotations, custom):
        return None
    name = _text(cls.child_by_field_name("name"))
    class_mappings = annotations.get(WEB + "RequestMapping", [])
    inherits = cls.child_by_field_name("superclass") or cls.child_by_field_name("interfaces")
    if len(class_mappings) > 1 or (not class_mappings and inherits):
        return None
    try:
        class_methods, bases = (_mapping(java, WEB + "RequestMapping", class_mappings[0], name)
                                if class_mappings else (frozenset(), [""]))
    except Unresolved:
        return None
    result = []
    for method in _children(cls.child_by_field_name("body")):
        if method.type != "method_declaration":
            continue
        own = java.annotations(method)
        declared = [(key, item) for key in own if key in MAPPINGS for item in own[key]]
        if len(declared) != 1 or _blocked(own, custom):
            continue
        type_node = method.child_by_field_name("type")
        if type_node.type == "generic_type":
            type_node = _children(type_node)[0]
        return_type = java.qualified(_text(type_node))
        returns_view = return_type.rsplit(".", 1)[-1] in ("ModelAndView", "View")
        if return_type in BODY_TYPES or (
            not returns_view and (rest or WEB + "ResponseBody" in annotations or WEB + "ResponseBody" in own)
        ):
            response = "body"
        else:
            response = "json_view" if _returns_json_view(java, method, name, return_type) else "unknown"
        try:
            methods, paths = _mapping(java, *declared[0], name)
            if len(bases) * len(paths) + len(result) > MAX_STEPS:
                raise Unresolved
            full_paths = {_combine(base, item) for base in bases for item in paths}
        except Unresolved:
            continue
        result += [JavaMapping(class_methods | methods or None, full, method.start_point.row + 1,
                               method.end_point.row + 1, response) for full in sorted(full_paths)]
    return JavaController(module, java.package, path, rest, tuple(result))


def read_java(files: dict[str, str]) -> JavaIndex:
    sources = {path: text for path, text in files.items() if _module(path) is not None}
    declared, custom = set(), set()
    for path, text in sources.items():
        folder, _, filename = path.split("src/main/java/", 1)[1].rpartition("/")
        declared.add((folder.replace("/", "."), filename.removesuffix(".java")))
        if re.search(r"Mapping|Profile|Conditional", text):
            custom.update(re.findall(r"@interface\s+(\w+)", text))
    parser = Parser(LANGUAGE)
    controllers, apps, unsafe = [], [], set()
    for path, text in sources.items():
        module = _module(path)
        if any(word in text for word in UNSAFE_BOOT):
            unsafe.add(module)
        root = parser.parse(text.encode()).root_node
        if root.has_error:
            if "SpringBootApplication" in text:
                unsafe.add(module)
            continue
        java = _JavaFile(root, declared)
        for cls in java.classes:
            controller = _controller(java, cls, path, module, custom)
            if controller:
                controllers.append(controller)
            annotations = java.annotations(cls)
            for item in annotations.get(BOOT, []):
                try:
                    if _blocked(annotations, custom):
                        raise Unresolved
                    name = _text(cls.child_by_field_name("name"))
                    packages = tuple(java.string(n, name) for n in _arguments(item).get("scanBasePackages", []))
                except Unresolved:
                    unsafe.add(module)
                    packages = ()
                apps.append(BootApp(module, java.package, packages or (java.package,), path))
    return JavaIndex(tuple(controllers), tuple(apps), frozenset(unsafe))
