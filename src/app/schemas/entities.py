from pydantic import BaseModel, Field


class FunctionEntity(BaseModel):

    name: str
    qualified_name: str
    parent_scope: str | None = None
    file_path: str
    start_line: int
    end_line: int
    parameters: list[str]
    return_type: str | None = None
    docstring: str | None = None
    source_code: str
    is_async: bool = False

class ClassEntity(BaseModel):

    name: str
    qualified_name: str
    parent_scope: str | None = None
    file_path: str
    start_line: int
    end_line: int
    base_classes: list[str]
    methods: list[str]
    docstring: str | None = None
    source_code: str


class ImportEntity(BaseModel):

    file_path: str
    module: str | None = None
    imported_name: str
    alias: str | None = None
    level: int = 0
    line_number: int
    is_from_import: bool = False


class CallEntity(BaseModel):
    caller: str | None = None
    callee: str
    file_path: str
    line_number: int
    column: int
    arguments: list[str]


class ParsedFile(BaseModel):
    file_path: str
    functions: list[FunctionEntity] = Field(default_factory=list)
    classes: list[ClassEntity] = Field(default_factory=list)
    imports: list[ImportEntity] = Field(default_factory=list)
    calls: list[CallEntity] = Field(default_factory=list)
    error: str | None = None
