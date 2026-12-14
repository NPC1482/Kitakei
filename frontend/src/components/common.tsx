import type { ReactNode } from "react";
import { STATUS_LABEL } from "../lib/labels";

export function ErrorBox({ error, onRetry }: { error?: Error | null; onRetry?: () => void }) {
  if (!error) return null;
  return (
    <div className="error">
      {error.message}
      {onRetry && <button className="link" onClick={onRetry}>Thử lại</button>}
    </div>
  );
}

export function StatusBadge({ status }: { status: string }) {
  return <span className={`badge st-${status}`}>{STATUS_LABEL[status] ?? status}</span>;
}

export function Section({ title, actions, children }: { title: ReactNode; actions?: ReactNode; children: ReactNode }) {
  return (
    <section className="card">
      <header className="card-head">
        <h3>{title}</h3>
        <div className="row">{actions}</div>
      </header>
      {children}
    </section>
  );
}
