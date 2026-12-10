from collections import deque

from ..graph.nodes import scoped_id
from ..graph.queries import run_query
from ..schemas.retrieval import ContextEntity, GraphEdge


def neighbors(driver, repo_url, node_id, limit):
    # Only code entities: avoid expanding through file/repository hubs.
    return run_query(driver, """
        MATCH (a {id: $node_id})-[r:CALLS|INHERITS|INSTANTIATES|USES|DEFINES]-(b)
        WHERE a.repository_id = $repository_id
          AND b.repository_id = $repository_id
          AND (b:Function OR b:Class)
          AND r.status IN ['resolved', 'inferred']
          AND a.id <> b.id
        RETURN DISTINCT b.id AS graph_node_id,
          CASE WHEN b:Function THEN 'function' ELSE 'class' END AS entity_type,
          b.qualified_name AS qualified_name, b.file_path AS file_path,
          b.start_line AS start_line, b.end_line AS end_line,
          b.source_code AS source_code, b.docstring AS docstring,
          startNode(r).id AS source_id, endNode(r).id AS target_id,
          type(r) AS relationship, r.status AS status
        ORDER BY CASE status WHEN 'resolved' THEN 0 ELSE 1 END,
                 graph_node_id, relationship, source_id, target_id
        LIMIT $limit
        """, node_id=node_id, repository_id=scoped_id(repo_url, "repository"),
        limit=limit)


def expand_graph(driver, repo_url, seeds, max_depth=2, fanout=8, max_nodes_per_seed=20):
    if not 0 <= max_depth <= 3 or not 1 <= fanout <= 50 or not 1 <= max_nodes_per_seed <= 100:
        raise ValueError("Invalid graph expansion limits")

    entities, edges = [], []
    cache = {}
    for seed in seeds:
        visited = {seed.graph_node_id}
        queue = deque([(seed.graph_node_id, 0)])
        while queue:
            node_id, depth = queue.popleft()
            if depth >= max_depth:
                continue
            if node_id not in cache:
                cache[node_id] = neighbors(driver, repo_url, node_id, fanout)
            for row in cache[node_id]:
                target = row["graph_node_id"]
                if target not in visited:
                    if len(visited) - 1 >= max_nodes_per_seed:
                        continue
                    visited.add(target)
                    queue.append((target, depth + 1))
                    entities.append(ContextEntity(
                        **{key: row[key] for key in (
                            "graph_node_id", "entity_type", "qualified_name",
                            "file_path", "start_line", "end_line", "source_code", "docstring"
                        )},
                        depth=depth + 1, seed_ids=[seed.graph_node_id]
                    ))
                edges.append(GraphEdge(**row))
    return entities, edges
