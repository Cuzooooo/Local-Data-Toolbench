import { useEffect, useMemo, useRef, useState } from "react";
import {
  Alert,
  Button,
  ConfigProvider,
  Empty,
  Layout,
  List,
  message,
  Modal,
  Progress,
  Space,
  Spin,
  Statistic,
  Steps,
  Tag,
  Typography,
  Upload
} from "antd";
import type { RcFile, UploadFile } from "antd/es/upload/interface";
import {
  ApiOutlined,
  CloudUploadOutlined,
  CloudDownloadOutlined,
  DatabaseOutlined,
  DownloadOutlined,
  FileSearchOutlined,
  PlayCircleOutlined,
  PlusOutlined,
  ReloadOutlined,
  SaveOutlined,
  SettingOutlined,
  TableOutlined
} from "@ant-design/icons";
import zhCN from "antd/locale/zh_CN";
import { API_BASE_URL, api, backendFileUrl } from "./api";
import { DatasetTable } from "./components/DatasetTable";
import { MappingEditor } from "./components/MappingEditor";
import { RuleCard } from "./components/RuleCard";
import { zh } from "./i18n";
import { checkForUpdate, CURRENT_APP_VERSION } from "./updates";
import type {
  CleaningRuleRequest,
  DatasetRead,
  ExportResponse,
  FieldMappingResponse,
  ProjectRead,
  RulesPreviewResponse,
  ToolDefinitionRead,
  UploadedFileRead
} from "./types";
import "./styles.css";

const { Header, Content, Sider } = Layout;
const { Dragger } = Upload;
const { Title, Text, Paragraph } = Typography;

const DEFAULT_STANDARD_FIELDS = [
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
  "test_time"
];

const DEFAULT_RULES: CleaningRuleRequest[] = [
  {
    id: "rule-merge-files",
    rule_type: "merge_files",
    enabled: true,
    order: 10,
    target_columns: [],
    options: {}
  },
  {
    id: "rule-standardize-fields",
    rule_type: "standardize_fields",
    enabled: true,
    order: 20,
    target_columns: [],
    options: { mapping: {} }
  },
  {
    id: "rule-deduplicate",
    rule_type: "deduplicate",
    enabled: true,
    order: 30,
    target_columns: ["sn", "inspection_item"],
    options: { strategy: "keep_latest", time_column: "test_time" }
  },
  {
    id: "rule-spec-limit-check",
    rule_type: "spec_limit_check",
    enabled: true,
    order: 40,
    target_columns: [],
    options: {}
  },
  {
    id: "rule-anomaly-marking",
    rule_type: "anomaly_marking",
    enabled: true,
    order: 50,
    target_columns: [],
    options: {
      required_columns: ["sn", "inspection_item", "measured_value"],
      z_score_threshold: 3
    }
  }
];

const stepItems = [
  { title: "上传", icon: <CloudUploadOutlined /> },
  { title: "映射", icon: <FileSearchOutlined /> },
  { title: "规则", icon: <SettingOutlined /> },
  { title: "数据集", icon: <TableOutlined /> },
  { title: "导出", icon: <DownloadOutlined /> }
];

function errorMessage(error: unknown): string {
  if (error instanceof Error) {
    return error.message;
  }
  return "Unexpected error";
}

function mappedRules(
  rules: CleaningRuleRequest[],
  mapping: Record<string, string>
): CleaningRuleRequest[] {
  return rules
    .map((rule) =>
      rule.rule_type === "standardize_fields"
        ? { ...rule, options: { ...rule.options, mapping } }
        : rule
    )
    .sort((a, b) => a.order - b.order || a.id.localeCompare(b.id));
}

export default function App() {
  const [activeStep, setActiveStep] = useState(0);
  const [project, setProject] = useState<ProjectRead | null>(null);
  const [tools, setTools] = useState<ToolDefinitionRead[]>([]);
  const [fileList, setFileList] = useState<UploadFile[]>([]);
  const [uploadedFiles, setUploadedFiles] = useState<UploadedFileRead[]>([]);
  const [mappingResponse, setMappingResponse] = useState<FieldMappingResponse | null>(null);
  const [fieldMapping, setFieldMapping] = useState<Record<string, string>>({});
  const [rules, setRules] = useState<CleaningRuleRequest[]>(DEFAULT_RULES);
  const [preview, setPreview] = useState<RulesPreviewResponse | null>(null);
  const [dataset, setDataset] = useState<DatasetRead | null>(null);
  const [datasetLimit, setDatasetLimit] = useState(100);
  const [exportResponse, setExportResponse] = useState<ExportResponse | null>(null);
  const [globalError, setGlobalError] = useState<string | null>(null);
  const [mappingError, setMappingError] = useState<string | null>(null);
  const [datasetError, setDatasetError] = useState<string | null>(null);

  const [creating, setCreating] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [loadingMapping, setLoadingMapping] = useState(false);
  const [savingMapping, setSavingMapping] = useState(false);
  const [previewing, setPreviewing] = useState(false);
  const [applying, setApplying] = useState(false);
  const [loadingDataset, setLoadingDataset] = useState(false);
  const [exporting, setExporting] = useState(false);
  const initializedSession = useRef(false);
  const checkedForUpdates = useRef(false);

  const standardFields = mappingResponse?.standard_fields ?? DEFAULT_STANDARD_FIELDS;
  const effectiveRules = useMemo(() => mappedRules(rules, fieldMapping), [rules, fieldMapping]);
  const previewByRule = useMemo(
    () => new Map((preview?.rule_previews ?? []).map((item) => [item.rule_id, item])),
    [preview]
  );
  const progressPercent = useMemo(() => {
    const completed = [
      uploadedFiles.length > 0 || Boolean(dataset?.total_rows),
      Object.keys(fieldMapping).length > 0,
      Boolean(preview),
      Boolean(dataset?.columns.length),
      Boolean(exportResponse)
    ].filter(Boolean).length;
    return Math.round((completed / stepItems.length) * 100);
  }, [dataset, exportResponse, fieldMapping, preview, uploadedFiles.length]);
  const backendLabel = API_BASE_URL || window.location.origin;
  const inspectionTool =
    tools.find((tool) => tool.id === "inspection-cleaner") ?? {
      id: "inspection-cleaner",
      name: "检验数据清洗",
      category: "数据处理",
      description: "导入 CSV/Excel 检验数据并在本机完成清洗和导出。",
      status: "available"
    };

  useEffect(() => {
    if (initializedSession.current) {
      return;
    }
    initializedSession.current = true;
    void bootstrapLocalWorkspace();
  }, []);

  useEffect(() => {
    if (checkedForUpdates.current) {
      return;
    }
    checkedForUpdates.current = true;
    void notifyIfUpdateAvailable();
  }, []);

  function labelForSummaryKey(key: string): string {
    const labels: Record<string, string> = {
      project_id: "任务 ID",
      project_name: "任务名称",
      version: "版本",
      total_rows: "总行数",
      anomaly_rows: "异常行数",
      duplicate_rows: "重复行数",
      rule_runs: "规则执行数",
      renamed_columns: "已重命名列",
      duplicate_rows_removed: "已移除重复行",
      duplicate_rows_marked: "已标记重复行",
      limit_violations: "限值违规数",
      result_conflicts: "结果冲突数",
      anomaly_rows_marked: "已标记异常行"
    };
    return labels[key] ?? key;
  }

  function labelForExportKind(kind: string): string {
    const labels: Record<string, string> = {
      csv: "CSV 清洗结果",
      xlsx: "Excel 清洗结果",
      html: "HTML 报告"
    };
    return labels[kind] ?? kind.toUpperCase();
  }

  async function bootstrapLocalWorkspace(): Promise<boolean> {
    setCreating(true);
    setGlobalError(null);
    try {
      const [availableTools, created] = await Promise.all([
        api.getTools(),
        api.createInspectionSession()
      ]);
      setTools(availableTools);
      setProject(created);
      setFieldMapping(created.field_mapping ?? {});
      setUploadedFiles([]);
      setFileList([]);
      setDataset(null);
      setPreview(null);
      setExportResponse(null);
      setActiveStep(0);
      return true;
    } catch (error) {
      setGlobalError(errorMessage(error));
      return false;
    } finally {
      setCreating(false);
    }
  }

  async function handleNewSession() {
    const created = await bootstrapLocalWorkspace();
    if (created) {
      message.success(zh.localTaskCreated);
    }
  }

  async function notifyIfUpdateAvailable() {
    const update = await checkForUpdate();
    if (!update) {
      return;
    }

    Modal.confirm({
      title: `发现新版本 ${update.version}`,
      icon: <CloudDownloadOutlined />,
      okText: "立即更新",
      cancelText: "稍后提醒",
      content: (
        <Space direction="vertical" size={8}>
          <Text type="secondary">当前版本：{CURRENT_APP_VERSION}</Text>
          {update.notes ? (
            <Paragraph style={{ marginBottom: 0, whiteSpace: "pre-line" }}>
              {update.notes}
            </Paragraph>
          ) : (
            <Text>可以下载并安装最新版本。</Text>
          )}
        </Space>
      ),
      onOk: () => {
        window.open(update.downloadUrl, "_blank", "noopener,noreferrer");
      }
    });
  }

  async function refreshProject(projectId = project?.id) {
    if (!projectId) {
      return;
    }
    const nextProject = await api.getProject(projectId);
    setProject(nextProject);
    setFieldMapping(nextProject.field_mapping ?? {});
  }

  async function loadDataset(projectId = project?.id, limit = datasetLimit) {
    if (!projectId) {
      return;
    }
    setLoadingDataset(true);
    setDatasetError(null);
    try {
      const nextDataset = await api.getCurrentDataset(projectId, limit);
      setDataset(nextDataset);
    } catch (error) {
      setDatasetError(errorMessage(error));
    } finally {
      setLoadingDataset(false);
    }
  }

  async function loadMapping(projectId = project?.id) {
    if (!projectId) {
      return;
    }
    setLoadingMapping(true);
    setMappingError(null);
    try {
      const response = await api.getFieldMappingSuggestions(projectId);
      setMappingResponse(response);
      setFieldMapping((current) => ({ ...response.mapping, ...current }));
    } catch (error) {
      setMappingError(errorMessage(error));
    } finally {
      setLoadingMapping(false);
    }
  }

  async function handleUploadFiles() {
    if (!project) {
      message.warning(zh.createProjectFirst);
      return;
    }
    const files = fileList
      .map((file) => file.originFileObj)
      .filter((file): file is RcFile => Boolean(file));

    if (files.length === 0) {
      message.warning("请选择至少一个 CSV 或 Excel 文件。");
      return;
    }

    setUploading(true);
    setGlobalError(null);
    try {
      const uploaded = await api.uploadFiles(project.id, files);
      setUploadedFiles(uploaded);
      setFileList([]);
      setPreview(null);
      setExportResponse(null);
      await refreshProject(project.id);
      await Promise.all([loadDataset(project.id), loadMapping(project.id)]);
      setActiveStep(1);
      message.success(`${uploaded.length} 个文件或工作表导入记录已创建`);
    } catch (error) {
      setGlobalError(errorMessage(error));
    } finally {
      setUploading(false);
    }
  }

  async function handleSaveMapping() {
    if (!project) {
      return;
    }
    setSavingMapping(true);
    setMappingError(null);
    try {
      const saved = await api.saveFieldMapping(project.id, fieldMapping);
      setMappingResponse(saved);
      setProject({ ...project, field_mapping: saved.mapping });
      setFieldMapping(saved.mapping);
      setPreview(null);
      setActiveStep(2);
      message.success(zh.fieldMappingSaved);
    } catch (error) {
      setMappingError(errorMessage(error));
    } finally {
      setSavingMapping(false);
    }
  }

  async function handlePreviewRules() {
    if (!project) {
      message.warning(zh.createProjectFirst);
      return;
    }
    setPreviewing(true);
    setGlobalError(null);
    try {
      const response = await api.previewRules(project.id, effectiveRules);
      setPreview(response);
      setActiveStep(2);
      message.success(zh.previewRefreshed);
    } catch (error) {
      setGlobalError(errorMessage(error));
    } finally {
      setPreviewing(false);
    }
  }

  async function handleApplyRules() {
    if (!project) {
      return;
    }
    setApplying(true);
    setGlobalError(null);
    try {
      const response = await api.applyRules(project.id, effectiveRules);
      setPreview({
        current_rows: dataset?.total_rows ?? response.total_rows,
        preview_rows: response.total_rows,
        rule_previews: response.rule_runs,
        sample_rows: response.sample_rows,
        warnings: []
      });
      await refreshProject(project.id);
      await loadDataset(project.id);
      setExportResponse(null);
      setActiveStep(3);
      message.success(zh.rulesApplied(response.version));
    } catch (error) {
      setGlobalError(errorMessage(error));
    } finally {
      setApplying(false);
    }
  }

  async function handleExport() {
    if (!project) {
      return;
    }
    setExporting(true);
    setGlobalError(null);
    try {
      const response = await api.createExport(project.id);
      setExportResponse(response);
      setActiveStep(4);
      message.success(zh.exportCreated);
    } catch (error) {
      setGlobalError(errorMessage(error));
    } finally {
      setExporting(false);
    }
  }

  function updateRule(nextRule: CleaningRuleRequest) {
    setRules((current) => current.map((rule) => (rule.id === nextRule.id ? nextRule : rule)));
    setPreview(null);
  }

  const renderStep = () => {
    if (activeStep === 0) {
      return (
        <section className="workspace-section">
          <div className="section-header">
            <div>
              <Title level={2}>{zh.uploadTitle}</Title>
              <Paragraph>
                {zh.uploadDesc}
              </Paragraph>
            </div>
          </div>

          {!project ? (
            <div className="empty-panel">
              <Spin />
              <Text type="secondary">{zh.preparingLocalTask}</Text>
            </div>
          ) : (
            <>
              <Dragger
                multiple
                accept=".csv,.xlsx,.xls"
                fileList={fileList}
                beforeUpload={() => false}
                onChange={({ fileList: nextFileList }) => setFileList(nextFileList)}
              >
                <p className="ant-upload-drag-icon">
                  <CloudUploadOutlined />
                </p>
                <p className="ant-upload-text">{zh.dropFiles}</p>
                <p className="ant-upload-hint">{zh.supportedFiles}</p>
              </Dragger>

              <div className="section-action-row upload-actions">
                <Text type="secondary">{zh.filesStaged(fileList.length)}</Text>
                <Button
                  type="primary"
                  icon={<CloudUploadOutlined />}
                  loading={uploading}
                  onClick={handleUploadFiles}
                >
                  {zh.uploadAndImport}
                </Button>
              </div>

              {uploadedFiles.length > 0 && (
                <List
                  className="result-list"
                  header={zh.lastImported}
                  dataSource={uploadedFiles}
                  renderItem={(file) => (
                    <List.Item>
                      <List.Item.Meta
                        title={file.original_filename}
                        description={file.sheet_name ? `工作表：${file.sheet_name}` : zh.csvFile}
                      />
                      <Tag color="green">{file.row_count.toLocaleString()} 行</Tag>
                    </List.Item>
                  )}
                />
              )}
            </>
          )}
        </section>
      );
    }

    if (activeStep === 1) {
      return (
        <section className="workspace-section">
          <div className="section-header">
            <div>
              <Title level={2}>{zh.mapTitle}</Title>
              <Paragraph>
                {zh.mapDesc}
              </Paragraph>
            </div>
            <Button
              icon={<ReloadOutlined />}
              disabled={!project}
              loading={loadingMapping}
              onClick={() => loadMapping()}
            >
              {zh.refreshSuggestions}
            </Button>
          </div>

          <MappingEditor
            columns={dataset?.columns ?? []}
            standardFields={standardFields}
            mapping={fieldMapping}
            loading={loadingMapping}
            saving={savingMapping}
            error={mappingError}
            disabled={!project}
            onMappingChange={setFieldMapping}
            onSave={handleSaveMapping}
          />
        </section>
      );
    }

    if (activeStep === 2) {
      return (
        <section className="workspace-section">
          <div className="section-header">
            <div>
              <Title level={2}>{zh.rulesTitle}</Title>
              <Paragraph>
                {zh.rulesDesc}
              </Paragraph>
            </div>
            <Space wrap>
              <Button
                icon={<FileSearchOutlined />}
                loading={previewing}
                disabled={!project}
                onClick={handlePreviewRules}
              >
                {zh.previewRules}
              </Button>
              <Button
                type="primary"
                icon={<PlayCircleOutlined />}
                loading={applying}
                disabled={!project}
                onClick={handleApplyRules}
              >
                {zh.applyRules}
              </Button>
            </Space>
          </div>

          {!project ? (
            <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description={zh.createProjectFirst} />
          ) : (
            <>
              {previewing && (
                <div className="inline-loading">
                  <Spin />
                  <Text type="secondary">{zh.previewRunning}</Text>
                </div>
              )}
              {preview?.warnings.length ? (
                <Alert
                  className="section-alert"
                  type="warning"
                  showIcon
                  message={zh.previewWarnings}
                  description={preview.warnings.join(" ")}
                />
              ) : null}
              <div className="rule-list">
                {effectiveRules.map((rule) => (
                  <RuleCard
                    key={rule.id}
                    rule={rule}
                    columns={dataset?.columns ?? []}
                    standardFields={standardFields}
                    mappingCount={Object.keys(fieldMapping).length}
                    preview={previewByRule.get(rule.id)}
                    onChange={updateRule}
                  />
                ))}
              </div>
            </>
          )}
        </section>
      );
    }

    if (activeStep === 3) {
      return (
        <section className="workspace-section">
          <div className="section-header">
            <div>
              <Title level={2}>{zh.currentDatasetTitle}</Title>
              <Paragraph>
                {zh.currentDatasetDesc}
              </Paragraph>
            </div>
            <Button
              icon={<ReloadOutlined />}
              disabled={!project}
              loading={loadingDataset}
              onClick={() => loadDataset()}
            >
              {zh.refreshDataset}
            </Button>
          </div>
          <DatasetTable
            dataset={dataset}
            loading={loadingDataset}
            error={datasetError}
            limit={datasetLimit}
            onLimitChange={(limit) => {
              setDatasetLimit(limit);
              void loadDataset(project?.id, limit);
            }}
          />
        </section>
      );
    }

    return (
      <section className="workspace-section">
        <div className="section-header">
          <div>
            <Title level={2}>{zh.exportTitle}</Title>
            <Paragraph>{zh.exportDesc}</Paragraph>
          </div>
          <Button
            type="primary"
            icon={<SaveOutlined />}
            loading={exporting}
            disabled={!project}
            onClick={handleExport}
          >
            {zh.createExport}
          </Button>
        </div>

        {!project ? (
          <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description={zh.createProjectFirst} />
        ) : exporting ? (
          <div className="empty-panel">
            <Spin />
            <Text type="secondary">{zh.buildingExport}</Text>
          </div>
        ) : exportResponse ? (
          <div className="export-grid">
            <div className="export-summary">
              <Title level={3}>{zh.exportSummary}</Title>
              <div className="metric-grid compact">
                {Object.entries(exportResponse.summary).map(([key, value]) => (
                  <Statistic key={key} title={labelForSummaryKey(key)} value={String(value)} />
                ))}
              </div>
            </div>
            <List
              className="result-list"
              header={zh.downloads}
              dataSource={Object.entries(exportResponse.files)}
              renderItem={([kind, href]) => (
                <List.Item
                  actions={[
                    <Button
                      key={kind}
                      icon={<DownloadOutlined />}
                      href={backendFileUrl(href)}
                      target="_blank"
                    >
                      {zh.download}
                    </Button>
                  ]}
                >
                  <List.Item.Meta
                    title={labelForExportKind(kind)}
                    description={backendFileUrl(href)}
                  />
                </List.Item>
              )}
            />
          </div>
        ) : (
          <Empty
            image={Empty.PRESENTED_IMAGE_SIMPLE}
            description={zh.noExportYet}
          />
        )}
      </section>
    );
  };

  return (
    <ConfigProvider
      locale={zhCN}
      theme={{
        token: {
          colorPrimary: "#167c6b",
          borderRadius: 6,
          fontFamily:
            "Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, Segoe UI, sans-serif"
        },
        components: {
          Card: { borderRadiusLG: 8 },
          Button: { controlHeight: 36 },
          Input: { controlHeight: 36 },
          Select: { controlHeight: 36 }
        }
      }}
    >
      <Layout className="app-shell">
        <Sider className="app-sider" width={304}>
          <div className="brand-block">
            <div className="brand-icon">
              <ApiOutlined />
            </div>
            <div>
              <Title level={1}>{zh.localToolbox}</Title>
              <Text>{zh.appSubtitle}</Text>
            </div>
          </div>

          <div className="tool-card active">
            <Space direction="vertical" size={4}>
              <Text type="secondary">{inspectionTool.category}</Text>
              <Text strong>{inspectionTool.name}</Text>
              <Text className="tool-description">{inspectionTool.description}</Text>
            </Space>
          </div>

          <div className="project-status">
            <Text type="secondary">{zh.activeLocalTask}</Text>
            {project ? (
              <>
                <Text strong>{project.name}</Text>
                <Space wrap size={6}>
                  <Tag color="green">v{project.current_version}</Tag>
                  <Tag color="default">
                    {dataset?.total_rows?.toLocaleString() ?? 0} 行
                  </Tag>
                </Space>
              </>
            ) : (
              <Text strong>{zh.preparingLocalTask}</Text>
            )}
            <Progress percent={progressPercent} showInfo={false} />
          </div>

          <Steps
            className="workflow-steps"
            direction="vertical"
            current={activeStep}
            items={stepItems}
            onChange={setActiveStep}
          />
        </Sider>

        <Layout>
          <Header className="app-header">
            <div>
              <Text type="secondary">{zh.localRuntime}</Text>
              <Text strong>{backendLabel}</Text>
            </div>
            <Space wrap>
              <Button
                icon={<PlusOutlined />}
                loading={creating}
                onClick={handleNewSession}
              >
                {zh.newLocalTask}
              </Button>
              <Button
                icon={<DatabaseOutlined />}
                disabled={!project}
                loading={loadingDataset}
                onClick={() => loadDataset()}
              >
                {zh.refreshDataset}
              </Button>
              <Button
                type="primary"
                icon={<DownloadOutlined />}
                disabled={!project}
                loading={exporting}
                onClick={handleExport}
              >
                {zh.createExport}
              </Button>
            </Space>
          </Header>

          <Content className="app-content">
            {globalError && (
              <Alert
                className="section-alert"
                type="error"
                showIcon
                closable
                message={zh.requestFailed}
                description={globalError}
                onClose={() => setGlobalError(null)}
              />
            )}

            <div className="metric-grid">
              <Statistic title={zh.version} value={project?.current_version ?? 0} />
              <Statistic title={zh.loadedRows} value={dataset?.total_rows ?? 0} />
              <Statistic title={zh.mappedFields} value={Object.keys(fieldMapping).length} />
              <Statistic title={zh.enabledRules} value={rules.filter((rule) => rule.enabled).length} />
            </div>

            {renderStep()}
          </Content>
        </Layout>
      </Layout>
    </ConfigProvider>
  );
}
