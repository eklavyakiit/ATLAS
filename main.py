from pathlib import Path
from src.app.vector.embeddings import EmbeddingEngine
from src.app.vector.pipeline import build_vector_index
from src.app.retrieval.pipeline import retrieve_hybrid
from collections import Counter
from src.app.graph.pipeline import build_graph
from src.app.resolution.pipeline import resolve_repository
from src.app.ingestion.pipeline import ingest_repository
from src.app.parsing.pipeline import parse_repository


def main():

    repo_url = "https://github.com/eklavyakiit/mini_commerce.git"

    destination = Path("workspace") / "mini_commerce"

    print("Starting ATLAS ingestion pipeline...\n")

    try:
        source_files = ingest_repository(repo_url, destination)

        print("Repository ingestion successful!")
        print(f"Total files: {len(source_files)}\n")

        for file in source_files:

            print("-" * 60)
            print(f"Filename: {file.filename}")
            print(f"Path: {file.relative_path}")
            print(f"Language: {file.language}")
            print(f"Size: {file.size_bytes} bytes")
            print(f"Lines: {file.line_count}")

        print("-" * 60)

        total_lines = sum(file.line_count for file in source_files)

        print("\nIngestion Summary")
        print(f"Total source files: {len(source_files)}")
        print(f"Total lines of code: {total_lines}")

        parsed_files = parse_repository(source_files)
        successful = [file for file in parsed_files if file.error is None]

        print("\nParsing Summary")
        print(f"Successfully parsed: {len(successful)}/{len(parsed_files)}")
        for field in ("functions", "classes", "imports", "calls"):
            print(f"Total {field}: {sum(len(getattr(file, field)) for file in successful)}")

        for file in parsed_files:
            if file.error:
                print(f"Skipped {file.file_path}: {file.error}")

        resolution = resolve_repository(source_files, parsed_files)
        print("\nDependency Resolution Summary")
        for kind, count in sorted(Counter(r.relationship_type for r in resolution.relationships).items()):
            print(f"{kind}: {count}")
        for relationship in resolution.relationships:
            if relationship.relationship_type in ("IMPORTS", "CALLS", "INSTANTIATES", "USES", "INHERITS"):
                print(f"{relationship.source_id} --{relationship.relationship_type}--> {relationship.target_id} [{relationship.status}]")
        print("\nReference diagnostics:")
        for status, count in sorted(Counter(d.status for d in resolution.diagnostics).items()):
            print(f"{status}: {count}")

        print("\nKnowledge Graph Construction")
        summary = build_graph(repo_url, source_files, parsed_files, resolution)

        print("\nStored Nodes:")
        for row in summary["nodes"]:
            print(f"{', '.join(row['labels'])}: {row['total']}")

        print("\nStored Relationships:")
        for row in summary["relationships"]:
            print(f"{row['relationship']}: {row['total']}")

        print("\nATLAS graph pipeline completed!")

        print("\nVector Index Construction")
        engine = EmbeddingEngine()
        vector_summary = build_vector_index(repo_url, parsed_files, engine)
        print(f"Generated chunks: {vector_summary['chunks']}")
        print(f"Indexed chunks: {vector_summary['indexed']}")
        print(f"Stored repository points: {vector_summary['stored']}")

        print("\nATLAS hybrid search (type exit to quit)")
        while True:
            try:
                query = input("\nAsk ATLAS: ").strip()
            except (EOFError, KeyboardInterrupt):
                break
            if query.lower() == "exit":
                break
            if not query:
                continue
            result = retrieve_hybrid(repo_url, query, engine=engine)
            if not result.entities:
                print("No matching code found.")
            for entity in result.entities:
                origin = "semantic seed" if entity.semantic_score is not None else f"graph depth {entity.depth}"
                print(f"\n{entity.qualified_name} | {origin} | rank {entity.rank_score:.4f}")
                print(f"{entity.file_path}:{entity.start_line}-{entity.end_line}")
                print(entity.source_code)
            print("\nRelationships:")
            for edge in result.relationships:
                print(f"{edge.source_id} --{edge.relationship}--> {edge.target_id} [{edge.status}]")


    except Exception as e:
        print(f"ATLAS pipeline failed: {e}")
        raise


if __name__ == "__main__":
    main()


