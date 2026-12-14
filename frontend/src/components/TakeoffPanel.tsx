/**
 * Bảng bóc tách của một hồ sơ: gợi ý → nhập → tính (core) → xác nhận → xuất Excel.
 * Quy tắc chặn nằm ở backend (services/takeoff của người 2); ở đây chỉ hiển thị lỗi trả về.
 */
import { useEffect, useState } from "react";
import { api } from "../api/endpoints";
import type { Hint, ItemStateOut, TakeoffState } from "../api/types";
import { fieldsFor, fromInputs, toInputs, type FormValues } from "../lib/itemForms";
import { useAsync, useWorker } from "../lib/hooks";
import { HOUSE_LABEL, itemLabel, STAIR_LABEL, unitOf } from "../lib/labels";
import { ErrorBox } from "./common";

export function TakeoffPanel({ caseId, onChanged }: { caseId: string; onChanged?: () => void }) {
  const st = useAsync(() => api.getTakeoff(caseId), [caseId]);
  const [worker, setWorker] = useWorker();
  const [error, setError] = useState<Error | null>(null);
  const [busy, setBusy] = useState(false);
  const [floors, setFloors] = useState<string[]>([]);   // để trống = tự đọc từ 金物位置図

  async function act(fn: () => Promise<unknown>) {
    setBusy(true);
    setError(null);
    try {
      await fn();
      st.reload();
      onChanged?.();
    } catch (e) {
      setError(e as Error);
    } finally {
      setBusy(false);
    }
  }

  if (st.loading && !st.data) return <p className="muted pad">Đang tải bóc tách…</p>;
  if (st.error) return <ErrorBox error={st.error} onRetry={st.reload} />;
  const t = st.data as TakeoffState;

  if (!t.exists) {
    return (
      <div className="pad stack">
        <p>Hồ sơ chưa có bóc tách. Hệ thống sẽ lấy loại nhà + các tầng từ 金物位置図 và tạo gợi ý đầu vào.</p>
        <div className="row wrap">
          <span>Tầng của nhà:</span>
          {["1f", "2f", "3f"].map((f) => (
            <label key={f} className="row">
              <input type="checkbox" checked={floors.includes(f)}
                onChange={(e) => setFloors(e.target.checked ? [...floors, f].sort() : floors.filter((x) => x !== f))} />
              {f.toUpperCase()}
            </label>
          ))}
          <span className="muted">(không tick = tự đọc; nếu báo lỗi “Không xác định được các tầng” thì tick tầng rồi bấm lại)</span>
        </div>
        <button className="primary" disabled={busy}
          onClick={() => act(() => api.createTakeoff(caseId, floors.length ? { floors } : {}))}>
          {busy ? "Đang đọc 金物位置図…" : "Tạo bóc tách"}
        </button>
        <ErrorBox error={error} />
      </div>
    );
  }

  const hints = (t.hints ?? {}) as Record<string, Hint & Record<string, unknown>>;
  const done = t.required.length - t.unconfirmed.length;

  return (
    <div className="stack pad">
      <div className="row wrap">
        <strong>{HOUSE_LABEL[t.building ?? ""] ?? t.building}</strong>
        <span className="muted">tầng {t.floors.join(", ")}</span>
        <span className="badge">{done}/{t.required.length} đã xác nhận</span>
      </div>
      <label className="row">Người làm
        <input value={worker} onChange={(e) => setWorker(e.target.value)} placeholder="Tên (bắt buộc khi xác nhận)" />
      </label>

      {typeof hints._novopan_warning === "string" && <div className="warnbox">{hints._novopan_warning as string}</div>}
      {typeof hints.stair_type === "string" && <div className="note">Loại thang: {STAIR_LABEL[hints.stair_type as string]}</div>}
      {hints.la_sashes && <div className="note">Mã khung cửa đọc được: {(hints.la_sashes.sashes as { code: string; qty: number }[] | undefined)?.map((s) => `${s.code}×${s.qty}`).join(", ")} — {hints.la_sashes.note}</div>}

      <ErrorBox error={error} />

      {t.required.map((key) => (
        <ItemCard
          key={key}
          itemKey={key}
          state={t.items[key]}
          hint={hints[key]}
          busy={busy}
          onCalc={(inputs) => act(() => api.setInputs(caseId, key, inputs))}
          onHint={() => act(() => api.applyHint(caseId, key))}
          onConfirm={(zero) => act(() => api.confirm(caseId, key, worker, zero))}
          onReopen={() => act(() => api.reopen(caseId, key))}
          onFormError={setError}
        />
      ))}

      <div className="row">
        <button className="primary" disabled={busy || t.unconfirmed.length > 0} onClick={() => act(() => api.exportExcel(caseId))}
          title={t.unconfirmed.length ? `Chưa xác nhận: ${t.unconfirmed.map(itemLabel).join(", ")}` : ""}>
          Xuất Excel
        </button>
        {t.export && <a href={api.outputUrl(caseId, t.export.file)}>Tải {t.export.file.split("/").pop()}</a>}
      </div>
    </div>
  );
}

interface CardProps {
  itemKey: string;
  state?: ItemStateOut;
  hint?: Hint;
  busy: boolean;
  onCalc: (inputs: Record<string, unknown>) => void;
  onHint: () => void;
  onConfirm: (zeroReason?: string) => void;
  onReopen: () => void;
  onFormError: (e: Error) => void;
}

function ItemCard({ itemKey, state, hint, busy, onCalc, onHint, onConfirm, onReopen, onFormError }: CardProps) {
  const [values, setValues] = useState<FormValues>(() => fromInputs(itemKey, state?.inputs));
  const [zero, setZero] = useState(hint?.zero_reason ?? state?.zero_reason ?? "");
  useEffect(() => setValues(fromInputs(itemKey, state?.inputs)), [itemKey, state?.inputs]);

  const r = state?.result;
  const confirmed = !!state?.confirmed;
  const ready = r && r.value !== null && r.value !== undefined && !(r.issues ?? []).length;

  return (
    <div className={`item ${confirmed ? "confirmed" : ""}`}>
      <div className="item-head">
        <strong>{itemLabel(itemKey)}</strong>
        <span className="value">{r?.value ?? "—"} <small>{unitOf(itemKey)}</small></span>
      </div>
      {r?.formula && <pre className="formula">{r.formula}</pre>}
      {(r?.warnings ?? []).map((w) => <div key={w} className="warnbox">{w}</div>)}
      {(r?.issues ?? []).map((w) => <div key={w} className="error">{w}</div>)}

      {confirmed ? (
        <div className="row wrap">
          <span className="ok">✓ {state?.confirmed_by} · {state?.confirmed_at?.slice(0, 16).replace("T", " ")}</span>
          {state?.zero_reason && <span className="muted">lý do 0: {state.zero_reason}</span>}
          <button disabled={busy} onClick={onReopen}>Mở lại</button>
        </div>
      ) : (
        <>
          {hint?.note && (
            <div className="note">
              Gợi ý: {hint.note} {hint.inputs && <button className="link" disabled={busy} onClick={onHint}>Dùng gợi ý</button>}
            </div>
          )}
          <form
            className="stack"
            onSubmit={(e) => {
              e.preventDefault();
              try {
                onCalc(toInputs(itemKey, values));
              } catch (err) {
                onFormError(err as Error);
              }
            }}
          >
            {fieldsFor(itemKey).map((f) => (
              <label key={f.name}>{f.label}{f.help && <small className="muted"> — {f.help}</small>}
                {f.kind === "sashes" || f.kind === "rooms" ? (
                  <textarea rows={3} value={values[f.name] ?? ""} onChange={(e) => setValues({ ...values, [f.name]: e.target.value })} />
                ) : (
                  <input value={values[f.name] ?? ""} onChange={(e) => setValues({ ...values, [f.name]: e.target.value })} />
                )}
              </label>
            ))}
            <div className="row wrap">
              <button disabled={busy}>Tính</button>
              {ready && r?.value === 0 && (
                <input className="grow" value={zero} onChange={(e) => setZero(e.target.value)} placeholder="Lý do = 0 (vd 1階にUBなし)" />
              )}
              <button className="primary" type="button" disabled={busy || !ready} onClick={() => onConfirm(zero || undefined)}>
                Xác nhận
              </button>
            </div>
          </form>
        </>
      )}
    </div>
  );
}
