
from pathlib import Path


SUPPORTED_EXTENSIONS = {".py"}

IGNORED_DIRECTORIES = {
    ".git",
    ".venv",
    "venv",
    "__pycache__",
    "node_modules",
    "build",
    "dist",
    ".pytest_cache",
    "docs"
}

MAX_FILE_SIZE = 1024 * 1024


def scan_repository(repo_path: Path) -> list[Path]:

    source_files = []

    for path in repo_path.rglob("*"):

        if not path.is_file() or path.is_symlink():
            continue

        relative_path = path.relative_to(repo_path)

        if any(
            part in IGNORED_DIRECTORIES
            for part in relative_path.parts[:-1]
        ):
            continue

        if path.suffix.lower() not in SUPPORTED_EXTENSIONS:
            continue

        if path.stat().st_size > MAX_FILE_SIZE:
            continue

        source_files.append(path)

    return sorted(source_files)
