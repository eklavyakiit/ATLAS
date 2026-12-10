import ast


class ScopeVisitor(ast.NodeVisitor):

    def __init__(self):

        self.scope = []
        self.scope_map = {}

    def _visit_definition(self, node):

        parent_scope = ".".join(self.scope) or None

        self.scope.append(node.name)

        qualified_name = ".".join(self.scope)

        self.scope_map[node] = (
            qualified_name,
            parent_scope
        )

        for child in node.body:
            self.visit(child)

        self.scope.pop()

    def visit_ClassDef(self, node):

        self._visit_definition(node)

    def visit_FunctionDef(self, node):

        self._visit_definition(node)

    def visit_AsyncFunctionDef(self, node):

        self._visit_definition(node)

def build_scope_map(tree: ast.Module) -> dict:

    visitor = ScopeVisitor()

    visitor.visit(tree)

    return visitor.scope_map