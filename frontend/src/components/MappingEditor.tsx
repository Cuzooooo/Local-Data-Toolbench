import { Alert, Button, Empty, Select, Space, Spin, Tag, Typography } from "antd";
import { SaveOutlined } from "@ant-design/icons";
import { zh } from "../i18n";

const { Text } = Typography;

interface MappingEditorProps {
  columns: string[];
  standardFields: string[];
  mapping: Record<string, string>;
  loading: boolean;
  saving: boolean;
  error?: string | null;
  disabled?: boolean;
  onMappingChange: (mapping: Record<string, string>) => void;
  onSave: () => void;
}

export function MappingEditor({
  columns,
  standardFields,
  mapping,
  loading,
  saving,
  error,
  disabled,
  onMappingChange,
  onSave
}: MappingEditorProps) {
  if (disabled) {
      return (
        <Empty
          image={Empty.PRESENTED_IMAGE_SIMPLE}
          description={zh.createProjectFirst}
        />
      );
  }

  if (loading) {
      return (
        <div className="empty-panel">
          <Spin />
        <Text type="secondary">{zh.loadingMappingSuggestions}</Text>
        </div>
      );
  }

  if (error) {
    return <Alert type="error" showIcon message={zh.fieldMappingUnavailable} description={error} />;
  }

  if (columns.length === 0) {
      return (
        <Empty
          image={Empty.PRESENTED_IMAGE_SIMPLE}
          description={zh.noSourceColumns}
        />
      );
  }

  const mappedCount = Object.values(mapping).filter(Boolean).length;
  const fieldOptions = standardFields.map((field) => ({
    label: field,
    value: field
  }));

  return (
    <div className="mapping-editor">
      <div className="section-action-row">
        <Space wrap>
          <Tag color="green">{zh.mappedCount(mappedCount)}</Tag>
          <Tag color="default">{zh.sourceColumnsCount(columns.length)}</Tag>
        </Space>
        <Button type="primary" icon={<SaveOutlined />} loading={saving} onClick={onSave}>
          {zh.saveMapping}
        </Button>
      </div>

      <div className="mapping-grid" role="table" aria-label={zh.fieldMapping}>
        <div className="mapping-row mapping-head" role="row">
          <div role="columnheader">{zh.sourceColumn}</div>
          <div role="columnheader">{zh.standardField}</div>
        </div>
        {columns.map((column) => (
          <div className="mapping-row" role="row" key={column}>
            <div className="source-column" role="cell">
              {column}
            </div>
            <div role="cell">
              <Select
                allowClear
                showSearch
                optionFilterProp="label"
                placeholder={zh.notMapped}
                value={mapping[column]}
                options={fieldOptions}
                onChange={(value) => {
                  const next = { ...mapping };
                  if (value) {
                    next[column] = value;
                  } else {
                    delete next[column];
                  }
                  onMappingChange(next);
                }}
              />
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
