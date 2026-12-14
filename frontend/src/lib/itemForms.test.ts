import { describe, expect, it } from "vitest";
import { fieldsFor, fromInputs, toInputs } from "./itemForms";
import { parseError, url } from "../api/client";

describe("itemForms", () => {
  it("novopan: danh sách số, chấp nhận dấu phẩy và số toàn độ rộng", () => {
    expect(toInputs("novopan_1f", { spans_mm: "910, 682.5  １３６５" })).toEqual({ spans_mm: [910, 682.5, 1365] });
  });

  it("underfloor: số + danh sách + 割付", () => {
    expect(toInputs("underfloor", { floor_area_m2: "45.5", excluded_m2: "11.69 5.04", outside_m2: "", layout_sheets: "35" }))
      .toEqual({ floor_area_m2: 45.5, excluded_m2: [11.69, 5.04], outside_m2: [], layout_sheets: 35 });
  });

  it("thiếu số bắt buộc → null để backend báo 'Thiếu đầu vào'", () => {
    expect(toInputs("underfloor", { floor_area_m2: "45.5" }).layout_sheets).toBeNull();
  });

  it("la: khung cửa nhiều dòng, cửa chính", () => {
    const r = toInputs("la", { cap_lengths_mm: "8325.5 16375", cap_locations: "18", sashes: "15013 2\n08020 1 chinh\n16520" });
    expect(r.sashes).toEqual([
      { code: "15013", qty: 2, main_entrance: false },
      { code: "08020", qty: 1, main_entrance: true },
      { code: "16520", qty: 1, main_entrance: false },
    ]);
  });

  it("plastic_posts: phòng 'rộng × sâu'", () => {
    expect(toInputs("plastic_posts", { rooms: "1365 1592.5\n1365×1365" })).toEqual({ rooms: [[1365, 1592.5], [1365, 1365]] });
  });

  it("báo lỗi rõ ràng", () => {
    expect(() => toInputs("novopan_1f", { spans_mm: "910 abc" })).toThrow(/柱間.*abc/);
    expect(() => toInputs("akw50", { ub_per_floor: "3 2.5" })).toThrow(/số nguyên/);
    expect(() => toInputs("la", { cap_lengths_mm: "1", cap_locations: "1", sashes: "1501" })).toThrow(/5–6 chữ số/);
  });

  it("fromInputs ↔ toInputs khứ hồi", () => {
    const inputs = {
      cap_lengths_mm: [8325.5, 16375], cap_locations: 18,
      sashes: [{ code: "15013", qty: 2, main_entrance: false }, { code: "08020", qty: 1, main_entrance: true }],
    };
    expect(toInputs("la", fromInputs("la", inputs))).toEqual(inputs);
  });

  it("mọi hạng mục của backend đều có form", () => {
    for (const k of ["novopan_1f", "novopan_ph", "mirafoam", "underfloor", "akw50", "br75", "la", "plastic_posts"]) {
      expect(fieldsFor(k).length).toBeGreaterThan(0);
    }
  });
});

describe("api client", () => {
  it("lỗi nghiệp vụ AppError {code, detail}", () => {
    const e = parseError(409, { code: "item_blocked", detail: "Còn lỗi chặn" });
    expect([e.status, e.code, e.message]).toEqual([409, "item_blocked", "Còn lỗi chặn"]);
  });
  it("lỗi 422 của FastAPI", () => {
    const e = parseError(422, { detail: [{ loc: ["body", "worker"], msg: "Field required" }] });
    expect(e.message).toContain("worker: Field required");
  });
  it("mất kết nối", () => {
    expect(parseError(0, null).code).toBe("network");
  });
  it("query bỏ giá trị rỗng", () => {
    expect(url("/api/cases", { received_date: "", hard: false, dpi: 110 })).toBe("/api/cases?hard=false&dpi=110");
  });
});
