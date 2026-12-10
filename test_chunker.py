from pathlib import Path

from src.app.ingestion.pipeline import ingest_repository
from src.app.parsing.pipeline import parse_repository
from src.app.vector.chunker import create_chunks


repo_url = "https://github.com/eklavyakiit/mini_commerce.git"

destination = Path("workspace") / "mini_commerce"

source_files = ingest_repository(repo_url, destination)

parsed_files = parse_repository(source_files)

chunks = create_chunks(repo_url, parsed_files)

print(f"Total chunks: {len(chunks)}")

for chunk in chunks[:3]:

    print("-" * 60)

    print(f"Chunk ID: {chunk.chunk_id}")
    print(f"Graph Node ID: {chunk.graph_node_id}")
    print(f"Type: {chunk.entity_type}")
    print(f"File: {chunk.file_path}")

    print("\nContent:")
    print(chunk.content)