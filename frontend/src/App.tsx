import { lazy, Suspense } from "react";
import { Link, Route, Routes } from "react-router-dom";
import { api } from "./api/endpoints";
import { useAsync } from "./lib/hooks";
import { CaseListPage } from "./pages/CaseListPage";

// Trang chi tiết kéo theo pdf.js (~400 kB) → tải khi cần.
const CaseDetailPage = lazy(() => import("./pages/CaseDetailPage").then((m) => ({ default: m.CaseDetailPage })));

export function App() {
  const health = useAsync(() => api.health(), []);
  return (
    <div className="app">
      <header className="topbar">
        <Link to="/" className="brand">Ukitake <small>KITAKEI 図面拾い出し</small></Link>
        <span className="grow" />
        {health.error ? (
          <span className="badge st-needs_check" title={health.error.message}>Backend chưa chạy</span>
        ) : health.data ? (
          <span className="muted" title={health.data.data_root}>backend {health.data.version}</span>
        ) : null}
      </header>
      <div className="content">
        <Routes>
          <Route path="/" element={<CaseListPage />} />
          <Route path="/cases/:id" element={<Suspense fallback={<p className="muted pad">Đang tải…</p>}><CaseDetailPage /></Suspense>} />
          <Route path="*" element={<p className="pad">Không có trang này. <Link to="/">Về danh sách hồ sơ</Link></p>} />
        </Routes>
      </div>
    </div>
  );
}
