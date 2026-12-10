from ..graph.connection import get_driver
from ..vector.connection import get_client
from ..vector.embeddings import EmbeddingEngine
from ..schemas.retrieval import HybridResult
from .seed_retriever import retrieve_seeds
from .graph_expander import expand_graph
from .fusion import fuse_context
from .ranker import rank_context


def hybrid_search(client, driver, engine, repo_url, query, seed_limit=5,
                  max_depth=2, fanout=8, context_limit=12):
    if not 1 <= seed_limit <= 20 or not seed_limit <= context_limit <= 100:
        raise ValueError("Invalid seed or context limit")
    seeds = retrieve_seeds(client, engine, repo_url, query, seed_limit)
    expanded, edges = expand_graph(driver, repo_url, seeds, max_depth, fanout)
    entities, relationships = fuse_context(seeds, expanded, edges)
    ranked = rank_context(entities, context_limit)
    selected = {entity.graph_node_id for entity in ranked}
    return HybridResult(
        repository_url=repo_url, query=query, entities=ranked,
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
