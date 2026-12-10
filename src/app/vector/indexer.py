from qdrant_client import QdrantClient
from qdrant_client.models import PointStruct

from ..schemas.chunks import CodeChunk
from .connection import COLLECTION_NAME
from .embeddings import EmbeddingEngine


def index_chunks(
    client: QdrantClient,
    engine: EmbeddingEngine,
    chunks: list[CodeChunk],
    batch_size: int = 64
) -> int:

    if batch_size <= 0:
        raise ValueError("Batch size must be positive")

    if not chunks:
        return 0

    total_indexed = 0

    for i in range(0, len(chunks), batch_size):

        batch = chunks[i:i + batch_size]

        embeddings = engine.embed_chunks(batch)

        points = []

        for chunk, embedding in zip(
            batch, embeddings, strict=True
        ):

            point = PointStruct(
                id=chunk.chunk_id,
                vector=embedding,
                payload=chunk.model_dump(mode="json")
            )

            points.append(point)

        client.upsert(
            collection_name=COLLECTION_NAME,
            points=points,
            wait=True
        )

        total_indexed += len(points)

        print(
            f"Indexed {total_indexed}/{len(chunks)} chunks"
        )

    return total_indexed