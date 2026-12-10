from ..ingestion.file_reader import SourceFile
from ..schemas.entities import ParsedFile
from .python_parser import (
    parse_python,
    extract_functions,
    extract_classes,
    extract_imports,
    extract_calls,
)
from .scope_visitor import build_scope_map


def parse_file(source_file: SourceFile) -> ParsedFile:
    if source_file.language != "python":
        return ParsedFile(
            file_path=source_file.relative_path,
            error=f"Unsupported language: {source_file.language}",
        )

    try:
        tree = parse_python(source_file.content)
    except SyntaxError as exc:
        return ParsedFile(
            file_path=source_file.relative_path,
            error=f"Syntax error at line {exc.lineno}: {exc.msg}",
        )

    scope_map = build_scope_map(tree)

    return ParsedFile(
        file_path=source_file.relative_path,
        functions=extract_functions(tree, source_file, scope_map),
        classes=extract_classes(tree, source_file, scope_map),
        imports=extract_imports(tree, source_file),
        calls=extract_calls(tree, source_file),
    )


def parse_repository(source_files: list[SourceFile]) -> list[ParsedFile]:
    return [parse_file(source_file) for source_file in source_files]
