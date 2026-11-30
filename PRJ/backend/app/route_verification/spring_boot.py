"""Spring Boot (Spring MVC) routes found by the application's default or literal package scan."""

from .java_source import package_contains, read_java
from .model import Route


def extract_spring_boot(files: dict[str, str]) -> list[Route]:
    index = read_java(files)
    routes = []
    for app in index.boot_apps:
        if app.module in index.unsafe_boot_modules or sum(a.module == app.module for a in index.boot_apps) != 1:
            continue
        for controller in index.controllers:
            if controller.module != app.module or not any(
                package_contains(base, controller.package) for base in app.scan_packages
            ):
                continue
            routes += [Route("spring_boot", f"boot:{app.module}", item.methods, item.path, controller.file,
                             item.start_line, item.end_line)
                       for item in controller.mappings if item.response == "body"]
    return routes
