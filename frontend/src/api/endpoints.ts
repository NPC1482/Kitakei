// Một hàm cho mỗi endpoint backend (xem backend/README.md). Kiểu lấy từ schema.d.ts.
import { request, url } from "./client";
import type {
  Case, CaseSummary, CaseUpdate, Drawing, ExportOut, HouseType, ItemConfirmed, ItemResult, TakeoffState,
} from "./types";

const c = (id: string) => `/api/cases/${encodeURIComponent(id)}`;

export const api = {
  health: () => request<{ status: string; version: string; data_root: string }>("GET", "/health"),

  // ---------------------------------------------------------------- hồ sơ (người 1)
  listCases: (received_date?: string) => request<CaseSummary[]>("GET", "/api/cases", { query: { received_date } }),

  createCase: (file: File, f: { project_name?: string; received_date?: string; due_date?: string; house_type?: HouseType } = {}) => {
    const form = new FormData();
    form.append("file", file);
    for (const [k, v] of Object.entries(f)) if (v) form.append(k, v);
    return request<Case>("POST", "/api/cases", { form });
  },

  getCase: (id: string) => request<Case>("GET", c(id)),
  updateCase: (id: string, body: CaseUpdate) => request<Case>("PATCH", c(id), { json: body }),
  reprocess: (id: string) => request<Case>("POST", `${c(id)}/reprocess`),
  deleteCase: (id: string, hard = false) => request<{ id: string; deleted: boolean }>("DELETE", c(id), { query: { hard } }),
  listDrawings: (id: string, type?: string) => request<Drawing[]>("GET", `${c(id)}/drawings`, { query: { type } }),

  /** URL để <img> / pdf.js tải trực tiếp (không qua fetch JSON). */
  drawingFileUrl: (id: string, drawingId: string) => url(`${c(id)}/drawings/${drawingId}/file`),
  pageImageUrl: (id: string, drawingId: string, page: number, dpi?: number) =>
    url(`${c(id)}/drawings/${drawingId}/pages/${page}`, { dpi }),
  outputUrl: (id: string, relFile: string) => url(`${c(id)}/${encodeURI(relFile)}`),   // relFile = "output/xxx.xlsx"

  // ---------------------------------------------------------------- bóc tách (nối với services của người 2)
  getTakeoff: (id: string) => request<TakeoffState>("GET", `${c(id)}/takeoff`),
  createTakeoff: (id: string, body: { floors?: string[]; overwrite?: boolean; detect_novopan?: boolean } = {}) =>
    request<TakeoffState>("POST", `${c(id)}/takeoff`, { json: body }),
  setInputs: (id: string, key: string, inputs: Record<string, unknown>) =>
    request<ItemResult>("PUT", `${c(id)}/takeoff/items/${key}`, { json: inputs }),
  applyHint: (id: string, key: string) => request<ItemResult>("POST", `${c(id)}/takeoff/items/${key}/apply-hint`),
  confirm: (id: string, key: string, worker: string, zero_reason?: string) =>
    request<ItemConfirmed>("POST", `${c(id)}/takeoff/items/${key}/confirm`, { json: { worker, zero_reason } }),
  reopen: (id: string, key: string) => request<{ key: string; unconfirmed: string[] }>("POST", `${c(id)}/takeoff/items/${key}/reopen`),
  exportExcel: (id: string) => request<ExportOut>("POST", `${c(id)}/takeoff/export`),
};
