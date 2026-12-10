from ..schemas.retrieval import ContextEntity
from ..vector.search import search_code


def retrieve_seeds(client, engine, repo_url, query, limit=5):
    seeds = []
    for hit in search_code(client, engine, repo_url, query, limit):
        chunk = hit["chunk"]
        seeds.append(ContextEntity(
            **chunk.model_dump(include={
                "graph_node_id", "entity_type", "qualified_name",
                "file_path", "start_line", "end_line", "source_code", "docstring"
            }),
            semantic_score=hit["score"],
            seed_ids=[chunk.graph_node_id]
        ))
    return seeds
