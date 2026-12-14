// Tên gọn cho các kiểu sinh từ OpenAPI (src/api/schema.d.ts — KHÔNG sửa tay, chạy `npm run gen:api`).
import type { components } from "./schema";

type S = components["schemas"];

export type Case = S["Case"];
export type CaseSummary = S["CaseSummary"];
export type CaseUpdate = S["CaseUpdate"];
export type Drawing = S["Drawing"];
export type PageInfo = S["PageInfo"];
export type Classification = S["Classification"];
export type Extracted = S["Extracted"];
export type MissingDrawing = S["MissingDrawing"];
export type HouseType = S["HouseType"];
export type StairType = S["StairType"];
export type CaseStatus = S["CaseStatus"];

export type TakeoffState = S["TakeoffState"];
export type ItemStateOut = S["ItemStateOut"];
export type CalcOut = S["CalcOut"];
export type ItemResult = S["ItemResult"];
export type ItemConfirmed = S["ItemConfirmed"];
export type ExportOut = S["ExportOut"];

/** Gợi ý đầu vào trong TakeoffState.hints (backend để dict tự do). */
export interface Hint {
  inputs?: Record<string, unknown>;
  note?: string;
  zero_reason?: string;
}
