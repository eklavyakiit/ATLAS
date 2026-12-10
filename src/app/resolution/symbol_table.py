from collections import defaultdict
from pathlib import PurePosixPath

from ..schemas.entities import ParsedFile


def file_id(path: str) -> str:
    return f"file:{path}"


class SymbolTable:
    """Repository-local definition and module indexes."""

    def __init__(self, files: list[ParsedFile], source_root: str = ""):
        self.modules = defaultdict(list)
        self.definitions = defaultdict(list)
        self.entities = {}
        self.module_names = {}
        for file in files:
            if file.error:
                continue
            path = PurePosixPath(file.file_path)
            if source_root:
                try:
                    path = path.relative_to(source_root)
                except ValueError:
                    continue
            parts = list(path.with_suffix("").parts)
            if parts[-1] == "__init__":
                parts.pop()
            module = ".".join(parts)
            self.modules[module].append(file.file_path)
            self.module_names[file.file_path] = module
            for kind, entities in (("class", file.classes), ("function", file.functions)):
                for entity in entities:
                    key = (file.file_path, entity.qualified_name)
                    identifier = f"{kind}:{file.file_path}::{entity.qualified_name}@{entity.start_line}"
                    self.definitions[key].append(identifier)
                    self.entities[identifier] = entity

    def lookup(self, path, name):
        return set(self.definitions.get((path, name), []))

    def module_lookup(self, module):
        return {file_id(path) for path in self.modules.get(module, [])}

    def symbol_lookup(self, module, name):
        result = set()
        for path in self.modules.get(module, []):
            result.update(self.lookup(path, name))
        return result

    def members(self, identifier, name):
        entity = self.entities.get(identifier)
        if entity is not None:
            return self.lookup(entity.file_path, f"{entity.qualified_name}.{name}")
        if identifier.startswith("file:"):
            path = identifier[5:]
            module = self.module_names.get(path, "")
            return self.lookup(path, name) | self.module_lookup(f"{module}.{name}")
        if identifier.startswith("module:"):
            module = identifier[7:]
            return self.symbol_lookup(module, name) | self.module_lookup(f"{module}.{name}") | (
                {f"module:{module}.{name}"} if any(m.startswith(f"{module}.{name}.") for m in self.modules) else set()
            )
        return set()
