"""Bounded TSX literal inspection; no imports, expressions or repository code execute."""
import posixpath
import re
from pathlib import PurePosixPath

from tree_sitter import Language, Parser
import tree_sitter_typescript


LANGUAGE = Language(tree_sitter_typescript.language_tsx())


def walk(node):
    pending = [node]
    while pending:
        current = pending.pop()
        yield current
        pending.extend(reversed(current.named_children))


def text(node):
    return node.text.decode("utf-8") if node else ""


class Repository:
    def __init__(self, files):
        self.files = files
        self.cache = {}

    def resolve(self, path, spec):
        if spec.startswith("."):
            base = posixpath.normpath(posixpath.join(posixpath.dirname(path), spec))
        elif spec.startswith("@/"):
            root = path.split("src/", 1)[0] + "src/"
            base = root + spec[2:]
        else:
            return None
        for candidate in [base, *(base + ext for ext in (".tsx", ".ts", ".jsx", ".js", ".css", ".scss")),
                          *(base + "/index" + ext for ext in (".tsx", ".ts", ".jsx", ".js"))]:
            if candidate in self.files:
                return candidate
        return None

    def file(self, path):
        if path not in self.cache:
            if len(self.cache) >= 104:
                return None
            self.cache[path] = Source(self, path, self.files[path][:200000])
        return self.cache[path]

    def related(self, paths):
        """Only files present in the immutable analysis, at most 24 dependencies."""
        result = list(dict.fromkeys(paths))
        for path in result:
            source = self.file(path)
            if source:
                for dependency in source.dependencies:
                    if dependency not in result and len(result) < len(paths) + 24:
                        result.append(dependency)
        return result


class Source:
    def __init__(self, repository, path, content):
        self.repository, self.path = repository, path
        self.root = Parser(LANGUAGE).parse(content.encode()).root_node
        self.constants, self.imports, self.dependencies, self.functions, self.declarations = {}, {}, [], {}, {}
        for node in walk(self.root):
            if node.type == "function_declaration":
                self.functions[text(node.child_by_field_name("name"))] = node
            if node.type == "variable_declarator":
                name = node.child_by_field_name("name")
                if name and name.type == "identifier":
                    self.constants[text(name)] = node.child_by_field_name("value")
                    scope = node.parent
                    while scope.parent and scope.type not in {"program", "statement_block"}:
                        scope = scope.parent
                    self.declarations.setdefault(text(name), []).append((scope, node.child_by_field_name("value")))
            if node.type == "import_statement":
                spec = node.child_by_field_name("source")
                target = repository.resolve(path, text(spec)[1:-1]) if spec else None
                if not target:
                    continue
                self.dependencies.append(target)
                for child in walk(node):
                    if child.type == "import_specifier":
                        name = child.child_by_field_name("name")
                        alias = child.child_by_field_name("alias") or name
                        self.imports[text(alias)] = (target, text(name))
                    elif child.type == "import_clause":
                        for item in child.named_children:
                            if item.type == "identifier":
                                self.imports[text(item)] = (target, "default")

    def definition(self, name, reference):
        visible = [(scope.end_byte - scope.start_byte, value) for scope, value in self.declarations.get(name, [])
                   if scope.start_byte <= reference.start_byte < scope.end_byte]
        return min(visible, key=lambda item: item[0])[1] if visible else None

    def value(self, node, seen=()):
        if not node or len(seen) > 32:
            return None
        seen = (*seen, (self.path, node.start_byte))
        kind = node.type
        raw = text(node)
        if kind in {"string", "string_fragment"}:
            # Escaped/dynamic strings are deliberately left unresolved.
            value = raw[1:-1] if kind == "string" else raw
            return value if "\\" not in value else None
        if kind == "number":
            try:
                return float(raw) if "." in raw else int(raw)
            except ValueError:
                return None
        if kind in {"true", "false"}:
            return kind == "true"
        if kind == "identifier":
            key = (self.path, raw)
            if key in seen:
                return None
            definition = self.definition(raw, node)
            if definition:
                return self.value(definition, (*seen, key))
            if raw in self.imports:
                path, name = self.imports[raw]
                other = self.repository.file(path)
                if other:
                    if name == "default":
                        export = next((n.child_by_field_name("value") for n in other.root.named_children
                                       if n.type == "export_statement" and n.child_by_field_name("value")), None)
                        return other.value(export, (*seen, key))
                    return other.value(other.definition(name, other.root), (*seen, key))
        if kind in {"jsx_expression", "parenthesized_expression", "as_expression", "satisfies_expression"}:
            return self.value(node.named_children[0], seen) if node.named_children else None
        if kind == "array":
            return [self.value(child, seen) for child in node.named_children if child.type != "comment"][:80]
        if kind == "object":
            if any(child.type == "spread_element" for child in node.named_children):
                return None
            result = {}
            for pair in node.named_children:
                if pair.type == "pair":
                    key = pair.child_by_field_name("key")
                    name = self.value(key, seen) if key and key.type == "string" else text(key)
                    result[name] = self.value(pair.child_by_field_name("value"), seen)
            return result
        if kind == "member_expression":
            parent = self.value(node.child_by_field_name("object"), seen)
            return parent.get(text(node.child_by_field_name("property"))) if isinstance(parent, dict) else None
        if kind == "arrow_function":
            body = node.child_by_field_name("body")
            if body and body.type == "statement_block":
                returns = [n for n in body.named_children if n.type == "return_statement"]
                body = returns[0].named_children[0] if len(returns) == 1 and returns[0].named_children else None
            return self.value(body, seen)
        if kind == "call_expression":
            name = text(node.child_by_field_name("function"))
            args = node.child_by_field_name("arguments")
            values = args.named_children if args else []
            # Inspect literal arguments of known UI wrappers; never invoke a function.
            if name in {"useMemo", "createTheme"} and values:
                return self.value(values[0], seen)
            if name == "rem" and values:
                return self.value(values[0], seen)
        return None

    def elements(self):
        for node in walk(self.root):
            if node.type in {"jsx_opening_element", "jsx_self_closing_element"}:
                name = text(node.child_by_field_name("name"))
                attrs, expressions = {}, {}
                for attr in node.named_children:
                    if attr.type != "jsx_attribute" or not attr.named_children:
                        continue
                    key = text(attr.named_children[0])
                    value = attr.named_children[1] if len(attr.named_children) > 1 else None
                    attrs[key] = self.value(value) if value else True
                    expressions[key] = value
                yield node, name, attrs, expressions


def pixels(value):
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return round(value)
    if isinstance(value, str):
        match = re.fullmatch(r"([0-9]+(?:\.[0-9]+)?)(px|rem)?", value.strip())
        if match:
            return round(float(match[1]) * (16 if match[2] == "rem" else 1))
    return None


def color(value):
    if not isinstance(value, str):
        return None
    if re.fullmatch(r"#[0-9a-fA-F]{6}", value):
        return value
    if re.fullmatch(r"#[0-9a-fA-F]{3}", value):
        return "#" + "".join(c * 2 for c in value[1:])
    return {"white": "#ffffff", "black": "#000000"}.get(value)


def style_hints(repository, paths):
    """Read global tokens and component-scoped literals, never guess a CSS cascade."""
    result = {}
    variables = {}
    for path in paths:
        if path.endswith((".css", ".scss")):
            for body in re.findall(r":root\s*\{([^{}]*)\}", repository.files[path]):
                variables.update(re.findall(r"(--[\w-]+)\s*:\s*([^;{}]+)", body))

    def resolve(value):
        for _ in range(4):
            match = re.fullmatch(r"var\((--[\w-]+)\)", value.strip()) if isinstance(value, str) else None
            if not match or match[1] not in variables:
                break
            value = variables[match[1]].strip()
        return value
    bounds = {"spacing": (0, 32), "radius": (0, 24), "font_size": (10, 24),
              "sidebar_width": (80, 360), "header_height": (24, 100), "tab_height": (24, 64),
              "control_height": (20, 64), "row_height": (20, 64)}

    def put(key, value):
        value = resolve(value)
        if key in bounds:
            value = pixels(value)
            lo, hi = bounds[key]
            if value is None or not lo <= value <= hi:
                return
        elif key != "font":
            value = color(value)
            if not value:
                return
        result.setdefault(key, value)

    def properties(values, role="global"):
        if not isinstance(values, dict):
            return
        mappings = {
            "sidebar": {"background": "sidebar_background", "backgroundColor": "sidebar_background", "color": "sidebar_text", "width": "sidebar_width"},
            "header": {"background": "header_background", "backgroundColor": "header_background", "color": "header_text", "height": "header_height"},
            "tabs": {"height": "tab_height"},
            "table": {"height": "row_height", "background": "table_header_background", "backgroundColor": "table_header_background"},
            "control": {"height": "control_height"},
            "global": {"background": "background", "backgroundColor": "background", "color": "text", "fontSize": "font_size", "gap": "spacing", "borderRadius": "radius"},
        }
        for key, target in mappings[role].items():
            if key in values:
                put(target, values[key])
        family = values.get("fontFamily")
        if isinstance(family, str) and family != "inherit":
            put("font", "mono" if "monospace" in family else "sans" if "sans-serif" in family else "serif" if "serif" in family else "system")

    for path in paths:
        content = repository.files[path]
        stem = PurePosixPath(path).stem.lower()
        role = "sidebar" if "sidebar" in stem else "header" if "header" in stem else "tabs" if "tabs" in stem else "table" if "datagrid" in stem else "control" if any(w in stem for w in ("input", "select", "button")) else "global"
        if path.endswith((".css", ".scss")):
            for key, value in variables.items():
                target = {"primary": "primary", "brand-primary": "primary", "brand": "primary", "background": "background", "surface": "surface", "text": "text", "foreground": "text", "border": "border", "spacing": "spacing", "radius": "radius",
                          **{name.replace("_", "-"): name for name in bounds}}
                token = key.removeprefix("--").replace("-color", "")
                if token in target:
                    put(target[token], resolve(value))
            for selector, body in re.findall(r"([^{}]+)\{([^{}]*)\}", content):
                local_role = "sidebar" if "sidebar" in selector.lower() else "header" if "app-header" in selector.lower() else "tabs" if "tabs" in selector.lower() else "table" if re.search(r"\bth\b|grid-header", selector) else role
                # Ignore unrelated component rules in global stylesheets.
                if local_role == "global" and not re.search(r":root|\bbody\b|^\s*html\b", selector):
                    continue
                values = {re.sub(r"-([a-z])", lambda m: m[1].upper(), k): resolve(v.strip()) for k, v in re.findall(r"([\w-]+)\s*:\s*([^;{}]+)", body)}
                properties(values, local_role)
        else:
            source = repository.file(path)
            if not source:
                continue
            for node, name, attrs, expressions in source.elements():
                element_role = "header" if name.endswith(".Header") else "sidebar" if name.endswith(".Navbar") else role
                # Text/Icon colors and local cell widths are not global page styling.
                if name.split(".")[-1] in {"Box", "Stack", "Paper", "Flex", "AppShell", "Header", "Navbar", "aside", "header", "Table", "thead", "th", "input", "Button", "TextInput"}:
                    properties(attrs.get("style"), element_role)
                    if element_role != "global":
                        properties(attrs, element_role)
                if name == "AppShell":
                    navbar, header = attrs.get("navbar"), attrs.get("header")
                    if isinstance(navbar, dict):
                        put("sidebar_width", navbar.get("width"))
                    if isinstance(header, dict):
                        put("header_height", header.get("height"))
                    if isinstance(navbar, dict) and navbar.get("width") is None:
                        # Expanded width is a literal even when visibility selects 0 at runtime.
                        value = source.constants.get("NAVBAR_WIDTH")
                        if value and "NAVBAR_WIDTH" in content:
                            put("sidebar_width", source.value(value))
                styles = attrs.get("styles")
                if isinstance(styles, dict):
                    for part, values in styles.items():
                        properties(values, "sidebar" if part == "navbar" else "header" if part == "header" else "table" if part in {"thead", "headerRow"} else role)
            theme_nodes = list(source.constants.values())
            theme_nodes += [n for n in walk(source.root) if n.type == "call_expression" and text(n.child_by_field_name("function")) == "createTheme"]
            for value in theme_nodes:
                theme = source.value(value)
                if not isinstance(theme, dict):
                    continue
                colors = theme.get("colors", {})
                primary = theme.get("primaryColor")
                shades = colors.get(primary) if isinstance(colors, dict) and isinstance(primary, str) else None
                if isinstance(shades, list) and len(shades) > 6:
                    put("primary", shades[6])
                properties({"fontFamily": theme.get("fontFamily")})
            # A configured palette seed is a useful accent when shades are generated.
            # Follow the literal argument into generateColors; do not run the builder.
            configured = source.definition("theme", source.root)
            if configured and configured.type == "call_expression":
                builder = source.functions.get(text(configured.child_by_field_name("function")))
                args = configured.child_by_field_name("arguments")
                params = builder.child_by_field_name("parameters") if builder else None
                if params and args:
                    names = [text(p.child_by_field_name("pattern") or p) for p in params.named_children]
                    body = builder.child_by_field_name("body")
                    returns = [n for n in body.named_children if n.type == "return_statement"] if body else []
                    call = returns[0].named_children[0] if len(returns) == 1 and returns[0].named_children else None
                    config_args = call.child_by_field_name("arguments") if call and call.type == "call_expression" and text(call.child_by_field_name("function")) == "createTheme" else None
                    config = config_args.named_children[0] if config_args and config_args.named_children else None

                    def property_node(node, key):
                        return next((p.child_by_field_name("value") for p in node.named_children
                                     if p.type == "pair" and text(p.child_by_field_name("key")).strip("\"'") == key), None) if node and node.type == "object" else None

                    palette = source.value(property_node(config, "primaryColor"))
                    binding = property_node(property_node(config, "colors"), palette)
                    generator = source.definition(text(binding), binding) if binding and binding.type == "identifier" else None
                    if generator and builder.start_byte < generator.start_byte < builder.end_byte and generator.type == "call_expression" and text(generator.child_by_field_name("function")) == "generateColors":
                        seed_args = generator.child_by_field_name("arguments")
                        seed = text(seed_args.named_children[0]) if seed_args and seed_args.named_children else ""
                        if seed in names and names.index(seed) < len(args.named_children):
                            put("primary", source.value(args.named_children[names.index(seed)]))
    return result
