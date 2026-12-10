import ast
import sys

from .symbol_table import SymbolTable


def absolute_module(path, module, level, index: SymbolTable):
    if not level:
        return module or ""
    current = index.module_names[path].split(".")
    package = current if path.endswith("/__init__.py") or path == "__init__.py" else current[:-1]
    if level > len(package):
        return None
    prefix = package[:len(package) - level + 1]
    return ".".join(prefix + ([module] if module else []))


def module_target(module, index):
    if module is None:
        return set()
    targets = index.module_lookup(module)
    if not targets and any(m.startswith(module + ".") for m in index.modules):
        targets = {"module:" + module}
    if not targets and module.split(".")[0] in sys.stdlib_module_names:
        targets = {"external:" + module}
    return targets


def import_bindings(node, path, index, exported):
    """Yield (local name, target candidates, imported modules, raw reference)."""
    for alias in node.names:
        if isinstance(node, ast.Import):
            module = alias.name
            actual = module_target(module, index)
            local = alias.asname or module.split(".")[0]
            bound = actual if alias.asname else module_target(local, index)
            yield local, bound, actual, module
        else:
            module = absolute_module(path, node.module, node.level, index)
            raw = "." * node.level + (node.module or "") + ":" + alias.name
            if module is None or alias.name == "*":
                yield alias.asname or alias.name, set(), set(), raw
                continue
            targets = index.symbol_lookup(module, alias.name)
            for imported_path in index.modules.get(module, []):
                targets |= exported.get((imported_path, alias.name), set())
            targets |= module_target(f"{module}.{alias.name}".strip("."), index)
            if not targets and module.split(".")[0] in sys.stdlib_module_names:
                targets = {"external:" + module + "." + alias.name}
            yield alias.asname or alias.name, targets, module_target(module, index), raw
