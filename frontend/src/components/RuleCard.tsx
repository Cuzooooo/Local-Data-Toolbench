import {
  Alert,
  Card,
  Checkbox,
  Descriptions,
  InputNumber,
  Select,
  Space,
  Switch,
  Tag,
  Tooltip,
  Typography
} from "antd";
import {
  CheckCircleOutlined,
  FieldTimeOutlined,
  OrderedListOutlined,
  WarningOutlined
} from "@ant-design/icons";
import type { CleaningRuleRequest, RulePreviewRead } from "../types";
import { zh } from "../i18n";

const { Text } = Typography;

const RULE_COPY: Record<string, { title: string; description: string }> = {
  merge_files: {
    title: zh.ruleMergeFilesTitle,
    description: zh.ruleMergeFilesDesc
  },
  standardize_fields: {
    title: zh.ruleStandardizeFieldsTitle,
    description: zh.ruleStandardizeFieldsDesc
  },
  deduplicate: {
    title: zh.ruleDeduplicateTitle,
    description: zh.ruleDeduplicateDesc
  },
  spec_limit_check: {
    title: zh.ruleSpecLimitTitle,
    description: zh.ruleSpecLimitDesc
  },
  anomaly_marking: {
    title: zh.ruleAnomalyTitle,
    description: zh.ruleAnomalyDesc
  }
};

interface RuleCardProps {
  rule: CleaningRuleRequest;
  preview?: RulePreviewRead;
  columns: string[];
  standardFields: string[];
  mappingCount: number;
  onChange: (rule: CleaningRuleRequest) => void;
}

function updateOption(rule: CleaningRuleRequest, key: string, value: unknown): CleaningRuleRequest {
  return {
    ...rule,
    options: {
      ...rule.options,
      [key]: value
    }
  };
}

function valueLabel(value: unknown): string {
  if (Array.isArray(value)) {
    return value.join(", ");
  }
  if (value === null || value === undefined || value === "") {
    return "-";
  }
  if (typeof value === "object") {
    return JSON.stringify(value);
  }
  return String(value);
}

function summaryLabel(key: string): string {
  const labels: Record<string, string> = {
    renamed_columns: "已重命名列",
    duplicate_rows: "重复行数",
    removed_rows: "已移除行数",
    marked_rows: "已标记行数",
    limit_violations: "限值违规数",
    result_conflicts: "结果冲突数",
    anomaly_rows: "异常行数",
    anomaly_rows_marked: "已标记异常行数",
    duplicate_rows_removed: "已移除重复行",
    duplicate_rows_marked: "已标记重复行"
  };
  return labels[key] ?? key;
}

export function RuleCard({
  rule,
  preview,
  columns,
  standardFields,
  mappingCount,
  onChange
}: RuleCardProps) {
  const copy = RULE_COPY[rule.rule_type];
  const allColumnOptions = Array.from(new Set([...standardFields, ...columns])).map((column) => ({
    label: column,
    value: column
  }));
  const requiredColumns =
    (rule.options.required_columns as string[] | undefined) ?? [
      "sn",
      "inspection_item",
      "measured_value"
    ];

  return (
    <Card className="rule-card" size="small">
      <div className="rule-card-header">
        <div>
          <Space size={8} wrap>
            <Text strong>{copy.title}</Text>
            <Tag color={rule.enabled ? "green" : "default"}>{rule.enabled ? zh.enabled : zh.disabled}</Tag>
            {preview && (
              <Tag color={preview.warnings.length ? "gold" : "blue"}>
                {preview.affected_rows.toLocaleString()} {zh.affected}
              </Tag>
            )}
          </Space>
          <p>{copy.description}</p>
        </div>
        <Switch
          checked={rule.enabled}
          onChange={(enabled) => onChange({ ...rule, enabled })}
          aria-label={`${copy.title}${rule.enabled ? "已启用" : "已停用"}`}
        />
      </div>

      <div className="rule-config-grid">
        <label className="field-control">
          <span>{zh.runOrder}</span>
          <InputNumber
            min={1}
            max={99}
            value={rule.order}
            addonBefore={<OrderedListOutlined />}
            onChange={(value) => onChange({ ...rule, order: Number(value ?? rule.order) })}
          />
        </label>

        {rule.rule_type === "standardize_fields" && (
          <div className="rule-static-note">
            <CheckCircleOutlined />
            {zh.ruleStandardizeNote(mappingCount)}
          </div>
        )}

        {rule.rule_type === "deduplicate" && (
          <>
            <label className="field-control field-control-wide">
              <span>{zh.duplicateKeyColumns}</span>
              <Select
                mode="multiple"
                allowClear
                placeholder={zh.selectKeyColumns}
                value={rule.target_columns}
                options={allColumnOptions}
                onChange={(target_columns) => onChange({ ...rule, target_columns })}
              />
            </label>
            <label className="field-control">
              <span>{zh.strategy}</span>
              <Select
                value={(rule.options.strategy as string | undefined) ?? "keep_latest"}
                options={[
                  { label: zh.keepLatest, value: "keep_latest" },
                  { label: zh.keepEarliest, value: "keep_earliest" },
                  { label: zh.markOnly, value: "mark_only" }
                ]}
                onChange={(value) => onChange(updateOption(rule, "strategy", value))}
              />
            </label>
            <label className="field-control">
              <span>{zh.timeColumn}</span>
              <Select
                showSearch
                optionFilterProp="label"
                value={(rule.options.time_column as string | undefined) ?? "test_time"}
                options={allColumnOptions}
                onChange={(value) => onChange(updateOption(rule, "time_column", value))}
              />
            </label>
          </>
        )}

        {rule.rule_type === "spec_limit_check" && (
          <div className="rule-static-note field-control-wide">
            <FieldTimeOutlined />
            {zh.ruleSpecLimitNote}
          </div>
        )}

        {rule.rule_type === "anomaly_marking" && (
          <>
            <label className="field-control">
              <span>{zh.zScoreThreshold}</span>
              <InputNumber
                min={1}
                max={10}
                step={0.5}
                value={(rule.options.z_score_threshold as number | undefined) ?? 3}
                onChange={(value) =>
                  onChange(updateOption(rule, "z_score_threshold", Number(value ?? 3)))
                }
              />
            </label>
            <label className="field-control field-control-wide">
              <span>{zh.requiredColumns}</span>
              <Checkbox.Group
                className="required-column-group"
                value={requiredColumns}
                options={["sn", "inspection_item", "measured_value", "unit", "test_time"].map(
                  (value) => ({ label: value, value })
                )}
                onChange={(values) =>
                  onChange(updateOption(rule, "required_columns", values as string[]))
                }
              />
            </label>
          </>
        )}

        {rule.rule_type === "merge_files" && (
          <div className="rule-static-note">
            <Tooltip title={zh.ruleMergeFilesNote}>
              <WarningOutlined />
            </Tooltip>
            {zh.ruleMergeFilesBody}
          </div>
        )}
      </div>

      {preview && (
        <div className="rule-preview">
          {preview.warnings.length > 0 && (
            <Alert
              type="warning"
              showIcon
              message={zh.ruleWarning}
              description={preview.warnings.join(" ")}
            />
          )}
          {Object.keys(preview.summary ?? {}).length > 0 && (
            <Descriptions size="small" column={{ xs: 1, sm: 2, lg: 3 }}>
              {Object.entries(preview.summary).map(([key, value]) => (
                <Descriptions.Item label={summaryLabel(key)} key={key}>
                  {valueLabel(value)}
                </Descriptions.Item>
              ))}
            </Descriptions>
          )}
          {preview.before_after.length > 0 && (
            <Space size={[4, 4]} wrap>
              {preview.before_after.slice(0, 6).map((item, index) => (
                <Tag key={`${preview.rule_id}-${index}`}>
                  {valueLabel(item.before)} → {valueLabel(item.after)}
                </Tag>
              ))}
            </Space>
          )}
        </div>
      )}
    </Card>
  );
}
