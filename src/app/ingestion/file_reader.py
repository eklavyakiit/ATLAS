from pathlib import Path
from pydantic import BaseModel


class SourceFile(BaseModel):
    filename: str
    relative_path: str
    language: str
    content: str
    size_bytes: int
    line_count: int


LANGUAGE_MAP = {
    ".py": "python",
    ".js": "javascript",
    ".ts": "typescript",
    ".go": "go",
    ".cpp": "cpp",
    ".c": "c",
    ".h": "c_cpp_header",
    ".java": "java",
    ".rs": "rust",
}


def read_file(
    file_path: Path,
    repo_root: Path
) -> SourceFile:

    content = file_path.read_text(encoding="utf-8")

    language = LANGUAGE_MAP.get(
        file_path.suffix.lower(),
        "unknown"
    )

    return SourceFile(
        filename=file_path.name,
        relative_path=file_path.relative_to(
            repo_root
        ).as_posix(),
        language=language,
        content=content,
        size_bytes=file_path.stat().st_size,
        line_count=len(content.splitlines())
    )

def read_files(
    files: list[Path],
    repo_root: Path
) -> list[SourceFile]:

    source_files = []

    for file in files:
        try:
            source_file = read_file(file, repo_root)
            source_files.append(source_file)

        except (OSError, UnicodeError, ValueError) as e:
            print(f"Skipping {file}: {e}")

    return source_files