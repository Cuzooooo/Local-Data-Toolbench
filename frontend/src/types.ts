export type JsonRecord = Record<string, unknown>;

export interface ProjectRead {
  id: string;
  name: string;
  current_version: number;
  field_mapping: Record<string, string>;
}

export interface ToolDefinitionRead {
  id: string;
  name: string;
  category: string;
  description: string;
  status: "available" | string;
}

export interface UploadedFileRead {
  id: string;
  original_filename: string;
  sheet_name: string | null;
  row_count: number;
}

export interface DatasetRead {
  columns: string[];
  rows: JsonRecord[];
  total_rows: number;
  version: number;
}

export interface FieldMappingResponse {
  mapping: Record<string, string>;
  standard_fields: string[];
}

export interface CleaningRuleRequest {
  id: string;
  rule_type:
    | "merge_files"
    | "standardize_fields"
    | "deduplicate"
    | "spec_limit_check"
    | "anomaly_marking";
  enabled: boolean;
  order: number;
  target_columns: string[];
  options: JsonRecord;
}

export interface RulePreviewRead {
  rule_id: string;
  rule_type: string;
  enabled: boolean;
  affected_rows: number;
  sample_rows: JsonRecord[];
  before_after: JsonRecord[];
  warnings: string[];
  summary: JsonRecord;
}

export interface RulesPreviewResponse {
  current_rows: number;
  preview_rows: number;
  rule_previews: RulePreviewRead[];
  sample_rows: JsonRecord[];
  warnings: string[];
}

export interface RulesApplyResponse {
  version: number;
  total_rows: number;
  rule_runs: RulePreviewRead[];
  rollback_version: number;
  sample_rows: JsonRecord[];
}

export interface ExportResponse {
  export_id: string;
  files: Record<string, string>;
  summary: JsonRecord;
}
