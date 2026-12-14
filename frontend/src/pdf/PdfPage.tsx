/**
 * Hiển thị MỘT trang PDF bằng pdf.js + lớp phủ SVG để đánh dấu.
 *
 * Hai hệ toạ độ (đơn vị point, chưa xoay trang):
 *  - PDF chuẩn (pdf.js): gốc DƯỚI-trái, y hướng lên            → toView / fromView
 *  - PyMuPDF (backend: pdf_novopan, pdf_text): gốc TRÊN-trái    → mupdfToView / viewToMupdf
 * Cả hai đã tính xoay trang (/Rotate) + zoom. Ví dụ vẽ ▽ backend tìm được:
 *   const [cx, cy] = o.mupdfToView(mark.center[0], mark.center[1]);  <circle cx={cx} cy={cy} r={8} />
 */
import { useEffect, useRef, useState, type ReactNode } from "react";
import * as pdfjs from "pdfjs-dist";
import type { PDFDocumentProxy, PageViewport } from "pdfjs-dist";
import workerUrl from "pdfjs-dist/build/pdf.worker.min.mjs?url";

pdfjs.GlobalWorkerOptions.workerSrc = workerUrl;

const cache = new Map<string, Promise<PDFDocumentProxy>>();
export function loadPdf(url: string): Promise<PDFDocumentProxy> {
  let p = cache.get(url);
  if (!p) {
    p = pdfjs.getDocument({ url }).promise;
    p.catch(() => cache.delete(url));
    cache.set(url, p);
  }
  return p;
}

export interface Overlay {
  width: number;
  height: number;
  /** PDF point (chưa xoay) → pixel trên trang đang hiển thị */
  toView: (x: number, y: number) => [number, number];
  /** pixel → PDF point */
  fromView: (px: number, py: number) => [number, number];
  /** toạ độ PyMuPDF (backend) → pixel */
  mupdfToView: (x: number, y: number) => [number, number];
  /** pixel → toạ độ PyMuPDF (gửi về backend khi người dùng nhấp chuột để đo/đánh dấu) */
  viewToMupdf: (px: number, py: number) => [number, number];
  scale: number;
}

interface Props {
  url: string;
  page: number;                         // đánh số từ 1
  scale?: number;                       // 1 = 72 dpi
  overlay?: (o: Overlay) => ReactNode;  // vẽ thêm trên trang
  /** nhấp chuột trên trang → toạ độ PyMuPDF (cùng hệ với backend) */
  onClickPdf?: (x: number, y: number) => void;
  onLoaded?: (numPages: number) => void;
}

export function PdfPage({ url, page, scale = 1.5, overlay, onClickPdf, onLoaded }: Props) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const [viewport, setViewport] = useState<PageViewport | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    let task: { cancel: () => void; promise: Promise<unknown> } | null = null;
    setError(null);
    loadPdf(url)
      .then(async (doc) => {
        if (cancelled) return;
        onLoaded?.(doc.numPages);
        const p = await doc.getPage(Math.min(Math.max(page, 1), doc.numPages));
        if (cancelled) return;
        const dpr = window.devicePixelRatio || 1;
        const vp = p.getViewport({ scale });                     // đã áp dụng /Rotate của trang
        const canvas = canvasRef.current!;
        canvas.width = Math.floor(vp.width * dpr);
        canvas.height = Math.floor(vp.height * dpr);
        canvas.style.width = `${vp.width}px`;
        canvas.style.height = `${vp.height}px`;
        task = p.render({ canvas, viewport: p.getViewport({ scale: scale * dpr }) });
        await task.promise;
        if (!cancelled) setViewport(vp);
      })
      .catch((e: Error) => {
        if (!cancelled && e?.name !== "RenderingCancelledException") setError(e.message || String(e));
      });
    return () => {
      cancelled = true;
      task?.cancel();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [url, page, scale]);

  let o: Overlay | null = null;
  if (viewport) {
    const x0 = viewport.viewBox[0] ?? 0;                       // mediabox [x0, y0, x1, y1]
    const y1 = viewport.viewBox[3] ?? 0;
    const toView = (x: number, y: number) => viewport.convertToViewportPoint(x, y) as [number, number];
    const fromView = (px: number, py: number) => viewport.convertToPdfPoint(px, py) as [number, number];
    o = {
      width: viewport.width,
      height: viewport.height,
      scale,
      toView,
      fromView,
      mupdfToView: (x, y) => toView(x0 + x, y1 - y),
      viewToMupdf: (px, py) => {
        const [x, y] = fromView(px, py);
        return [x - x0, y1 - y];
      },
    };
  }

  return (
    <div className="pdf-page" style={{ width: viewport?.width, height: viewport?.height }}>
      <canvas ref={canvasRef} />
      {o && (
        <svg
          className="pdf-overlay"
          width={o.width}
          height={o.height}
          onClick={(e) => {
            if (!onClickPdf) return;
            const r = (e.currentTarget as SVGSVGElement).getBoundingClientRect();
            const [x, y] = o!.viewToMupdf(e.clientX - r.left, e.clientY - r.top);
            onClickPdf(x, y);
          }}
        >
          {overlay?.(o)}
        </svg>
      )}
      {error && <div className="error">Không mở được PDF: {error}</div>}
      {!viewport && !error && <div className="muted pad">Đang tải trang…</div>}
    </div>
  );
}
