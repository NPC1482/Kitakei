/**
 * Form nhập cho từng hạng mục bóc tách ↔ JSON `inputs` của backend (app/services/takeoff.py).
 * Hàm thuần, có test (itemForms.test.ts). Khi người 2 đổi tên khoá đầu vào thì sửa ở đây.
 */

export type FieldKind = "numbers" | "number" | "int" | "sashes" | "rooms" | "ints";

export interface FieldDef {
  name: string;          // khoá trong inputs
  label: string;
  kind: FieldKind;
  optional?: boolean;
  help?: string;
}

const CAP: FieldDef[] = [
  { name: "cap_lengths_mm", label: "Chiều dài nắp nhôm (mm)", kind: "numbers", help: "nhiều số, cách nhau bằng dấu phẩy/khoảng trắng" },
  { name: "cap_locations", label: "Số vị trí lắp nắp", kind: "int" },
];

export function fieldsFor(key: string): FieldDef[] {
  if (key.startsWith("novopan_")) {
    return [{ name: "spans_mm", label: "柱間 của từng ký hiệu △ (mm)", kind: "numbers", help: "vd: 910 910 682.5 1365 — lặp lại nếu nhiều vị trí" }];
  }
  switch (key) {
    case "mirafoam":
      return [{ name: "lengths_mm", label: "Chiều dài các cạnh (mm)", kind: "numbers", help: "để trống nếu 1階 không có UB → 0" }];
    case "underfloor":
      return [
        { name: "floor_area_m2", label: "1階床面積 (m²)", kind: "number" },
        { name: "excluded_m2", label: "Phần không thi công (m²)", kind: "numbers", optional: true, help: "玄関, SIC, UB, 車庫…" },
        { name: "outside_m2", label: "Phần ngoài nhà (m²)", kind: "numbers", optional: true, help: "ポーチ…" },
        { name: "layout_sheets", label: "Số tấm 割付 (910×910) trên 基礎伏図", kind: "number" },
      ];
    case "akw50":
      return [{ name: "ub_per_floor", label: "Số UB mỗi tầng", kind: "ints", help: "vd: 3 3 4" }];
    case "br75":
      return [
        { name: "perimeter_mm", label: "Chu vi tường ngoài 1階 (mm)", kind: "number" },
        { name: "apartments", label: "Số căn hộ (cả tòa)", kind: "int" },
        ...CAP,
      ];
    case "la":
      return [...CAP, { name: "sashes", label: "Khung cửa", kind: "sashes", help: "mỗi dòng: mã số_lượng [chinh] — vd «15013 2», «08020 1 chinh» (cửa chính)" }];
    case "plastic_posts":
      return [{ name: "rooms", label: "Phòng (rộng × sâu, mm)", kind: "rooms", help: "mỗi dòng một phòng: «1365 1592.5»" }];
    default:
      return [];
  }
}

// ---------------------------------------------------------------- chữ → giá trị

const NUM = /^-?\d+(?:\.\d+)?$/;

function numbers(text: string, integer: boolean): number[] {
  const parts = text.replace(/[,、，;]/g, " ").split(/\s+/).filter(Boolean);
  return parts.map((p) => {
    const t = p.normalize("NFKC");
    if (!NUM.test(t)) throw new Error(`«${p}» không phải số`);
    const n = Number(t);
    if (integer && !Number.isInteger(n)) throw new Error(`«${p}» phải là số nguyên`);
    return n;
  });
}

export type FormValues = Record<string, string>;

export function toInputs(key: string, values: FormValues): Record<string, unknown> {
  const out: Record<string, unknown> = {};
  for (const f of fieldsFor(key)) {
    const raw = (values[f.name] ?? "").trim();
    try {
      switch (f.kind) {
        case "numbers":
        case "ints":
          out[f.name] = numbers(raw, f.kind === "ints");
          break;
        case "number":
        case "int": {
          if (!raw) {
            if (!f.optional) out[f.name] = null;     // backend báo "Thiếu đầu vào" — để người dùng thấy rõ
            break;
          }
          const [n] = numbers(raw, f.kind === "int");
          out[f.name] = n;
          break;
        }
        case "sashes":
          out[f.name] = raw.split(/\n+/).map((l) => l.trim()).filter(Boolean).map((line) => {
            const [code, qty, flag] = line.normalize("NFKC").split(/\s+/);
            if (!code || !/^\d{5,6}$/.test(code)) throw new Error(`mã khung cửa «${code ?? ""}» phải 5–6 chữ số`);
            const q = qty ? Number(qty) : 1;
            if (!Number.isInteger(q) || q < 1) throw new Error(`số lượng «${qty}» không hợp lệ`);
            return { code, qty: q, main_entrance: /^(chinh|main|玄関)$/i.test(flag ?? "") };
          });
          break;
        case "rooms":
          out[f.name] = raw.split(/\n+/).map((l) => l.trim()).filter(Boolean).map((line) => {
            const ns = numbers(line.replace(/[x×*]/gi, " "), false);
            if (ns.length !== 2) throw new Error(`dòng «${line}» cần 2 số: rộng sâu`);
            return ns;
          });
          break;
      }
    } catch (e) {
      throw new Error(`${f.label}: ${(e as Error).message}`);
    }
  }
  return out;
}

// ---------------------------------------------------------------- giá trị → chữ (đổ ngược vào form)

export function fromInputs(key: string, inputs: Record<string, unknown> | undefined | null): FormValues {
  const v: FormValues = {};
  for (const f of fieldsFor(key)) {
    const x = inputs?.[f.name];
    if (x === undefined || x === null) {
      v[f.name] = "";
    } else if (f.kind === "sashes" && Array.isArray(x)) {
      v[f.name] = (x as { code: string; qty?: number; main_entrance?: boolean }[])
        .map((s) => `${s.code} ${s.qty ?? 1}${s.main_entrance ? " chinh" : ""}`).join("\n");
    } else if (f.kind === "rooms" && Array.isArray(x)) {
      v[f.name] = (x as number[][]).map((r) => r.join(" ")).join("\n");
    } else if (Array.isArray(x)) {
      v[f.name] = x.join(" ");
    } else {
      v[f.name] = String(x);
    }
  }
  return v;
}
