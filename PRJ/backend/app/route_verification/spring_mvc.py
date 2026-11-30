"""Spring MVC routes configured by web.xml and Spring XML (without Spring Boot)."""

import posixpath
import re
from xml.etree import ElementTree

from .java_source import CONTROLLER, REST_CONTROLLER, JavaController, Unresolved, package_contains, read_java
from .model import MAX_STEPS, Route

WEB_XML = "src/main/webapp/WEB-INF/web.xml"
WEB_NAMESPACES = {"", "http://java.sun.com/xml/ns/j2ee", "http://java.sun.com/xml/ns/javaee",
                  "http://xmlns.jcp.org/xml/ns/javaee", "https://jakarta.ee/xml/ns/jakartaee"}
BEANS, CONTEXT, MVC, P = ("{http://www.springframework.org/schema/%s}" % name for name in ("beans", "context", "mvc", "p"))
DISPATCHER = "org.springframework.web.servlet.DispatcherServlet"
HANDLER_MAPPING = "org.springframework.web.servlet.mvc.method.annotation.RequestMappingHandlerMapping"
JSON_VIEWS = {"org.springframework.web.servlet.view.json." + name
              for name in ("MappingJackson2JsonView", "MappingJacksonJsonView")}
BEAN_NAME_RESOLVER = "org.springframework.web.servlet.view.BeanNameViewResolver"
STEREOTYPES = {CONTROLLER, REST_CONTROLLER, "org.springframework.stereotype.Service",
               "org.springframework.stereotype.Repository"}


def _parse(text: str):
    if "<!entity" in text.lower():
        raise Unresolved
    try:
        return ElementTree.fromstring(text.lstrip("﻿"))
    except (ElementTree.ParseError, ValueError):
        raise Unresolved from None


def _elements(node, name: str) -> list:
    return [n for n in node if isinstance(n.tag, str) and n.tag.rpartition("}")[2] == name
            and n.tag.rpartition("}")[0].lstrip("{") in WEB_NAMESPACES]


def _value(node, name: str) -> str:
    found = _elements(node, name)
    return (found[0].text or "").strip() if len(found) == 1 else ""


def _split(value: str) -> list[str]:
    return [part for part in re.split(r"[,;\s]+", value) if part]


def _properties(bean) -> dict[str, str | None]:
    result = {}
    for item in bean.findall(BEANS + "property"):
        nested = item.find(BEANS + "value")
        result[item.get("name", "")] = item.get("value") or (nested.text if nested is not None else None)
    for key, value in bean.attrib.items():
        if key.startswith(P):
            result[key[len(P):].removesuffix("-ref")] = value
    return result


class _Context:
    """One DispatcherServlet's XML. Raises Unresolved when its handlers cannot be known."""

    def __init__(self, files: dict[str, str], module: str, locations: list[str]):
        self.files = files
        self.root = module + "/" if module else ""
        self.scans: list[tuple[list[str], bool, set[str], set[str]]] = []
        self.handler_mapping = False
        self.beans: list = []
        self.json_unsafe = False
        self.loads = 0
        for location in locations:
            self._load(self._resolve(location, None), ())
        if not self.handler_mapping:
            raise Unresolved

    def _resolve(self, location: str, current: str | None) -> str:
        if not location or re.search(r"[*?]|\$\{|#\{", location):
            raise Unresolved
        if location.startswith("classpath:"):
            return posixpath.normpath(self.root + "src/main/resources/" + location[10:].lstrip("/"))
        if location.startswith("/WEB-INF/"):
            return posixpath.normpath(self.root + "src/main/webapp" + location)
        if current is None or ":" in location or location.startswith("/"):
            raise Unresolved
        return posixpath.normpath(posixpath.join(posixpath.dirname(current), location))

    def _load(self, path: str, parents: tuple[str, ...]):
        self.loads += 1
        if self.loads > 200 or path in parents or path not in self.files:
            raise Unresolved
        root = _parse(self.files[path])
        if root.tag != BEANS + "beans":
            raise Unresolved
        self._read(root, path, (*parents, path))

    def _read(self, root, path: str, parents: tuple[str, ...]):
        if root.get("profile"):
            raise Unresolved
        for node in root:
            if node.tag == BEANS + "beans":
                self._read(node, path, parents)
            elif node.tag == BEANS + "import":
                self._load(self._resolve(node.get("resource", ""), path), parents)
            elif node.tag == BEANS + "alias":
                self.json_unsafe |= node.get("alias") == "jsonView"
            elif node.tag == BEANS + "bean":
                self._bean(node)
            elif node.tag == CONTEXT + "component-scan":
                self._scan(node)
            elif node.tag == MVC + "annotation-driven":
                if node.find(MVC + "path-matching") is not None:
                    raise Unresolved
                self.handler_mapping = True
            elif node.tag == MVC + "view-resolvers":
                self.json_unsafe = True

    def _bean(self, node):
        name = node.get("class", "")
        self.beans.append(node)
        if name.rsplit(".", 1)[-1].endswith("RequestMappingHandlerMapping"):
            if (name != HANDLER_MAPPING or node.get("parent") or node.find(BEANS + "constructor-arg") is not None
                    or set(_properties(node)) - {"order", "interceptors"}):
                raise Unresolved
            self.handler_mapping = True

    def _scan(self, node):
        packages = _split(node.get("base-package", ""))
        default = node.get("use-default-filters", "true")
        if (not packages or any(not re.fullmatch(r"\w+(\.\w+)*", item) for item in packages)
                or node.get("resource-pattern") or default not in ("true", "false")):
            raise Unresolved
        filters = {CONTEXT + "include-filter": set(), CONTEXT + "exclude-filter": set()}
        for item in node:
            if item.tag not in filters or item.get("type") != "annotation" or item.get("expression") not in STEREOTYPES:
                raise Unresolved
            filters[item.tag].add(item.get("expression"))
        self.scans.append((packages, default == "true", filters[CONTEXT + "include-filter"],
                           filters[CONTEXT + "exclude-filter"]))

    def registers(self, controller: JavaController) -> bool:
        kinds = {CONTROLLER, REST_CONTROLLER} if controller.rest else {CONTROLLER}
        return any(
            any(package_contains(base, controller.package) for base in packages)
            and not kinds & excluded and (default or bool(kinds & included))
            for packages, default, included, excluded in self.scans
        )

    def json_view_ready(self) -> bool:
        views = [b for b in self.beans if "jsonView" in [b.get("id"), *_split(b.get("name", ""))]]
        if self.json_unsafe or len(views) != 1 or views[0].get("class") not in JSON_VIEWS or views[0].get("parent"):
            return False
        resolvers = [b for b in self.beans if b.get("class", "").endswith("ViewResolver")]
        named = [b for b in resolvers if b.get("class") == BEAN_NAME_RESOLVER]
        if len(named) != 1 or named[0].get("parent"):
            return False
        if len(resolvers) == 1:
            return True
        try:
            orders = [int(_properties(b)["order"]) for b in resolvers]
        except (KeyError, TypeError, ValueError):
            return False
        return len(set(orders)) == len(orders) and orders[resolvers.index(named[0])] == min(orders)


def _servlet_path(pattern: str, path: str) -> str | None:
    if pattern == "/":
        return path
    if re.fullmatch(r"/[^*]+/\*", pattern):
        return pattern[:-2] + path
    if re.fullmatch(r"\*\.\w+", pattern) and path.endswith(pattern[1:]):
        return path
    return None


def _servlets(root) -> list[tuple[str, list[str], list[str]]]:
    result = []
    servlets = _elements(root, "servlet")
    names = [_value(item, "servlet-name") for item in servlets]
    for item, name in zip(servlets, names):
        params = {_value(p, "param-name"): _value(p, "param-value") for p in _elements(item, "init-param")}
        if (not name or names.count(name) != 1 or _value(item, "servlet-class") != DISPATCHER
                or params.keys() & {"contextClass", "contextInitializerClasses", "namespace"}):
            continue
        locations = (_split(params["contextConfigLocation"]) if "contextConfigLocation" in params
                     else [f"/WEB-INF/{name}-servlet.xml"])
        patterns = [(p.text or "").strip() for m in _elements(root, "servlet-mapping")
                    if _value(m, "servlet-name") == name for p in _elements(m, "url-pattern")]
        result.append((name, locations, patterns))
    return result


def extract_spring_mvc(files: dict[str, str]) -> list[Route]:
    configs = [path for path in files if path == WEB_XML or path.endswith("/" + WEB_XML)]
    if not configs:
        return []
    controllers = read_java(files).controllers
    routes = []
    for config in configs:
        module = config[:-len(WEB_XML)].rstrip("/")
        try:
            servlets = _servlets(_parse(files[config]))
        except Unresolved:
            continue
        for name, locations, patterns in servlets:
            try:
                context = _Context(files, module, locations)
            except Unresolved:
                continue
            json_view = context.json_view_ready()
            for controller in controllers:
                if controller.module != module or not context.registers(controller):
                    continue
                for item in controller.mappings:
                    if item.response != "body" and not (item.response == "json_view" and json_view):
                        continue
                    if len(routes) + len(patterns) > MAX_STEPS:
                        raise RuntimeError("too many routes")
                    for path in filter(None, (_servlet_path(pattern, item.path) for pattern in patterns)):
                        routes.append(Route("spring_mvc", f"mvc:{module}:{name}", item.methods, path,
                                            controller.file, item.start_line, item.end_line))
    return routes
