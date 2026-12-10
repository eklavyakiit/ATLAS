from pathlib import Path

from src.app.ingestion.pipeline import ingest_repository
from src.app.parsing.pipeline import parse_repository
from src.app.vector.chunker import create_chunks
from src.app.vector.embeddings import EmbeddingEngine


repo_url = "https://github.com/eklavyakiit/mini_commerce.git"

destination = Path("workspace") / "mini_commerce"

source_files = ingest_repository(repo_url, destination)

parsed_files = parse_repository(source_files)

chunks = create_chunks(repo_url, parsed_files)

engine = EmbeddingEngine()

embeddings = engine.embed_chunks(chunks)

print("\nEmbedding Summary")

print(f"Total chunks: {len(chunks)}")
print(f"Total embeddings: {len(embeddings)}")
print(f"Vector dimension: {engine.dimension}")

if embeddings:
    print(f"First embedding: {embeddings[0][:10]}")

query = "How is the total price of an order calculated?"

query_embedding = engine.embed_query(query)

print("\nQuery Embedding")

print(f"Query: {query}")
print(f"Dimension: {len(query_embedding)}")
print(f"Vector: {query_embedding[:10]}")

assert len(embeddings) == len(chunks)
assert len(query_embedding) == engine.dimension

print("\nEmbedding test successful!")