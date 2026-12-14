import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api } from "../api/endpoints";
import type { HouseType } from "../api/types";
import { ErrorBox, Section, StatusBadge } from "../components/common";
import { useAsync } from "../lib/hooks";
import { HOUSE_LABEL } from "../lib/labels";

export function CaseListPage() {
  const list = useAsync(() => api.listCases(), []);
  return (
    <div className="stack">
      <UploadForm />
      <Section title="Hồ sơ" actions={<button onClick={list.reload}>Tải lại</button>}>
        <ErrorBox error={list.error} onRetry={list.reload} />
        {list.loading && !list.data && <p className="muted">Đang tải…</p>}
        {list.data && list.data.length === 0 && <p className="muted">Chưa có hồ sơ nào. Tải ZIP bản vẽ ở trên để bắt đầu.</p>}
        {list.data && list.data.length > 0 && (
          <table className="table">
            <thead>
              <tr><th>Ngày nhận</th><th>Công trình</th><th>Loại</th><th>Bản vẽ</th><th>Thiếu</th><th>Hạn</th><th>Trạng thái</th></tr>
            </thead>
            <tbody>
              {list.data.map((c) => (
                <tr key={c.id}>
                  <td>{c.received_date}</td>
                  <td><Link to={`/cases/${c.id}`}>{c.project_name}</Link></td>
                  <td>{c.house_type ? HOUSE_LABEL[c.house_type] : "—"}</td>
                  <td className="num">{c.drawing_count}</td>
                  <td className={c.missing_required ? "num warn" : "num"}>{c.missing_required || ""}</td>
                  <td>{c.due_date ?? ""}</td>
                  <td><StatusBadge status={c.status} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Section>
    </div>
  );
}

function UploadForm() {
  const nav = useNavigate();
  const [file, setFile] = useState<File | null>(null);
  const [name, setName] = useState("");
  const [due, setDue] = useState("");
  const [house, setHouse] = useState<"" | HouseType>("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<Error | null>(null);

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!file) return;
    setBusy(true);
    setError(null);
    try {
      const c = await api.createCase(file, { project_name: name || undefined, due_date: due || undefined, house_type: house || undefined });
      nav(`/cases/${c.id}`);
    } catch (err) {
      setError(err as Error);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Section title="Nhận hồ sơ mới">
      <form className="grid-form" onSubmit={submit}>
        <label>File ZIP / PDF bản vẽ
          <input type="file" accept=".zip,.pdf" onChange={(e) => setFile(e.target.files?.[0] ?? null)} required />
        </label>
        <label>Tên công trình (theo email — để trống: tự đọc)
          <input value={name} onChange={(e) => setName(e.target.value)} placeholder="GraceKIS-Kさいたま市浦和区領家22-1" />
        </label>
        <label>Hạn gửi kết quả
          <input type="date" value={due} onChange={(e) => setDue(e.target.value)} />
        </label>
        <label>Loại nhà
          <select value={house} onChange={(e) => setHouse(e.target.value as "" | HouseType)}>
            <option value="">Tự nhận theo 「アパート」</option>
            <option value="kodate">{HOUSE_LABEL.kodate}</option>
            <option value="apartment">{HOUSE_LABEL.apartment}</option>
          </select>
        </label>
        <div className="row">
          <button className="primary" disabled={!file || busy}>{busy ? "Đang giải nén và đọc bản vẽ…" : "Tạo hồ sơ"}</button>
        </div>
      </form>
      <ErrorBox error={error} />
    </Section>
  );
}
