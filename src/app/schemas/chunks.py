from pydantic import BaseModel


class CodeChunk(BaseModel):

    chunk_id: str
    graph_node_id: str
    repository_url: str

    entity_type: str
    name: str
    qualified_name: str

    file_path: str
    start_line: int
    end_line: int

    source_code: str
    docstring: str | None = None

    content: str