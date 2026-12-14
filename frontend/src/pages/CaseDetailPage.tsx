import { useMemo, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api } from "../api/endpoints";
import type { Case, Drawing } from "../api/types";
import { ErrorBox, StatusBadge } from "../components/common";
import { TakeoffPanel } from "../components/TakeoffPanel";
import { useAsync } from "../lib/hooks";
import { AREA_LABEL, HOUSE_LABEL, STAIR_LABEL } from "../lib/labels";
import { PdfPage } from "../pdf/PdfPage";

export function CaseDetailPage() {
  const { id = "" } = useParams();
  const c = useAsync(() => api.getCase(id), [id]);
  const [sel, setSel] = useState<{ drawing: string; page: number } | null>(null);
  const [zoom, setZoom] = useState(1.25);

  if (c.loading && !c.data) return <p className="muted pad">Đang tải hồ sơ…</p>;
  if (c.error) return <ErrorBox error={c.error} onRetry={c.reload} />;
  const cs = c.data as Case;
  const current = cs.drawings.find((d) => d.id === sel?.drawing) ?? preferred(cs.drawings);
  const page = sel && sel.drawing === current?.id ? sel.page : 1;

  return (
    <div className="stack">
      <CaseHeader cs={cs} onChanged={c.reload} />
      <div className="workspace">
        <aside className="drawings">
          <DrawingList drawings={cs.drawings} current={current?.id} page={page} onPick={(drawing, p) => setSel({ drawing, page: p })} />
        </aside>
        <main className="viewer">
          {current ? (
            <>
              <div className="toolbar row">
                <strong>{current.type_label}</strong>
                <span className="muted ellipsis" title={current.name}>{current.name}</span>
                <span className="grow" />
                <button disabled={page <= 1} onClick={() => setSel({ drawing: current.id, page: page - 1 })}>‹</button>
                <span>{page}/{current.pages.length || 1}</span>
                <button disabled={page >= current.pages.length} onClick={() => setSel({ drawing: current.id, page: page + 1 })}>›</button>
                <button onClick={() => setZoom((z) => Math.max(0.5, z - 0.25))}>−</button>
                <span>{Math.round(zoom * 100)}%</span>
                <button onClick={() => setZoom((z) => Math.min(4, z + 0.25))}>+</button>
                <a href={api.drawingFileUrl(cs.id, current.id)} target="_blank" rel="noreferrer">PDF</a>
              </div>
              <div className="canvas-scroll">
                <PdfPage url={api.drawingFileUrl(cs.id, current.id)} page={page} scale={zoom} />
              </div>
            </>
          ) : (
            <p className="muted pad">Hồ sơ không có bản vẽ PDF.</p>
          )}
        </main>
        <aside className="takeoff">
          <TakeoffPanel caseId={cs.id} onChanged={c.reload} />
        </aside>
      </div>
    </div>
  );
}

/** Mở sẵn 金物位置図 (Novopan) nếu có. */
function preferred(ds: Drawing[]): Drawing | undefined {
  return ds.find((d) => d.type === "kanamono") ?? ds[0];
}

function DrawingList({ drawings, current, page, onPick }: { drawings: Drawing[]; current?: string; page: number; onPick: (d: string, p: number) => void }) {
  return (
    <ul className="dlist">
      {drawings.map((d) => (
        <li key={d.id} className={d.id === current ? "active" : ""}>
          <button className="link" onClick={() => onPick(d.id, 1)} title={d.name}>
            <span className={`dtype t-${d.type}`}>{d.type_label}</span>
            {d.revision && <small className="muted"> {d.revision}</small>}
          </button>
          {d.id === current && d.pages.length > 1 && (
            <ol>
              {d.pages.map((p) => (
                <li key={p.page} className={p.page === page ? "active" : ""}>
                  <button className="link" onClick={() => onPick(d.id, p.page)}>
                    {p.page}. {p.title ?? "—"}{p.scale ? ` (1/${p.scale})` : ""}{!p.has_text && " · scan"}
                  </button>
                </li>
              ))}
            </ol>
          )}
        </li>
      ))}
    </ul>
  );
}

function CaseHeader({ cs, onChanged }: { cs: Case; onChanged: () => void }) {
  const nav = useNavigate();
  const [open, setOpen] = useState(true);
  const cl = cs.classification;
  const ex = cs.extracted;
  const warnings = useMemo(() => [...(cs.intake_warnings ?? []), ...(cs.warnings ?? [])], [cs]);

  async function remove() {
    if (!window.confirm(`Xoá hồ sơ «${cs.project_name}»? (chuyển vào _trash, khôi phục được)`)) return;
    await api.deleteCase(cs.id);
    nav("/");
  }

  return (
    <section className="card">
      <header className="card-head">
        <h2>
          <Link to="/" className="muted">Hồ sơ</Link> / {cs.project_name} <StatusBadge status={cs.status} />
        </h2>
        <div className="row">
          <button onClick={() => setOpen(!open)}>{open ? "Thu gọn" : "Chi tiết"}</button>
          <button onClick={() => api.reprocess(cs.id).then(onChanged)}>Phân loại lại</button>
          <button className="danger" onClick={remove}>Xoá</button>
        </div>
      </header>
      {open && (
        <div className="grid3">
          <div>
            <h4>Hồ sơ</h4>
            <dl>
              <dt>Loại nhà</dt><dd>{cl ? HOUSE_LABEL[cl.house_type] : "—"} <small className="muted">{cl?.house_type_reason}</small></dd>
              <dt>Nhận / hạn</dt><dd>{cs.received_date} → {cs.due_date ?? "—"}</dd>
              <dt>Thư mục</dt><dd><code>{cs.root}</code></dd>
              {cl?.stair_type && <><dt>Cầu thang</dt><dd>{STAIR_LABEL[cl.stair_type]}</dd></>}
              {ex.ub_floor && <><dt>UB設置階</dt><dd>{ex.ub_floor}</dd></>}
              {ex.insulation_maker && <><dt>断熱材</dt><dd>{ex.insulation_maker}</dd></>}
            </dl>
          </div>
          <div>
            <h4>Diện tích (求積図)</h4>
            <dl>
              {Object.entries(ex.areas ?? {}).map(([k, v]) => (
                <span key={k} className="contents" title={v.evidence?.text}><dt>{AREA_LABEL[k] ?? k}</dt><dd>{v.value} m²</dd></span>
              ))}
            </dl>
          </div>
          <div>
            <h4>Cần kiểm tra</h4>
            {(cl?.missing_required ?? []).map((m) => <div key={m.type} className="error">{m.message}</div>)}
            {(cl?.missing_optional ?? []).map((m) => <div key={m.type} className="warnbox">{m.message}</div>)}
            {warnings.map((w) => <div key={w} className="warnbox">{w}</div>)}
            {!warnings.length && !cl?.missing_required?.length && !cl?.missing_optional?.length && <p className="muted">Không có.</p>}
          </div>
        </div>
      )}
    </section>
  );
}
