from typing import Any

from pydantic import BaseModel, Field


STANDARD_FIELDS = [
    "source_file",
    "source_sheet",
    "source_row",
    "sn",
    "part_no",
    "batch_no",
    "work_order",
    "inspection_item",
    "measured_value",
    "unit",
    "lower_limit",
    "upper_limit",
    "result",
    "test_time",
]


class ProjectCreate(BaseModel):
    name: str = "Inspection data cleaning project"


class ProjectRead(BaseModel):
    id: str
    name: str
    current_version: int
    field_mapping: dict[str, str]


class ToolDefinitionRead(BaseModel):
    id: str
    name: str
    category: str
    description: str
    status: str = "available"


class UploadedFileRead(BaseModel):
    id: str
    original_filename: str
    sheet_name: str | None
    row_count: int


class DatasetRead(BaseModel):
    columns: list[str]
    rows: list[dict[str, Any]]
    total_rows: int
    version: int


class FieldMappingRequest(BaseModel):
    mapping: dict[str, str]


class FieldMappingResponse(BaseModel):
    mapping: dict[str, str]
    standard_fields: list[str] = Field(default_factory=lambda: STANDARD_FIELDS)


class CleaningRuleRequest(BaseModel):
    id: str
    rule_type: str
    enabled: bool = True
    order: int = 0
    target_columns: list[str] = Field(default_factory=list)
    options: dict[str, Any] = Field(default_factory=dict)


class RulePreviewRead(BaseModel):
    rule_id: str
    rule_type: str
    enabled: bool
    affected_rows: int = 0
    sample_rows: list[dict[str, Any]] = Field(default_factory=list)
    before_after: list[dict[str, Any]] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    summary: dict[str, Any] = Field(default_factory=dict)


class RulesPreviewRequest(BaseModel):
    rules: list[CleaningRuleRequest]


class RulesPreviewResponse(BaseModel):
    current_rows: int
    preview_rows: int
    rule_previews: list[RulePreviewRead]
    sample_rows: list[dict[str, Any]]
    warnings: list[str] = Field(default_factory=list)


class RulesApplyRequest(BaseModel):
    rules: list[CleaningRuleRequest]


class RulesApplyResponse(BaseModel):
    version: int
    total_rows: int
    rule_runs: list[RulePreviewRead]
    rollback_version: int
    sample_rows: list[dict[str, Any]]


class ExportResponse(BaseModel):
    export_id: str
    files: dict[str, str]
    summary: dict[str, Any]
