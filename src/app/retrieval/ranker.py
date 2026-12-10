def rank_context(entities, limit=12):
    if limit <= 0:
        raise ValueError("Context limit must be positive")
    seed_scores = {
        entity.graph_node_id: entity.semantic_score
        for entity in entities if entity.semantic_score is not None
    }
    ranked = []
    for entity in entities:
        if entity.semantic_score is not None:
            # Preserve semantic seeds ahead of graph-only results.
            score = 2.0 + entity.semantic_score
        else:
            best_seed = max((seed_scores.get(s, -1.0) for s in entity.seed_ids), default=-1.0)
            score = (best_seed + 1.0) / 2.0 / (1 + entity.depth)
        ranked.append(entity.model_copy(update={"rank_score": score}))
    return sorted(ranked, key=lambda e: (-e.rank_score, e.depth, e.graph_node_id))[:limit]
