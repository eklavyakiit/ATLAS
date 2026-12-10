from qdrant_client import QdrantClient, models

from ..schemas.chunks import CodeChunk
from .connection import COLLECTION_NAME
from .embeddings import EmbeddingEngine


def repository_filter(repo_url: str) -> models.Filter:
    if not repo_url.strip():
        raise ValueError("Repository URL cannot be empty")
    return models.Filter(must=[
        models.FieldCondition(
            key="repository_url",
            match=models.MatchValue(value=repo_url)
        )
    ])


def search_code(
    client: QdrantClient,
    engine: EmbeddingEngine,
    repo_url: str,
    query: str,
    limit: int = 5
) -> list[dict]:
    """Find relevant code in one repository, ranked by similarity."""
    if not query.strip():
        raise ValueError("Query cannot be empty")
    if limit <= 0:
        raise ValueError("Limit must be positive")

    result = client.query_points(
        collection_name=COLLECTION_NAME,
        query=engine.embed_query(query),
        query_filter=repository_filter(repo_url),
        limit=limit,
        with_payload=True,
        with_vectors=False
    )

    return [
        {
            "score": point.score,
            "chunk": CodeChunk.model_validate(point.payload)
        }
        for point in result.points
    ]
