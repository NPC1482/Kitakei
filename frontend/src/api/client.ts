/**
 * Lớp gọi HTTP dùng chung. Mọi lỗi từ backend thành ApiError có `status`, `code`, `message` tiếng Việt:
 *  - lỗi nghiệp vụ của services (AppError):  {"code": "item_blocked", "detail": "Còn lỗi chặn: …"}
 *  - HTTPException của FastAPI:              {"detail": "Không có hồ sơ …"}
 *  - lỗi kiểm tra dữ liệu (422):             {"detail": [{"loc": [...], "msg": "..."}]}
 */
export class ApiError extends Error {
  constructor(
    public readonly status: number,
    public readonly code: string | null,
    message: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

const BASE = import.meta.env?.VITE_API_BASE ?? "";

export function parseError(status: number, body: unknown): ApiError {
  if (body && typeof body === "object") {
    const b = body as { code?: unknown; detail?: unknown };
    const code = typeof b.code === "string" ? b.code : null;
    if (typeof b.detail === "string") return new ApiError(status, code, b.detail);
    if (Array.isArray(b.detail)) {
      const msg = b.detail
        .map((d: { loc?: unknown[]; msg?: string }) => `${(d.loc ?? []).slice(1).join(".")}: ${d.msg ?? ""}`)
        .join("; ");
      return new ApiError(status, code ?? "validation", `Dữ liệu không hợp lệ — ${msg}`);
    }
  }
  if (status === 0) return new ApiError(0, "network", "Không kết nối được backend (đã chạy run_server.bat chưa?).");
  return new ApiError(status, null, `Lỗi máy chủ (HTTP ${status}).`);
}

export function url(path: string, query?: Record<string, string | number | boolean | undefined | null>): string {
  const q = new URLSearchParams();
  for (const [k, v] of Object.entries(query ?? {})) if (v !== undefined && v !== null && v !== "") q.set(k, String(v));
  const qs = q.toString();
  return `${BASE}${path}${qs ? `?${qs}` : ""}`;
}

export async function request<T>(
  method: string,
  path: string,
  opts: { query?: Parameters<typeof url>[1]; json?: unknown; form?: FormData; signal?: AbortSignal } = {},
): Promise<T> {
  const init: RequestInit = { method, signal: opts.signal, headers: {} };
  if (opts.json !== undefined) {
    init.body = JSON.stringify(opts.json);
    (init.headers as Record<string, string>)["Content-Type"] = "application/json";
  } else if (opts.form) {
    init.body = opts.form;
  }
  let res: Response;
  try {
    res = await fetch(url(path, opts.query), init);
  } catch (e) {
    if ((e as Error).name === "AbortError") throw e;
    throw parseError(0, null);
  }
  const text = await res.text();
  let body: unknown = null;
  try {
    body = text ? JSON.parse(text) : null;
  } catch {
    body = text;
  }
  if (!res.ok) throw parseError(res.status, body);
  return body as T;
}
