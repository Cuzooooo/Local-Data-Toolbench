import { useMemo, useState } from "react";
import {
  flexRender,
  getCoreRowModel,
  getSortedRowModel,
  type ColumnDef,
  type SortingState,
  useReactTable
} from "@tanstack/react-table";
import { Alert, Empty, Input, Select, Space, Spin, Tag, Typography } from "antd";
import { SearchOutlined } from "@ant-design/icons";
import type { DatasetRead, JsonRecord } from "../types";
import { zh } from "../i18n";

const { Text } = Typography;

interface DatasetTableProps {
  dataset: DatasetRead | null;
  loading: boolean;
  error?: string | null;
  limit: number;
  onLimitChange: (limit: number) => void;
}

function cellText(value: unknown): string {
  if (value === null || value === undefined || value === "") {
    return "-";
  }
  if (typeof value === "boolean") {
    return value ? "是" : "否";
  }
  if (typeof value === "object") {
    return JSON.stringify(value);
  }
  return String(value);
}

export function DatasetTable({
  dataset,
  loading,
  error,
  limit,
  onLimitChange
}: DatasetTableProps) {
  const [search, setSearch] = useState("");
  const [sorting, setSorting] = useState<SortingState>([]);

  const columns = useMemo<ColumnDef<JsonRecord>[]>(
    () =>
      (dataset?.columns ?? []).map((column) => ({
        id: column,
        accessorFn: (row) => row[column],
        header: column,
        cell: (info) => (
          <span className="dataset-cell" title={cellText(info.getValue())}>
            {cellText(info.getValue())}
          </span>
        )
      })),
    [dataset?.columns]
  );

  const rows = useMemo(() => {
    const sourceRows = dataset?.rows ?? [];
    const query = search.trim().toLowerCase();
    if (!query) {
      return sourceRows;
    }
    return sourceRows.filter((row) =>
      Object.values(row).some((value) => cellText(value).toLowerCase().includes(query))
    );
  }, [dataset?.rows, search]);

  const table = useReactTable({
    data: rows,
    columns,
    state: { sorting },
    onSortingChange: setSorting,
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel()
  });

  if (error) {
    return <Alert type="error" showIcon message={zh.datasetError} description={error} />;
  }

  if (loading) {
      return (
        <div className="empty-panel">
          <Spin />
        <Text type="secondary">{zh.datasetLoading}</Text>
        </div>
      );
  }

  if (!dataset || dataset.columns.length === 0) {
      return (
        <Empty
          image={Empty.PRESENTED_IMAGE_SIMPLE}
          description={zh.noRowsAvailable}
        />
      );
  }

  return (
    <div className="dataset-table-wrap">
      <div className="table-toolbar">
        <Space wrap>
          <Input
            className="table-search"
            allowClear
            prefix={<SearchOutlined />}
            placeholder={zh.searchRows}
            value={search}
            onChange={(event) => setSearch(event.target.value)}
          />
          <Select
            value={limit}
            onChange={onLimitChange}
            options={[
              { value: 50, label: zh.rowSample(50) },
              { value: 100, label: zh.rowSample(100) },
              { value: 250, label: zh.rowSample(250) }
            ]}
          />
        </Space>
        <Space wrap size={8}>
          <Tag color="default">
            {zh.version} {dataset.version}
          </Tag>
          <Tag color="green">{zh.totalRows(dataset.total_rows)}</Tag>
          {search && <Tag color="gold">{zh.matchingRows(rows.length)}</Tag>}
        </Space>
      </div>

      <div className="table-scroll" role="region" aria-label={zh.currentDatasetTable}>
        <table className="dataset-table">
          <thead>
            {table.getHeaderGroups().map((headerGroup) => (
              <tr key={headerGroup.id}>
                {headerGroup.headers.map((header) => (
                  <th key={header.id}>
                    <button
                      className="table-sort-button"
                      type="button"
                      onClick={header.column.getToggleSortingHandler()}
                    >
                      {flexRender(header.column.columnDef.header, header.getContext())}
                      <span aria-hidden="true">
                        {{
                          asc: " up",
                          desc: " down"
                        }[header.column.getIsSorted() as string] ?? ""}
                      </span>
                    </button>
                  </th>
                ))}
              </tr>
            ))}
          </thead>
          <tbody>
            {table.getRowModel().rows.length === 0 ? (
              <tr>
                <td colSpan={columns.length}>
                  <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description={zh.noSampleMatch} />
                </td>
              </tr>
            ) : (
              table.getRowModel().rows.map((row) => (
                <tr key={row.id}>
                  {row.getVisibleCells().map((cell) => (
                    <td key={cell.id}>
                      {flexRender(cell.column.columnDef.cell, cell.getContext())}
                    </td>
                  ))}
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
