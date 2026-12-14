// Nhãn hiển thị (Nhật + Việt) cho mã trong API.

export const ITEM_LABEL: Record<string, string> = {
  novopan_1f: "ノボパン（1階）", novopan_2f: "ノボパン（2階）", novopan_3f: "ノボパン（3階）", novopan_ph: "ノボパン（PH階）",
  mirafoam: "ミラフォーム", underfloor: "床下断熱材",
  akw50: "AKW-50（片面防水テープ）", br75: "BR-75（両面防水気密テープ）", la: "水切りシート LA", plastic_posts: "プラ束",
};

export const ITEM_UNIT: Record<string, string> = {
  mirafoam: "枚", underfloor: "梱", akw50: "本", br75: "本", la: "本", plastic_posts: "個",
};
export const unitOf = (key: string) => (key.startsWith("novopan_") ? "枚" : ITEM_UNIT[key] ?? "");
export const itemLabel = (key: string) => ITEM_LABEL[key] ?? key;

export const STATUS_LABEL: Record<string, string> = {
  received: "Đã nhận", classified: "Đã phân loại", needs_check: "Cần kiểm tra",
  calculated: "Đã tính", delivered: "Đã gửi",
};

export const HOUSE_LABEL: Record<string, string> = {
  kodate: "Nhà riêng 戸建て", apartment: "Căn hộ アパート", house: "Nhà riêng 戸建て",
};

export const STAIR_LABEL: Record<string, string> = { wood: "Thang gỗ 木階段", steel: "Thang thép 鉄骨階段", unknown: "Chưa rõ" };

export const AREA_LABEL: Record<string, string> = {
  floor_1: "1階床面積", floor_2: "2階床面積", floor_3: "3階床面積", garage: "車庫", building_area: "建築面積",
  total_floor_area: "延べ床面積", site_area: "敷地面積", residential_area: "住宅床面積",
  residential_1f: "1階 住宅部分", interior_1f: "1階 室内部分",
};
