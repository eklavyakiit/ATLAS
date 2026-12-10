from pathlib import Path
from src.app.graph.connection import get_driver
from src.app.retrieval.dependency import analyze_symbol
from src.app.generation.llm_client import GroqEngine
from src.app.generation.pipeline import generate_answer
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

        llm = GroqEngine()
        print("\nATLAS ready (exit to quit; /deps SYMBOL or /impact SYMBOL)")
        try:
            while True:
                try:
                    query = input("\nAsk ATLAS: ").strip()
                except (EOFError, KeyboardInterrupt):
                    break
                if query.lower() == "exit":
                    break
                if not query:
                    continue
                try:
                    command, _, symbol = query.partition(" ")
                    if command in ("/deps", "/impact"):
                        if not symbol.strip():
                            print("Usage: /deps SYMBOL or /impact SYMBOL")
                            continue
                        with get_driver() as driver:
                            for line in analyze_symbol(driver, repo_url, symbol.strip(),
                                                       "in" if command == "/impact" else "out"):
                                print(line)
                        continue
                    result = retrieve_hybrid(repo_url, query, engine=engine)
                    response = generate_answer(result, llm)
                    print(f"\nATLAS: {response.answer}")
                    if response.citations:
                        print("\nSources:")
                        for citation in response.citations:
                            print(f"[{citation.source_id}] {citation.file_path}:{citation.start_line}-{citation.end_line} ({citation.qualified_name})")
                    if response.insufficient_context:
                        print("\nNote: retrieved context is insufficient for a complete answer.")
                except ValueError as exc:
                    # Validation errors are reported without dumping untrusted model output.
                    cause = exc.__cause__
                    detail = str(cause) if isinstance(cause, ValueError) and type(cause) is ValueError else str(exc)
                    print(f"Question failed: {detail}")
                except Exception as exc:
                    print(f"Question failed: {type(exc).__name__}. Check configuration or connectivity.")
        finally:
            llm.close()

    except Exception as e:
        print(f"ATLAS pipeline failed: {e}")
        raise


if __name__ == "__main__":
    main()


