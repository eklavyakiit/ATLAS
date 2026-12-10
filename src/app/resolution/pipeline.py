import ast
import builtins

from ..schemas.relationships import Relationship, ReferenceDiagnostic, ResolutionResult
from .symbol_table import SymbolTable, file_id
from .type_resolver import TypeResolver
from .import_resolver import import_bindings


def resolve_repository(source_files, parsed_files, source_root="") -> ResolutionResult:
    """Link parsed definitions to references; never import or execute target code."""
    index = SymbolTable(parsed_files, source_root)
    trees = {f.relative_path: ast.parse(f.content) for f in source_files
             if f.relative_path in index.module_names}
    resolver = TypeResolver(index)
    collectors = resolver.collect(trees)
    result = ResolutionResult()
    seen = set()

    def edge(source, target, kind, path, line=None, column=None, status="resolved"):
        key = (source, target, kind, path, line, column)
        if key not in seen:
            seen.add(key)
            result.relationships.append(Relationship(
                source_id=source, target_id=target, relationship_type=kind,
                file_path=path, line_number=line, column=column, status=status))

    def diagnostic(path, scope, reference, kind, line, status, reason, candidates=()):
        result.diagnostics.append(ReferenceDiagnostic(
            file_path=path, scope=scope or None, reference=reference,
            kind=kind, line_number=line, status=status, reason=reason,
            candidates=sorted(candidates)))

    for path in index.module_names:
        edge("repository", file_id(path), "CONTAINS", path)
    for identifier, entity in index.entities.items():
        owners = index.lookup(entity.file_path, entity.parent_scope) if entity.parent_scope else set()
        if len(owners) > 1:
            diagnostic(entity.file_path, entity.parent_scope, entity.qualified_name,
                       "ownership", entity.start_line, "ambiguous", "Multiple enclosing definitions", owners)
        else:
            edge(next(iter(owners), file_id(entity.file_path)), identifier,
                 "DEFINES", entity.file_path, entity.start_line)

    exports = {(p, n): v for (p, s, n), v in resolver.bindings.items() if not s}
    for path, visitor in collectors.items():
        for scope, node in visitor.imports:
            for _, targets, modules, raw in import_bindings(node, path, index, exports):
                local_files = {m for m in modules if m.startswith("file:")}
                local_files |= {file_id(index.entities[t].file_path) for t in targets if t in index.entities}
                local_files |= {t for t in targets if t.startswith("file:")}
                for target in sorted(local_files):
                    if target != file_id(path):
                        edge(file_id(path), target, "IMPORTS", path, node.lineno)
                if not targets or len(targets) > 1 or any(t.startswith("external:") for t in targets):
                    status = "ambiguous" if len(targets) > 1 else "external" if targets else "unresolved"
                    diagnostic(path, scope, raw, "import", node.lineno, status,
                               "Import not uniquely resolved to repository symbol", targets)
        for scope, node in visitor.bases:
            for owner in index.lookup(path, scope):
                for base in node.bases:
                    targets = resolver.annotation(path, scope.rpartition(".")[0], base)
                    if len(targets) == 1:
                        edge(owner, next(iter(targets)), "INHERITS", path, node.lineno)
                    else:
                        diagnostic(path, scope, ast.unparse(base), "inheritance", node.lineno,
                                   "ambiguous" if targets else "unresolved", "Base class not uniquely resolved", targets)
    for (owner, attr), targets in resolver.attributes.items():
        entity = index.entities[owner]
        if len(targets) == 1:
            edge(owner, next(iter(targets)), "USES", entity.file_path, status="inferred")
        elif targets:
            diagnostic(entity.file_path, entity.qualified_name, attr, "attribute", entity.start_line,
                       "ambiguous", "Multiple inferred types", targets)

    for file in parsed_files:
        path = file.file_path
        if path not in trees:
            continue
        for call in file.calls:
            scope = call.caller or ""
            callers = index.lookup(path, scope) if scope else {file_id(path)}
            if len(callers) != 1:
                diagnostic(path, scope, call.callee, "call", call.line_number,
                           "ambiguous" if callers else "unresolved", "Caller is not uniquely indexed", callers)
                continue
            try:
                expression = ast.parse(call.callee, mode="eval").body
            except SyntaxError:
                expression = None
            targets = resolver.resolve(path, scope, expression)
            if len(targets) == 1:
                target = next(iter(targets))
                if target in index.entities:
                    kind = "INSTANTIATES" if target.startswith("class:") else "CALLS"
                    inferred = isinstance(expression, ast.Attribute) and bool(resolver.receiver(path, scope, expression.value))
                    edge(next(iter(callers)), target, kind, path, call.line_number, call.column,
                         "inferred" if inferred else "resolved")
                    continue
            external = bool(targets) and all(t.startswith("external:") for t in targets)
            builtin = isinstance(expression, ast.Name) and hasattr(builtins, expression.id) and not targets
            status = "ambiguous" if len(targets) > 1 else "external" if external or builtin else "unresolved"
            diagnostic(path, scope, call.callee, "call", call.line_number, status,
                       "No unique repository call target", targets)
    return result
