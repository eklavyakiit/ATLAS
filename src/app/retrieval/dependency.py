import re
from collections import deque

from ..graph.nodes import scoped_id
from ..graph.queries import run_query
from ..schemas.retrieval import ContextEntity
from .graph_expander import expand_graph


def question_direction(question):
    q = question.lower()
    if re.search(r"\b(?:what (?:if|happens if)|if (?:i|we))\b.*\b(?:modify|change|remove|delete|rename|update|alter|refactor)\b", q):
        return "in"
    if re.search(r"\b(impact(?:ed|s)?|affected|dependents|callers|breaks?|calls this|depends on this)\b|who calls|what calls|depends on `|depends on \w+\(", q):
        return "in"
    if re.search(r"\b(dependenc(?:y|ies)|call chain|execution flow|dependent on)\b|does .* (?:call|depend on)", q):
        return "out"
    return "both"


def find_symbols(driver, repo_url, name):
    rows = run_query(driver, """
        MATCH (n)
        WHERE (n:Function OR n:Class)
          AND n.repository_id = $repository_id
          AND (n.name = $name OR n.qualified_name = $name)
        RETURN n.id AS graph_node_id,
               CASE WHEN n:Function THEN 'function' ELSE 'class' END AS entity_type,
               n.qualified_name AS qualified_name, n.file_path AS file_path,
               n.start_line AS start_line, n.end_line AS end_line,
               n.source_code AS source_code, n.docstring AS docstring
        ORDER BY n.id LIMIT 21
    """, repository_id=scoped_id(repo_url, "repository"), name=name)
    return [ContextEntity(**row) for row in rows]


def analyze_symbol(driver, repo_url, name, direction, max_depth=3, fanout=20):
    if direction not in ("in", "out"):
        raise ValueError("Expected 'in' or 'out'")
    matches = find_symbols(driver, repo_url, name)
    if not matches:
        return ["No matching function or class. Use its exact name."]
    if len(matches) != 1:
        return ["Ambiguous symbol; use a unique qualified name:"] + [
            f"{m.qualified_name} ({m.file_path}:{m.start_line})" for m in matches]
    root = matches[0]
    entities, edges = expand_graph(driver, repo_url, [root], max_depth, fanout,
                                   max_nodes_per_seed=60, direction=direction)
    nodes = {e.graph_node_id: e for e in [root, *entities]}
    adjacency = {}
    for edge in edges:
        a, b = (edge.source_id, edge.target_id) if direction == "out" else (edge.target_id, edge.source_id)
        if a in nodes and b in nodes:
            adjacency.setdefault(a, []).append((b, edge))
    def label(node):
        n = nodes[node]
        return f"{n.qualified_name} ({n.file_path}:{n.start_line})"
    queue = deque([(root.graph_node_id, [], 0)])
    seen = {root.graph_node_id}
    lines = [f"{'Potential impact' if direction == 'in' else 'Dependencies'}: {label(root.graph_node_id)}"]
    while queue:
        node, path, depth = queue.popleft()
        if depth >= max_depth:
            continue
        for target, edge in sorted(adjacency.get(node, []), key=lambda x: (x[1].status != "resolved", x[0], x[1].relationship)):
            if target in seen:
                continue
            seen.add(target)
            arrow = f"--{edge.relationship} [{edge.status}]-->" if direction == "out" else f"<--{edge.relationship} [{edge.status}]--"
            steps = path + [f"{arrow} {label(target)}"]
            lines.append(f"{'Direct' if depth == 0 else 'Indirect'} ({depth+1} hop): " + label(root.graph_node_id) + " " + " ".join(steps))
            queue.append((target, steps, depth+1))
    if len(lines) == 1:
        lines.append("No matching relationships found within the indexed graph.")
    lines.append(f"Static analysis only: depth {max_depth}, up to {fanout} relationships per node and 60 discovered nodes; inferred or missing edges limit certainty.")
    return lines

