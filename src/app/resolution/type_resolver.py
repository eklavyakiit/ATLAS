import ast
from collections import defaultdict
from .import_resolver import import_bindings
from .symbol_table import file_id


class BindingCollector(ast.NodeVisitor):
    """Collect scoped imports and assignments without executing code."""

    def __init__(self):
        self.scope = ""
        self.imports = []
        self.assignments = []
        self.parameters = []
        self.bases = []

    def visit_Import(self, node):
        self.imports.append((self.scope, node))

    visit_ImportFrom = visit_Import

    def _definition(self, node):
        previous = self.scope
        self.scope = ".".join(filter(None, (previous, node.name)))
        if isinstance(node, ast.ClassDef):
            self.bases.append((self.scope, node))
        else:
            for arg in [*node.args.posonlyargs, *node.args.args, *node.args.kwonlyargs,
                        *filter(None, (node.args.vararg, node.args.kwarg))]:
                self.parameters.append((self.scope, arg))
        for child in node.body:
            self.visit(child)
        self.scope = previous

    visit_ClassDef = _definition
    visit_FunctionDef = _definition
    visit_AsyncFunctionDef = _definition

    def visit_Assign(self, node):
        for target in node.targets:
            self.assignments.append((self.scope, target, node.value, None))
        self.generic_visit(node)

    def visit_AnnAssign(self, node):
        self.assignments.append((self.scope, node.target, node.value, node.annotation))
        self.generic_visit(node)

    def visit_Lambda(self, node):
        # Lambda bindings are not modeled in V1.
        return


class TypeResolver:
    def __init__(self, index):
        self.index = index
        self.bindings = defaultdict(set)
        self.types = defaultdict(set)
        self.attributes = defaultdict(set)
        self.bases = defaultdict(set)

    def scopes(self, path, scope):
        while scope:
            # Python methods do not close over the class namespace.
            if not any(x.startswith("class:") for x in self.index.lookup(path, scope)):
                yield scope
            scope = scope.rpartition(".")[0]
        yield ""

    def owner(self, path, scope):
        while scope:
            found = {x for x in self.index.lookup(path, scope) if x.startswith("class:")}
            if found:
                return found
            scope = scope.rpartition(".")[0]
        return set()

    def lookup(self, path, scope, name, types=False):
        for parent in self.scopes(path, scope):
            key = (path, parent, name)
            if key in self.types:
                return self.types[key] if types else set()
            if key in self.bindings:
                return set() if types else self.bindings[key]
            qualified = ".".join(filter(None, (parent, name)))
            found = self.index.lookup(path, qualified)
            if found:
                return set() if types else found
        return set()

    def member(self, identifier, name, seen=None):
        seen = set() if seen is None else seen
        if identifier in seen:
            return set()
        seen.add(identifier)
        if identifier.startswith("external:"):
            return {identifier + "." + name}
        found = self.index.members(identifier, name)
        if identifier.startswith("file:"):
            found |= self.bindings.get((identifier[5:], "", name), set())
        if found:
            return found
        result = set()
        for base in self.bases.get(identifier, ()):
            result |= self.member(base, name, seen)
        return result

    def receiver(self, path, scope, expression):
        if isinstance(expression, ast.Name):
            if expression.id == "self":
                return self.owner(path, scope)
            return self.lookup(path, scope, expression.id, types=True)
        if isinstance(expression, ast.Attribute):
            result = set()
            for owner in self.receiver(path, scope, expression.value):
                result |= self.attributes.get((owner, expression.attr), set())
            return result
        if isinstance(expression, ast.Call):
            return {x for x in self.resolve(path, scope, expression.func) if x.startswith("class:")}
        return set()

    def resolve(self, path, scope, expression):
        if isinstance(expression, ast.Name):
            return self.lookup(path, scope, expression.id)
        if isinstance(expression, ast.Attribute):
            result = set()
            for owner in self.receiver(path, scope, expression.value) | self.resolve(path, scope, expression.value):
                result |= self.member(owner, expression.attr)
            return result
        return set()

    def annotation(self, path, scope, expression):
        if isinstance(expression, ast.Constant) and isinstance(expression.value, str):
            try:
                expression = ast.parse(expression.value, mode="eval").body
            except SyntaxError:
                return set()
        return {x for x in self.resolve(path, scope, expression) if x.startswith("class:")}

    def infer(self, path, scope, value, annotation):
        result = self.annotation(path, scope, annotation)
        if value is not None:
            result |= self.receiver(path, scope, value)
        return result

    def collect(self, trees):
        collectors = {}
        for path, tree in trees.items():
            visitor = BindingCollector()
            visitor.visit(tree)
            collectors[path] = visitor
        # Resolve re-exports to a bounded fixed point.
        for _ in range(sum(len(v.imports) for v in collectors.values()) + 1):
            changed = False
            exports = {(p, n): v for (p, s, n), v in self.bindings.items() if not s}
            for path, visitor in collectors.items():
                for scope, node in visitor.imports:
                    for name, targets, _, _ in import_bindings(node, path, self.index, exports):
                        key = (path, scope, name)
                        before = len(self.bindings[key])
                        self.bindings[key].update(targets)
                        changed |= len(self.bindings[key]) != before
            if not changed:
                break
        # Establish local names even when their types are unknown.
        for path, visitor in collectors.items():
            for scope, arg in visitor.parameters:
                self.types[path, scope, arg.arg].update(self.annotation(path, scope, arg.annotation))
            for scope, target, _, _ in visitor.assignments:
                if isinstance(target, ast.Name):
                    self.types[path, scope, target.id]
        # Iterate to propagate constructor assignments and aliases.
        for _ in range(1 + sum(len(v.assignments) for v in collectors.values())):
            changed = False
            for path, visitor in collectors.items():
                for scope, target, value, annotation in visitor.assignments:
                    inferred = self.infer(path, scope, value, annotation)
                    if isinstance(target, ast.Name):
                        bucket = self.types[path, scope, target.id]
                    elif isinstance(target, ast.Attribute) and isinstance(target.value, ast.Name) and target.value.id == "self":
                        for owner in self.owner(path, scope):
                            bucket = self.attributes[owner, target.attr]
                            before = len(bucket)
                            bucket.update(inferred)
                            changed |= len(bucket) != before
                        continue
                    else:
                        continue
                    before = len(bucket)
                    bucket.update(inferred)
                    changed |= len(bucket) != before
            if not changed:
                break
        for path, visitor in collectors.items():
            for scope, node in visitor.bases:
                for owner in self.index.lookup(path, scope):
                    for base in node.bases:
                        self.bases[owner].update(self.annotation(path, scope.rpartition(".")[0], base))
        return collectors
