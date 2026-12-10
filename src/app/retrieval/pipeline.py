from ..graph.connection import get_driver
from ..vector.connection import get_client
from ..vector.embeddings import EmbeddingEngine
from ..schemas.retrieval import HybridResult
from .seed_retriever import retrieve_seeds
from .graph_expander import expand_graph
from .fusion import fuse_context
from .ranker import rank_context
from .dependency import question_direction, find_symbols


def hybrid_search(client, driver, engine, repo_url, query, seed_limit=5,
                  max_depth=None, fanout=8, context_limit=12):
    if not 1 <= seed_limit <= 20 or not seed_limit <= context_limit <= 100:
        raise ValueError("Invalid seed or context limit")
    seeds = retrieve_seeds(client, engine, repo_url, query, seed_limit)
    direction = question_direction(query)
    if direction != "both":
        # Prefer a unique explicitly named symbol over approximate semantic seeds.
        import re
        names = re.findall(r"`([\w.]+)(?:\(\))?`|\b([\w.]+)\(\)", query)
        explicit = list(dict.fromkeys(a or b for a, b in names))
        if len(explicit) == 1:
            matches = find_symbols(driver, repo_url, explicit[0])
            if len(matches) == 1:
                seeds = [matches[0].model_copy(update={"semantic_score": 1.0,
                         "seed_ids": [matches[0].graph_node_id]})]
    if max_depth is None:
        max_depth = 2 if direction == 'both' else 3
    expanded, edges = expand_graph(driver, repo_url, seeds, max_depth, fanout, direction=direction)
    entities, relationships = fuse_context(seeds, expanded, edges)
    ranked = rank_context(entities, context_limit)
    selected = {entity.graph_node_id for entity in ranked}
    return HybridResult(
        repository_url=repo_url, query=query, entities=ranked, traversal_direction=direction,
        relationships=[edge for edge in relationships
                       if edge.source_id in selected and edge.target_id in selected]
    )


def retrieve_hybrid(repo_url, query, engine=None, **options):
    engine = engine if engine is not None else EmbeddingEngine()
    client = get_client()
    try:
        with get_driver() as driver:
            return hybrid_search(client, driver, engine, repo_url, query, **options)
    finally:
        client.close()
