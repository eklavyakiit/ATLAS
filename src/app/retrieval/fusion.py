def fuse_context(seeds, expanded, edges):
    entities = {}
    for candidate in [*seeds, *expanded]:
        existing = entities.get(candidate.graph_node_id)
        if existing is None:
            entities[candidate.graph_node_id] = candidate.model_copy(deep=True)
            continue
        existing.seed_ids = sorted(set(existing.seed_ids + candidate.seed_ids))
        existing.depth = min(existing.depth, candidate.depth)
        if candidate.semantic_score is not None:
            if existing.semantic_score is None or candidate.semantic_score > existing.semantic_score:
                existing.semantic_score = candidate.semantic_score

    unique_edges = {}
    for edge in edges:
        key = (edge.source_id, edge.target_id, edge.relationship)
        if key not in unique_edges or edge.status == "resolved":
            unique_edges[key] = edge
    return list(entities.values()), list(unique_edges.values())
