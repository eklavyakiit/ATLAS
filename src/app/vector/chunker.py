from uuid import uuid5, NAMESPACE_URL

from ..schemas.chunks import CodeChunk
from ..schemas.entities import ParsedFile
from ..resolution.symbol_table import SymbolTable
from ..graph.nodes import scoped_id


def create_chunks(
    repo_url: str,
    parsed_files: list[ParsedFile]
) -> list[CodeChunk]:

    chunks = []

    symbol_table = SymbolTable(parsed_files)

    for local_id, entity in symbol_table.entities.items():

        entity_type = local_id.split(":")[0]

        graph_node_id = scoped_id(
            repo_url,
            local_id
        )

        chunk_id = str(
            uuid5(NAMESPACE_URL, graph_node_id)
        )

        content = (
            f"Entity: {entity_type}\n"
            f"Name: {entity.qualified_name}\n"
            f"File: {entity.file_path}\n"
            f"Docstring: {entity.docstring or ''}\n\n"
            f"Source Code:\n{entity.source_code}"
        )

        chunk = CodeChunk(
            chunk_id=chunk_id,
            graph_node_id=graph_node_id,
            repository_url=repo_url,
            entity_type=entity_type,
            name=entity.name,
            qualified_name=entity.qualified_name,
            file_path=entity.file_path,
            start_line=entity.start_line,
            end_line=entity.end_line,
            source_code=entity.source_code,
            docstring=entity.docstring,
            content=content
        )

        chunks.append(chunk)

    return chunks