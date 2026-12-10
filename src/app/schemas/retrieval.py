from pydantic import BaseModel, Field


class GraphEdge(BaseModel):
    source_id: str
    target_id: str
    relationship: str
    status: str | None = None


class ContextEntity(BaseModel):
    graph_node_id: str
    entity_type: str
    qualified_name: str
    file_path: str
    start_line: int
    end_line: int
    source_code: str
    docstring: str | None = None
    semantic_score: float | None = None
    depth: int = 0
    seed_ids: list[str] = Field(default_factory=list)
    rank_score: float = 0.0


class HybridResult(BaseModel):
    repository_url: str
    query: str
    entities: list[ContextEntity]
    relationships: list[GraphEdge]
    traversal_direction: str = 'both'
