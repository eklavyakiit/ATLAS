from ..schemas.entities import ParsedFile
from .chunker import create_chunks
from .connection import get_client, ensure_collection, COLLECTION_NAME
from .embeddings import EmbeddingEngine
from .indexer import index_chunks
from .search import repository_filter, search_code


def build_vector_index(repo_url: str, parsed_files: list[ParsedFile],
                       engine: EmbeddingEngine | None = None) -> dict:
    """Index already parsed entities without cloning or parsing again."""
    chunks = create_chunks(repo_url, parsed_files)
    engine = engine if engine is not None else EmbeddingEngine()
    client = get_client()

    try:
        ensure_collection(client, engine.dimension)
        indexed = index_chunks(client, engine, chunks)
        stored = client.count(
            collection_name=COLLECTION_NAME,
            count_filter=repository_filter(repo_url),
            exact=True
        ).count
        return {"chunks": len(chunks), "indexed": indexed, "stored": stored}
    finally:
        client.close()


def retrieve_code(repo_url: str, query: str, limit: int = 5,
                  engine: EmbeddingEngine | None = None) -> list[dict]:
    """Search existing vectors without rebuilding the index."""
    engine = engine if engine is not None else EmbeddingEngine()
    client = get_client()
    try:
        return search_code(client, engine, repo_url, query, limit)
    finally:
        client.close()
