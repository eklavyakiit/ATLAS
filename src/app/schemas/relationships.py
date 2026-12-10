from pydantic import BaseModel, Field
from typing import Literal

Status = Literal["resolved", "inferred", "ambiguous", "external", "unresolved"]


class Relationship(BaseModel):
    source_id: str
    target_id: str
    relationship_type: Literal["CONTAINS", "DEFINES", "IMPORTS", "CALLS", "INHERITS", "INSTANTIATES", "USES"]
    file_path: str
    line_number: int | None = None
    column: int | None = None
    status: Status = "resolved"


class ReferenceDiagnostic(BaseModel):
    file_path: str
    scope: str | None = None
    reference: str
    kind: str
    line_number: int
    status: Status
    reason: str
    candidates: list[str] = Field(default_factory=list)


class ResolutionResult(BaseModel):
    relationships: list[Relationship] = Field(default_factory=list)
    diagnostics: list[ReferenceDiagnostic] = Field(default_factory=list)
