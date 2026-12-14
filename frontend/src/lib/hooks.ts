import { useCallback, useEffect, useRef, useState } from "react";

/** Gọi một hàm async khi deps đổi; trả về data/error/loading + reload(). */
export function useAsync<T>(fn: () => Promise<T>, deps: unknown[]) {
  const [state, setState] = useState<{ data?: T; error?: Error; loading: boolean }>({ loading: true });
  const seq = useRef(0);
  const run = useCallback(() => {
    const my = ++seq.current;
    setState((s) => ({ ...s, loading: true, error: undefined }));
    fn().then(
      (data) => my === seq.current && setState({ data, loading: false }),
      (error: Error) => my === seq.current && setState({ error, loading: false }),
    );
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);
  useEffect(run, [run]);
  return { ...state, reload: run, setData: (data: T) => setState({ data, loading: false }) };
}

/** Tên người làm, nhớ trong trình duyệt (bắt buộc khi xác nhận hạng mục). */
export function useWorker(): [string, (v: string) => void] {
  const KEY = "ukitake.worker";
  const [w, setW] = useState(() => {
    try {
      return localStorage.getItem(KEY) ?? "";
    } catch {
      return "";
    }
  });
  const set = (v: string) => {
    setW(v);
    try {
      localStorage.setItem(KEY, v);
    } catch {
      /* trình duyệt chặn lưu trữ — vẫn dùng trong phiên */
    }
  };
  return [w, set];
}
