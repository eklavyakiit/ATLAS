from pathlib import Path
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

    except Exception as e:
        print(f"ATLAS pipeline failed: {e}")
        raise


if __name__ == "__main__":
    main()