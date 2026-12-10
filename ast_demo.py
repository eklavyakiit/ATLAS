from pathlib import Path

from src.app.ingestion.pipeline import ingest_repository
from src.app.parsing.pipeline import parse_repository

repo_url = "https://github.com/eklavyakiit/mini_commerce.git"
destination = Path("workspace") / "mini_commerce"

for file in parse_repository(ingest_repository(repo_url, destination)):
    print(f"\nFile: {file.file_path}")
    if file.error:
        print(file.error)
        continue

    for cls in file.classes:
        print(f"  Class: {cls.qualified_name}")
    for func in file.functions:
        print(f"  Function: {func.qualified_name}")
    for item in file.imports:
        print(f"  Import: {item.model_dump_json()}")
    for call in file.calls:
        print(f"  Call: {call.caller or '<module>'} -> {call.callee}")
