import type {
  CleaningRuleRequest,
  DatasetRead,
  ExportResponse,
  FieldMappingResponse,
  ProjectRead,
  RulesApplyResponse,
  RulesPreviewResponse,
  ToolDefinitionRead,
  UploadedFileRead
} from "./types";

const defaultApiBaseUrl =
  window.location.port === "5173" ? "http://localhost:8000" : window.location.origin;

export const API_BASE_URL = (
  import.meta.env.VITE_API_BASE_URL ?? defaultApiBaseUrl
).replace(/\/$/, "");

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  const hasBody = init.body !== undefined && init.body !== null;
  const isFormData = init.body instanceof FormData;

  if (hasBody && !isFormData && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...init,
    headers
  });

  if (!response.ok) {
    let detail = `${response.status} ${response.statusText}`;
    try {
      const payload = await response.json();
      if (typeof payload.detail === "string") {
        detail = payload.detail;
      } else if (payload.detail) {
        detail = JSON.stringify(payload.detail);
      } else {
        detail = JSON.stringify(payload);
      }
    } catch {
      const text = await response.text();
      if (text) {
        detail = text;
      }
    }
    throw new Error(detail);
  }

  return response.json() as Promise<T>;
}

export const api = {
  getTools() {
    return request<ToolDefinitionRead[]>("/tools");
  },

  createInspectionSession() {
    return request<ProjectRead>("/tools/inspection-cleaner/sessions", {
      method: "POST"
    });
  },

  createProject(name: string) {
    return request<ProjectRead>("/projects", {
      method: "POST",
      body: JSON.stringify({ name })
    });
  },

  getProject(projectId: string) {
    return request<ProjectRead>(`/projects/${projectId}`);
  },

  uploadFiles(projectId: string, files: File[]) {
    const body = new FormData();
    files.forEach((file) => body.append("files", file));
    return request<UploadedFileRead[]>(`/projects/${projectId}/files`, {
      method: "POST",
      body
    });
  },

  getFieldMappingSuggestions(projectId: string) {
    return request<FieldMappingResponse>(
      `/projects/${projectId}/field-mapping/suggestions`
    );
  },

  saveFieldMapping(projectId: string, mapping: Record<string, string>) {
    return request<FieldMappingResponse>(`/projects/${projectId}/field-mapping`, {
      method: "POST",
      body: JSON.stringify({ mapping })
    });
  },

  previewRules(projectId: string, rules: CleaningRuleRequest[]) {
    return request<RulesPreviewResponse>(`/projects/${projectId}/rules/preview`, {
      method: "POST",
      body: JSON.stringify({ rules })
    });
  },

  applyRules(projectId: string, rules: CleaningRuleRequest[]) {
    return request<RulesApplyResponse>(`/projects/${projectId}/rules/apply`, {
      method: "POST",
      body: JSON.stringify({ rules })
    });
  },

  getCurrentDataset(projectId: string, limit = 100) {
    return request<DatasetRead>(
      `/projects/${projectId}/datasets/current?limit=${limit}`
    );
  },

  createExport(projectId: string) {
    return request<ExportResponse>(`/projects/${projectId}/exports`, {
      method: "POST"
    });
  }
};

export function backendFileUrl(path: string): string {
  return `${API_BASE_URL}${path.startsWith("/") ? path : `/${path}`}`;
}
