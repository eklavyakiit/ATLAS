from pathlib import Path

from qdrant_client.models import (
    Filter,
    FieldCondition,
    MatchValue
)

from src.app.ingestion.pipeline import ingest_repository
from src.app.parsing.pipeline import parse_repository

from src.app.vector.chunker import create_chunks
from src.app.vector.embeddings import EmbeddingEngine
from src.app.vector.indexer import index_chunks

from src.app.vector.connection import (
    get_client,
    ensure_collection,
    COLLECTION_NAME
)


def main():

    repo_url = (
        "https://github.com/eklavyakiit/mini_commerce.git"
    )

    destination = Path("workspace") / "mini_commerce"

    source_files = ingest_repository(
        repo_url, destination
    )

    parsed_files = parse_repository(source_files)

    chunks = create_chunks(repo_url, parsed_files)

    print(f"Generated {len(chunks)} chunks")

    engine = EmbeddingEngine()

    client = get_client()

    try:

        ensure_collection(client, engine.dimension)

        indexed = index_chunks(client, engine, chunks)

        count = client.count(
            collection_name=COLLECTION_NAME,
            count_filter=Filter(
                must=[
                    FieldCondition(
                        key="repository_url",
                        match=MatchValue(value=repo_url)
                    )
                ]
            ),
            exact=True
        )

        print("\nVector Indexing Summary")
        print(f"Generated chunks: {len(chunks)}")
        print(f"Indexed chunks: {indexed}")
        print(f"Stored repository points: {count.count}")

    finally:

        client.close()


if __name__ == "__main__":
    main()