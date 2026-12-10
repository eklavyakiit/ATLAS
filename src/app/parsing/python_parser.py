import ast

from ..schemas.entities import FunctionEntity, ClassEntity, ImportEntity, CallEntity
from ..ingestion.file_reader import SourceFile
from .scope_visitor import build_scope_map



def parse_python(source_code: str) -> ast.Module:
    tree = ast.parse(source_code)
    return tree


def extract_functions(
    tree: ast.Module,
    source_file: SourceFile,
    scope_map: dict | None = None
) -> list[FunctionEntity]:

    functions = []
    if scope_map is None:
        scope_map = build_scope_map(tree)

    for node in ast.walk(tree):

        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):

            parameters = [
                arg.arg for arg in node.args.args
            ]

            return_type = (
                ast.unparse(node.returns)
                if node.returns is not None
                else None
            )

            function = FunctionEntity(
                name=node.name,
                qualified_name=scope_map[node][0],
                parent_scope=scope_map[node][1],
                file_path=source_file.relative_path,
                start_line=node.lineno,
                end_line=node.end_lineno,
                parameters=parameters,
                return_type=return_type,
                docstring=ast.get_docstring(node),
                source_code=ast.get_source_segment(
                    source_file.content,
                    node
                ) or "",
                is_async=isinstance(node, ast.AsyncFunctionDef)
            )

            functions.append(function)

    return functions

def extract_classes(
    tree: ast.Module,
    source_file: SourceFile,
    scope_map: dict | None = None
) -> list[ClassEntity]:

    classes = []
    if scope_map is None:
        scope_map = build_scope_map(tree)

    for node in ast.walk(tree):

        if isinstance(node, ast.ClassDef):

            base_classes = [
                ast.unparse(base)
                for base in node.bases
            ]

            methods = []

            for child in node.body:

                if isinstance(
                    child,
                    (ast.FunctionDef, ast.AsyncFunctionDef)
                ):
                    methods.append(child.name)

            class_entity = ClassEntity(
                name=node.name,
                qualified_name=scope_map[node][0],
                parent_scope=scope_map[node][1],
                file_path=source_file.relative_path,
                start_line=node.lineno,
                end_line=node.end_lineno,
                base_classes=base_classes,
                methods=methods,
                docstring=ast.get_docstring(node),
                source_code=ast.get_source_segment(
                    source_file.content,
                    node
                ) or ""
            )

            classes.append(class_entity)

    return classes


def extract_imports(
    tree: ast.Module,
    source_file: SourceFile
) -> list[ImportEntity]:

    imports = []

    for node in ast.walk(tree):

        if isinstance(node, ast.Import):
            for alias in node.names:
                imports.append(ImportEntity(
                    file_path=source_file.relative_path,
                    module=alias.name,
                    imported_name=alias.name,
                    alias=alias.asname,
                    line_number=node.lineno
                ))

        elif isinstance(node, ast.ImportFrom):
            for alias in node.names:
                imports.append(ImportEntity(
                    file_path=source_file.relative_path,
                    module=node.module,
                    imported_name=alias.name,
                    alias=alias.asname,
                    level=node.level,
                    line_number=node.lineno,
                    is_from_import=True
                ))

    return imports


class CallVisitor(ast.NodeVisitor):
    """Collect syntactic calls with their enclosing definition."""

    def __init__(self, source_file: SourceFile):
        self.source_file = source_file
        self.scope = []
        self.calls = []

    def _visit_definition(self, node):
        # Decorators, defaults and base expressions belong to the outer scope.
        for field, value in ast.iter_fields(node):
            if field == "body":
                continue
            if isinstance(value, ast.AST):
                self.visit(value)
            elif isinstance(value, list):
                for child in value:
                    if isinstance(child, ast.AST):
                        self.visit(child)

        self.scope.append(node.name)
        try:
            for child in node.body:
                self.visit(child)
        finally:
            self.scope.pop()

    def visit_FunctionDef(self, node):
        self._visit_definition(node)

    def visit_AsyncFunctionDef(self, node):
        self._visit_definition(node)

    def visit_ClassDef(self, node):
        self._visit_definition(node)

    def visit_Lambda(self, node):
        self.visit(node.args)
        self.scope.append(f"<lambda@{node.lineno}:{node.col_offset}>")
        try:
            self.visit(node.body)
        finally:
            self.scope.pop()

    def visit_Call(self, node):
        self.calls.append(CallEntity(
            caller=".".join(self.scope) or None,
            callee=ast.unparse(node.func),
            file_path=self.source_file.relative_path,
            line_number=node.lineno,
            column=node.col_offset,
            arguments=[
                *[ast.unparse(arg) for arg in node.args],
                *[ast.unparse(keyword) for keyword in node.keywords],
            ],
        ))
        # Also visit calls nested inside arguments or receivers.
        self.generic_visit(node)


def extract_calls(
    tree: ast.Module,
    source_file: SourceFile
) -> list[CallEntity]:
    visitor = CallVisitor(source_file)
    visitor.visit(tree)
    return visitor.calls
