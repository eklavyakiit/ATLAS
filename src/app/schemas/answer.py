from pydantic import BaseModel, Field


class SourceCitation(BaseModel):
    source_id: str
    qualified_name: str
    file_path: str
    start_line: int
    end_line: int


class ModelAnswer(BaseModel):
    answer: str = Field(min_length=1)
    insufficient_context: bool


class AtlasAnswer(BaseModel):
    answer: str
    citations: list[SourceCitation]
    insufficient_context: bool
