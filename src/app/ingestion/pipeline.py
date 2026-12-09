from pathlib import Path

from .repository import clone_repository
from .file_scanner import scan_repository
from .file_reader import read_files, SourceFile


def ingest_repository(
    repo_url: str,
    destination: Path
) -> list[SourceFile]:

    # Step 1: Clone or reuse repository
    if destination.exists():

        if not (destination / ".git").is_dir():
            raise ValueError(
                f"Not a cloned Git repository: {destination}"
            )

        repo_root = destination

    else:
        repo_root = clone_repository(
            repo_url,
            destination
        )

    # Step 2: Discover supported files
    files = scan_repository(repo_root)

    # Step 3: Read source files
    source_files = read_files(files, repo_root)

    return source_files