"""Bộ chấm điều kiện chi trả BHYT theo ca (hàm thuần, không I/O, không LLM, không đồng hồ)."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from app.bhyt.duong_dung import nhom_duong_dung
from app.bhyt.models import (
    MAX_BANG_CHUNG_MOI_LA,
    MAX_CHUOI_KET_QUA_BHYT,
    MAX_CON_MOI_NUT,
    MAX_DONG_CA_BHYT,
    MAX_DONG_UNG_VIEN,
    MAX_LUU_Y_DONG,
    MIEN_TRU_BHYT_CA,
    BangChungBHYT,
    CoSoBHYT,
    CoSoTomTat,
    DongDanhMuc,
    KetLuanBHYT,
    KetQuaBHYTCa,
    KetQuaDongBHYT,
    NhomDongBHYT,
    NhomDuongDungBHYT,
    NoiDungNhanhBHYT,
    NutKetQua,
    TenGoiKhacBHYT,
    TieuChi,
    TieuChiTomTat,
    TraCuuBHYT,
    TrangThaiNutBHYT,
)
from app.bhyt.store import BhytStore, HoatChatKhongTonTaiError
from app.calc.renal import cockcroft_gault
from app.calc.units import (
    albumin_to_g_dl,
    bilirubin_to_mg_dl,
    calcium_mg_dl_to_mmol_l,
    calcium_to_mg_dl,
    creatinine_to_mg_dl,
)
from app.db.timezone import VN_TZ
from app.domain.models import CaBenh, ChiTietYLenh, HoatChat, KetQuaXetNghiem, SinhHieu, Thuoc
from app.kb.names import normalize_key
from app.kb.resolver.resolver import KetQuaPhanGiai

_LUU_Y_CHI_DINH = "Chỉ định cần phù hợp tờ HDSD hoặc hướng dẫn chẩn đoán và điều trị của Bộ Y tế."
_LUU_Y_THIEU_HOI_CHAN = (
    "Thuốc có dấu (*) cần hội chẩn trước khi sử dụng (trừ cấp cứu); "
    "cây điều kiện chưa có tiêu chí hội chẩn."
)
_TOM_TAT_KHONG_PHAI_THUOC = "Không phải thuốc (sản phẩm ngoài phạm vi danh mục thuốc BHYT)."
_NHAN_KET_LUAN: dict[KetLuanBHYT, str] = {
    "dat": "Đủ điều kiện ghi trong danh mục",
    "can_xem": "Có trong danh mục nhưng chưa đạt điều kiện",
    "khong_du_du_lieu": "Chưa đủ bằng chứng",
    "ngoai_danh_muc": "Không thuộc danh mục BHYT",
    "khong_ap_dung": "Không áp dụng",
}
_OP_SYMBOL: dict[str, str] = {
    "<": "<",
    "<=": "≤",
    ">": ">",
    ">=": "≥",
}
_TEN_NHOM_DUONG_DUNG: dict[NhomDuongDungBHYT, str] = {
    "uong": "uống",
    "tiem": "tiêm",
    "dung_ngoai": "dùng ngoài",
    "dat": "đặt",
    "ho_hap": "hô hấp",
    "nho_mat_tai_mui": "nhỏ mắt/tai/mũi",
    "khac": "khác",
}
_MAX_DUONG_DUNG_TOM_TAT = 5
_CREATININ_UMOL_PER_MG_DL = 88.4
_BILIRUBIN_UMOL_PER_MG_DL = 17.1
_ALBUMIN_G_L_PER_G_DL = 10.0


@dataclass(frozen=True)
class _EvalNode:
    """Kết quả chấm nội bộ một nút cây kèm trạng thái khi bỏ ràng buộc nơi dùng."""

    node: NutKetQua
    status_without_noi_dung: TrangThaiNutBHYT
    luu_y: tuple[str, ...]


def _clip(text: str, limit: int = MAX_CHUOI_KET_QUA_BHYT) -> str:
    if len(text) <= limit:
        return text
    return text[: limit - 1] + "…"


def _fmt_num(value: float) -> str:
    """Định dạng số thập phân kiểu Việt (dấu phẩy) ở lớp hiển thị."""
    formatted = f"{value:.2f}".rstrip("0").rstrip(".")
    return formatted.replace(".", ",")


def _fmt_dt(dt: datetime) -> str:
    """Định dạng thời điểm theo giờ Việt Nam DD/MM HH:MM."""
    return dt.astimezone(VN_TZ).strftime("%d/%m %H:%M")


def _norm_unit(unit: str | None) -> str:
    if not unit:
        return ""
    text = unit.strip().replace("Đ", "d").replace("đ", "d").replace("µ", "u").replace("μ", "u")
    decomposed = unicodedata.normalize("NFD", text)
    stripped = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    return re.sub(r"\s+", "", stripped.lower())


def _norm_icd(code: str) -> str:
    return code.strip().replace(".", "").upper()


def _is_number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _compare(actual: float, op: str, threshold: float) -> bool:
    if op == "<":
        return actual < threshold
    if op == "<=":
        return actual <= threshold
    if op == ">":
        return actual > threshold
    if op == ">=":
        return actual >= threshold
    raise ValueError(f"Toán tử không hợp lệ: {op}")


def _threshold_status_text(passed: bool, thresh_desc: str) -> str:
    if passed:
        return f"đạt ngưỡng {thresh_desc}"
    return f"chưa đạt: cần {thresh_desc}"


def _combine_unknown(states: Sequence[TrangThaiNutBHYT]) -> TrangThaiNutBHYT:
    """Khi phép gộp ra chưa rõ: ưu tiên khong_du_du_lieu nếu có con khong_du_du_lieu."""
    if "khong_du_du_lieu" in states:
        return "khong_du_du_lieu"
    return "can_duoc_si_xem"


def _combine_tat_ca(states: Sequence[TrangThaiNutBHYT]) -> TrangThaiNutBHYT:
    if any(state == "khong_dat" for state in states):
        return "khong_dat"
    if all(state == "dat" for state in states):
        return "dat"
    return _combine_unknown(states)


def _combine_mot_trong(states: Sequence[TrangThaiNutBHYT]) -> TrangThaiNutBHYT:
    if any(state == "dat" for state in states):
        return "dat"
    if states and all(state == "khong_dat" for state in states):
        return "khong_dat"
    return _combine_unknown(states)


def _combine_mien_khi(x_state: TrangThaiNutBHYT, y_state: TrangThaiNutBHYT) -> TrangThaiNutBHYT:
    if x_state == "dat":
        return "dat"
    if x_state == "khong_dat":
        return y_state
    if y_state == "dat":
        return "dat"
    return _combine_unknown((x_state, y_state))


def _facility_matches_scope(co_so: CoSoBHYT, scope: Mapping[str, Any]) -> bool:
    ranks = scope.get("hang") or []
    types = scope.get("loai_benh_vien") or []
    return (co_so.ma_hang_danh_muc in ranks) or (co_so.loai_benh_vien in types)


def _dedup_strings(items: Sequence[str], limit: int = MAX_LUU_Y_DONG) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for item in items:
        clipped = _clip(item.strip())
        if clipped and clipped not in seen:
            seen.add(clipped)
            result.append(clipped)
            if len(result) >= limit:
                break
    return result


def _dedup_ints(items: Sequence[int]) -> list[int]:
    return list(dict.fromkeys(items))


def _display_line_name(line: ChiTietYLenh, drugs_by_id: Mapping[str, Thuoc]) -> str:
    if line.thuoc_id and line.thuoc_id in drugs_by_id:
        drug = drugs_by_id[line.thuoc_id]
        name = drug.ten_thuoc.strip()
        if drug.ham_luong and drug.ham_luong.strip():
            strength = drug.ham_luong.strip()
            if strength.lower() not in name.lower():
                name = f"{name} {strength}"
        return _clip(name)
    if line.ten_tu_do and line.ten_tu_do.strip():
        return _clip(line.ten_tu_do.strip())
    return _clip(line.chi_tiet_y_lenh_id)


def _line_raw_route(
    line: ChiTietYLenh,
    drugs_by_id: Mapping[str, Thuoc],
) -> str | None:
    raw = line.duong_dung
    if (raw is None or not raw.strip()) and line.thuoc_id and line.thuoc_id in drugs_by_id:
        raw = drugs_by_id[line.thuoc_id].duong_dung
    return raw


def _row_matches_ingredients(row: DongDanhMuc, target_ids: set[str]) -> bool:
    if row.thanh_phan:
        row_ids = {tp.hoat_chat_id for tp in row.thanh_phan}
        if row.dang_thay_the and not row.la_phoi_hop:
            return len(target_ids) == 1 and target_ids.issubset(row_ids)
        if row.thanh_phan_thieu:
            return False
        return row_ids == target_ids
    return row.khop_theo_ten and not row.la_phoi_hop and len(target_ids) == 1


def _find_matching_rows(
    tra_cuu: Callable[[str], TraCuuBHYT],
    hoat_chat_ids: Sequence[str],
    route_group: NhomDuongDungBHYT | None,
) -> tuple[list[DongDanhMuc], list[DongDanhMuc]]:
    target_set = set(hoat_chat_ids)
    pooled: dict[str, DongDanhMuc] = {}
    for hid in hoat_chat_ids:
        try:
            lookup_res = tra_cuu(hid)
        except HoatChatKhongTonTaiError:
            continue
        for row in (*lookup_res.don_chat, *lookup_res.phoi_hop):
            pooled.setdefault(row.dong_id, row)

    ingredient_matched = [
        row for row in pooled.values() if _row_matches_ingredients(row, target_set)
    ]
    ingredient_matched.sort(key=lambda r: (r.phu_luc, r.stt, r.thu_tu_dong, r.dong_id))
    if route_group is not None:
        matched = [
            row
            for row in ingredient_matched
            if not row.nhom_duong_dung or route_group in row.nhom_duong_dung
        ]
    else:
        matched = list(ingredient_matched)
    return matched, ingredient_matched


def _dedup_route_labels(
    rows: Sequence[DongDanhMuc],
    limit: int = _MAX_DUONG_DUNG_TOM_TAT,
) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for item in rows:
        raw_text = item.duong_dung_van_ban.strip()
        if raw_text:
            labels = [raw_text]
        else:
            labels = [_TEN_NHOM_DUONG_DUNG[grp] for grp in item.nhom_duong_dung]
        for label in labels:
            cleaned = _clip(label.strip())
            key = cleaned.casefold()
            if cleaned and key not in seen:
                seen.add(key)
                result.append(cleaned)
                if len(result) >= limit:
                    return result
    return result


def _is_registered_override(
    co_so: CoSoBHYT,
    hoat_chat_ids: Sequence[str],
    route_group: NhomDuongDungBHYT | None,
    row: DongDanhMuc,
) -> bool:
    if not co_so.thuoc_vuot_hang_da_dang_ky:
        return False
    id_set = set(hoat_chat_ids)
    for item in co_so.thuoc_vuot_hang_da_dang_ky:
        if item.hoat_chat_id not in id_set:
            continue
        if route_group is not None:
            if item.nhom_duong_dung == route_group:
                return True
        elif item.nhom_duong_dung in row.nhom_duong_dung:
            return True
    return False


def _row_has_unapproved(row: DongDanhMuc) -> bool:
    if row.trang_thai == "cho_duoc_si_duyet":
        return True
    return any(tc.trang_thai == "cho_duoc_si_duyet" for tc in row.tieu_chi)


def _pick_lab_in_window(
    labs: Sequence[KetQuaXetNghiem],
    ma_xet_nghiem: str,
    t0: datetime,
    window_days: float,
    after_hours: float,
    *,
    require_numeric: bool,
) -> KetQuaXetNghiem | None:
    target_key = normalize_key(ma_xet_nghiem)
    start_dt = t0 - timedelta(days=window_days)
    end_dt = t0 + timedelta(hours=after_hours)
    candidates: list[KetQuaXetNghiem] = []
    for lab in labs:
        if normalize_key(lab.ma_xet_nghiem) != target_key:
            continue
        if require_numeric and lab.gia_tri_so is None:
            continue
        if not require_numeric and (lab.gia_tri_text is None or not lab.gia_tri_text.strip()):
            continue
        if start_dt <= lab.thoi_diem_ket_qua <= end_dt:
            candidates.append(lab)
    if not candidates:
        return None
    candidates.sort(
        key=lambda item: (
            0 if item.thoi_diem_ket_qua <= t0 else 1,
            abs((t0 - item.thoi_diem_ket_qua).total_seconds()),
            item.xet_nghiem_id,
        )
    )
    return candidates[0]


def _pick_latest_vital(
    vitals: Sequence[SinhHieu],
    loai: str,
    t0: datetime,
) -> SinhHieu | None:
    candidates = [item for item in vitals if item.loai == loai]
    if not candidates:
        return None
    candidates.sort(
        key=lambda item: (
            0 if item.thoi_diem_do <= t0 else 1,
            abs((t0 - item.thoi_diem_do).total_seconds()),
            item.sinh_hieu_id,
        )
    )
    return candidates[0]


def _convert_lab_value(
    ma_xn: str,
    value: float,
    src_unit: str | None,
    dst_unit: str | None,
) -> float | None:
    dst = _norm_unit(dst_unit)
    if not dst:
        return float(value)
    src = _norm_unit(src_unit)
    if not src:
        return None
    if src == dst:
        return float(value)
    if {src, dst} in (
        {"ml/min", "ml/phut"},
        {"ml/min/1.73m2", "ml/phut/1.73m2"},
    ):
        return float(value)
    if src == "g/l" and dst == "g/dl":
        return albumin_to_g_dl(value, src_unit or "g/L")
    if src == "g/dl" and dst == "g/l":
        return float(value) * _ALBUMIN_G_L_PER_G_DL
    norm_code = normalize_key(ma_xn)
    if norm_code == "creatinin":
        if src == "umol/l" and dst == "mg/dl":
            return creatinine_to_mg_dl(value, src_unit or "umol/L")
        if src == "mg/dl" and dst == "umol/l":
            return float(value) * _CREATININ_UMOL_PER_MG_DL
    if norm_code.startswith("bilirubin"):
        if src == "umol/l" and dst == "mg/dl":
            return bilirubin_to_mg_dl(value, src_unit or "umol/L")
        if src == "mg/dl" and dst == "umol/l":
            return float(value) * _BILIRUBIN_UMOL_PER_MG_DL
    if norm_code in {"calci", "canxi", "calcium"}:
        if src == "mmol/l" and dst == "mg/dl":
            return calcium_to_mg_dl(value, src_unit or "mmol/L")
        if src == "mg/dl" and dst == "mmol/l":
            return calcium_mg_dl_to_mmol_l(value)
    return None


def _make_tc_summary(tc: TieuChi) -> TieuChiTomTat:
    return TieuChiTomTat(
        tieu_chi_id=tc.tieu_chi_id,
        loai=tc.loai,
        mo_ta=_clip(tc.mo_ta),
        doan_nguyen_van=_clip(tc.doan_nguyen_van),
        trang_thai_duyet=tc.trang_thai,
    )


def _eval_chan_doan(ca: CaBenh, tc: TieuChi) -> tuple[TrangThaiNutBHYT, str, list[BangChungBHYT]]:
    raw_prefixes = tc.tham_so.get("icd_tien_to")
    if not isinstance(raw_prefixes, list):
        return (
            "can_duoc_si_xem",
            _clip(f"{tc.mo_ta}: chưa có mã ICD-10 để kiểm tự động, cần dược sĩ xem."),
            [],
        )
    clean_prefixes = [
        item.strip() for item in raw_prefixes if isinstance(item, str) and item.strip()
    ]
    if not clean_prefixes:
        return (
            "can_duoc_si_xem",
            _clip(f"{tc.mo_ta}: chưa có mã ICD-10 để kiểm tự động, cần dược sĩ xem."),
            [],
        )
    norm_prefixes = [_norm_icd(item) for item in clean_prefixes]

    evidence: list[BangChungBHYT] = []
    matched_codes: list[str] = []
    for cd in ca.chan_doan:
        if not cd.ma_icd10:
            continue
        norm_code = _norm_icd(cd.ma_icd10)
        if any(norm_code.startswith(pref) for pref in norm_prefixes):
            matched_codes.append(cd.ma_icd10)
            if len(evidence) < MAX_BANG_CHUNG_MOI_LA:
                kind_label = "chẩn đoán chính" if cd.loai == "chinh" else "chẩn đoán kèm"
                evidence.append(
                    BangChungBHYT(
                        loai="chan_doan",
                        ban_ghi_id=cd.chan_doan_id,
                        mo_ta=_clip(f"ICD-10 {cd.ma_icd10} ({kind_label})"),
                        sau_khi_dung=False,
                    )
                )
    if matched_codes:
        codes_text = ", ".join(dict.fromkeys(matched_codes))
        return ("dat", _clip(f"Có mã ICD-10 {codes_text} khớp {tc.mo_ta}."), evidence)
    pref_text = ", ".join(clean_prefixes[:5])
    return (
        "can_duoc_si_xem",
        _clip(f"Chưa thấy mã ICD-10 ({pref_text}) trong hồ sơ; cần dược sĩ đối chiếu."),
        [],
    )


def _eval_crcl_threshold(
    ca: CaBenh,
    *,
    op: str,
    threshold: float,
    dst_unit: str | None,
    window_days: float,
    t0: datetime,
    co_so: CoSoBHYT,
) -> tuple[TrangThaiNutBHYT, str, list[BangChungBHYT]]:
    norm_dst = _norm_unit(dst_unit)
    if norm_dst and norm_dst not in {"ml/min", "ml/phut"}:
        return (
            "khong_du_du_lieu",
            _clip(f"Đơn vị ngưỡng CrCl không hỗ trợ ({dst_unit})."),
            [],
        )
    tuoi = ca.nguoi_benh.tuoi
    gioi_tinh = ca.nguoi_benh.gioi_tinh
    weight_vital = _pick_latest_vital(ca.sinh_hieu, "can_nang", t0)
    creat_lab = _pick_lab_in_window(
        ca.xet_nghiem,
        "creatinin",
        t0,
        window_days,
        co_so.xet_nghiem_sau_khi_dung_gio,
        require_numeric=True,
    )
    missing: list[str] = []
    if tuoi is None or tuoi <= 0:
        missing.append("tuổi")
    if gioi_tinh not in ("nam", "nu"):
        missing.append("giới tính")
    if weight_vital is None:
        missing.append("cân nặng")
    if creat_lab is None or creat_lab.gia_tri_so is None or not creat_lab.don_vi:
        missing.append("creatinin trong cửa sổ")
    if missing:
        return (
            "khong_du_du_lieu",
            _clip(f"Thiếu dữ liệu tính CrCl ({', '.join(missing)})."),
            [],
        )

    assert tuoi is not None
    assert gioi_tinh in ("nam", "nu")
    assert weight_vital is not None
    assert creat_lab is not None
    assert creat_lab.gia_tri_so is not None
    assert creat_lab.don_vi is not None

    try:
        calc = cockcroft_gault(
            tuoi=float(tuoi),
            gioi_tinh=gioi_tinh,
            can_nang_kg=weight_vital.gia_tri,
            creatinin=creat_lab.gia_tri_so,
            creatinin_don_vi=creat_lab.don_vi,
        )
    except ValueError:
        return (
            "khong_du_du_lieu",
            _clip("Không tính được CrCl do dữ liệu đầu vào hoặc đơn vị creatinin ngoài phạm vi."),
            [],
        )
    if calc.ket_qua is None:
        return ("khong_du_du_lieu", _clip("Thiếu dữ liệu tính CrCl."), [])

    crcl_val = calc.ket_qua
    passed = _compare(crcl_val, op, threshold)
    after_dose = creat_lab.thoi_diem_ket_qua > t0
    dt_str = _fmt_dt(creat_lab.thoi_diem_ket_qua)
    unit_disp = dst_unit or "mL/phút"
    op_sym = _OP_SYMBOL[op]
    evidence = [
        BangChungBHYT(
            loai="xet_nghiem",
            ban_ghi_id=creat_lab.xet_nghiem_id,
            mo_ta=_clip(
                f"CrCl {_fmt_num(crcl_val)} {unit_disp} "
                f"(creatinin {_fmt_num(creat_lab.gia_tri_so)} {creat_lab.don_vi}, {dt_str})"
            ),
            sau_khi_dung=after_dose,
        ),
        BangChungBHYT(
            loai="sinh_hieu",
            ban_ghi_id=weight_vital.sinh_hieu_id,
            mo_ta=_clip(
                f"Cân nặng {_fmt_num(weight_vital.gia_tri)} {weight_vital.don_vi}, "
                f"{_fmt_dt(weight_vital.thoi_diem_do)}"
            ),
            sau_khi_dung=weight_vital.thoi_diem_do > t0,
        ),
    ]
    thresh_desc = f"{op_sym} {_fmt_num(threshold)} {unit_disp}".strip()
    explanation = (
        f"CrCl {_fmt_num(crcl_val)} {unit_disp} lúc {dt_str} "
        f"({_threshold_status_text(passed, thresh_desc)})"
    )
    return ("dat" if passed else "khong_dat", _clip(explanation), evidence)


def _eval_xet_nghiem_nguong(
    ca: CaBenh,
    tc: TieuChi,
    *,
    t0: datetime,
    co_so: CoSoBHYT,
) -> tuple[TrangThaiNutBHYT, str, list[BangChungBHYT]]:
    ma_xn = tc.tham_so.get("ma_xet_nghiem")
    op = tc.tham_so.get("toan_tu")
    raw_val = tc.tham_so.get("gia_tri")
    if (
        not isinstance(ma_xn, str)
        or not ma_xn.strip()
        or not isinstance(op, str)
        or op not in _OP_SYMBOL
        or not _is_number(raw_val)
    ):
        return (
            "can_duoc_si_xem",
            _clip(f"{tc.mo_ta}: thiếu tham số ngưỡng xét nghiệm, cần dược sĩ xem."),
            [],
        )

    raw_window = tc.tham_so.get("cua_so_ngay")
    window_days = (
        float(raw_window)
        if _is_number(raw_window) and float(raw_window) > 0
        else float(co_so.cua_so_xet_nghiem_ngay_mac_dinh)
    )
    raw_unit = tc.tham_so.get("don_vi")
    dst_unit = raw_unit.strip() if isinstance(raw_unit, str) and raw_unit.strip() else None
    threshold = float(raw_val)

    if normalize_key(ma_xn) == "crcl":
        return _eval_crcl_threshold(
            ca,
            op=op,
            threshold=threshold,
            dst_unit=dst_unit,
            window_days=window_days,
            t0=t0,
            co_so=co_so,
        )

    lab = _pick_lab_in_window(
        ca.xet_nghiem,
        ma_xn,
        t0,
        window_days,
        co_so.xet_nghiem_sau_khi_dung_gio,
        require_numeric=True,
    )
    if lab is None or lab.gia_tri_so is None:
        return (
            "khong_du_du_lieu",
            _clip(f"Không có kết quả {ma_xn} trong {int(window_days)} ngày trước khi dùng."),
            [],
        )

    converted = _convert_lab_value(ma_xn, lab.gia_tri_so, lab.don_vi, dst_unit)
    if converted is None:
        return (
            "khong_du_du_lieu",
            _clip(f"Không quy đổi được đơn vị {ma_xn} ({lab.don_vi or 'rỗng'} sang {dst_unit})."),
            [],
        )

    passed = _compare(converted, op, threshold)
    after_dose = lab.thoi_diem_ket_qua > t0
    dt_str = _fmt_dt(lab.thoi_diem_ket_qua)
    lab_label = lab.ten_xet_nghiem.strip() if lab.ten_xet_nghiem.strip() else ma_xn
    src_unit_text = lab.don_vi or ""
    dst_unit_text = dst_unit or src_unit_text
    op_sym = _OP_SYMBOL[op]

    if dst_unit and _norm_unit(lab.don_vi) != _norm_unit(dst_unit):
        val_desc = (
            f"{_fmt_num(lab.gia_tri_so)} {src_unit_text} (= {_fmt_num(converted)} {dst_unit_text})"
        )
    else:
        val_desc = f"{_fmt_num(converted)} {dst_unit_text}".strip()

    thresh_desc = f"{op_sym} {_fmt_num(threshold)} {dst_unit_text}".strip()
    explanation = (
        f"{lab_label} {val_desc} lúc {dt_str} ({_threshold_status_text(passed, thresh_desc)})"
    )
    ev_desc = f"{lab_label} {_fmt_num(lab.gia_tri_so)} {src_unit_text}, {dt_str}".strip()
    evidence = [
        BangChungBHYT(
            loai="xet_nghiem",
            ban_ghi_id=lab.xet_nghiem_id,
            mo_ta=_clip(ev_desc),
            sau_khi_dung=after_dose,
        )
    ]
    return ("dat" if passed else "khong_dat", _clip(explanation), evidence)


def _eval_dau_an_sinh_hoc(
    ca: CaBenh,
    tc: TieuChi,
    *,
    t0: datetime,
    co_so: CoSoBHYT,
) -> tuple[TrangThaiNutBHYT, str, list[BangChungBHYT]]:
    ma_xn = tc.tham_so.get("ma_xet_nghiem")
    ket_qua = tc.tham_so.get("ket_qua")
    if (
        not isinstance(ma_xn, str)
        or not ma_xn.strip()
        or not isinstance(ket_qua, str)
        or not ket_qua.strip()
    ):
        return (
            "can_duoc_si_xem",
            _clip(f"{tc.mo_ta}: thiếu tham số dấu ấn sinh học, cần dược sĩ xem."),
            [],
        )
    expected = normalize_key(ket_qua).replace(" ", "_")
    if expected not in {"duong_tinh", "am_tinh"}:
        return (
            "can_duoc_si_xem",
            _clip(f"{tc.mo_ta}: giá trị kỳ vọng không chuẩn hoá, cần dược sĩ xem."),
            [],
        )

    raw_window = tc.tham_so.get("cua_so_ngay")
    window_days = (
        float(raw_window)
        if _is_number(raw_window) and float(raw_window) > 0
        else float(co_so.cua_so_xet_nghiem_ngay_mac_dinh)
    )
    lab = _pick_lab_in_window(
        ca.xet_nghiem,
        ma_xn,
        t0,
        window_days,
        co_so.xet_nghiem_sau_khi_dung_gio,
        require_numeric=False,
    )
    if lab is None or not lab.gia_tri_text:
        return (
            "khong_du_du_lieu",
            _clip(f"Chưa có kết quả {ma_xn} trong cửa sổ theo dõi."),
            [],
        )

    raw_text = lab.gia_tri_text.strip().lower()
    norm_text = normalize_key(lab.gia_tri_text)
    is_pos = "duong tinh" in norm_text or "positive" in norm_text or "(+)" in raw_text
    is_neg = "am tinh" in norm_text or "negative" in norm_text or "(-)" in raw_text
    if is_pos and not is_neg:
        detected = "duong_tinh"
        detected_label = "dương tính"
    elif is_neg and not is_pos:
        detected = "am_tinh"
        detected_label = "âm tính"
    else:
        return (
            "khong_du_du_lieu",
            _clip(f"Kết quả {ma_xn} không rõ dương tính hay âm tính."),
            [],
        )

    passed = detected == expected
    after_dose = lab.thoi_diem_ket_qua > t0
    dt_str = _fmt_dt(lab.thoi_diem_ket_qua)
    evidence = [
        BangChungBHYT(
            loai="xet_nghiem",
            ban_ghi_id=lab.xet_nghiem_id,
            mo_ta=_clip(f"{ma_xn}: {detected_label}, {dt_str}"),
            sau_khi_dung=after_dose,
        )
    ]
    return (
        "dat" if passed else "khong_dat",
        _clip(f"{ma_xn} {detected_label} lúc {dt_str}."),
        evidence,
    )


def _eval_chi_so_nguoi_benh(
    ca: CaBenh,
    tc: TieuChi,
    *,
    t0: datetime,
) -> tuple[TrangThaiNutBHYT, str, list[BangChungBHYT]]:
    chi_so = tc.tham_so.get("chi_so")
    op = tc.tham_so.get("toan_tu")
    raw_val = tc.tham_so.get("gia_tri")
    if (
        not isinstance(chi_so, str)
        or not isinstance(op, str)
        or op not in _OP_SYMBOL
        or not _is_number(raw_val)
    ):
        return (
            "can_duoc_si_xem",
            _clip(f"{tc.mo_ta}: thiếu tham số chỉ số người bệnh, cần dược sĩ xem."),
            [],
        )
    threshold = float(raw_val)
    op_sym = _OP_SYMBOL[op]
    metric = normalize_key(chi_so)

    if metric == "tuoi":
        tuoi = ca.nguoi_benh.tuoi
        if tuoi is None:
            return ("khong_du_du_lieu", "Thiếu thông tin tuổi người bệnh.", [])
        passed = _compare(float(tuoi), op, threshold)
        evidence = [
            BangChungBHYT(
                loai="nguoi_benh",
                ban_ghi_id=ca.nguoi_benh.nguoi_benh_id,
                mo_ta=f"Tuổi {tuoi}",
                sau_khi_dung=False,
            )
        ]
        thresh_desc = f"{op_sym} {_fmt_num(threshold)}"
        return (
            "dat" if passed else "khong_dat",
            _clip(f"Tuổi {tuoi} ({_threshold_status_text(passed, thresh_desc)})."),
            evidence,
        )

    if metric == "bmi":
        weight = _pick_latest_vital(ca.sinh_hieu, "can_nang", t0)
        height = _pick_latest_vital(ca.sinh_hieu, "chieu_cao", t0)
        if weight is None or height is None or weight.gia_tri <= 0 or height.gia_tri <= 0:
            return ("khong_du_du_lieu", "Thiếu cân nặng hoặc chiều cao để tính BMI.", [])
        w_unit = _norm_unit(weight.don_vi)
        h_unit = _norm_unit(height.don_vi)
        if w_unit not in {"", "kg"} or h_unit not in {"", "cm", "m"}:
            return (
                "khong_du_du_lieu",
                "Đơn vị cân nặng hoặc chiều cao không hỗ trợ tính BMI.",
                [],
            )
        height_m = height.gia_tri if h_unit == "m" else height.gia_tri / 100.0
        bmi = float(weight.gia_tri) / (height_m * height_m)
        passed = _compare(bmi, op, threshold)
        evidence = [
            BangChungBHYT(
                loai="sinh_hieu",
                ban_ghi_id=weight.sinh_hieu_id,
                mo_ta=_clip(
                    f"BMI {_fmt_num(bmi)} kg/m² "
                    f"(cân nặng {_fmt_num(weight.gia_tri)} {weight.don_vi}, "
                    f"chiều cao {_fmt_num(height.gia_tri)} {height.don_vi})"
                ),
                sau_khi_dung=weight.thoi_diem_do > t0 or height.thoi_diem_do > t0,
            )
        ]
        thresh_desc = f"{op_sym} {_fmt_num(threshold)}"
        return (
            "dat" if passed else "khong_dat",
            _clip(f"BMI {_fmt_num(bmi)} kg/m² ({_threshold_status_text(passed, thresh_desc)})."),
            evidence,
        )

    return (
        "can_duoc_si_xem",
        _clip(f"{tc.mo_ta}: chỉ số '{chi_so}' chưa hỗ trợ tự động, cần dược sĩ xem."),
        [],
    )


def _eval_doi_tuong_nguoi_benh(
    ca: CaBenh,
    tc: TieuChi,
) -> tuple[TrangThaiNutBHYT, str, list[BangChungBHYT]]:
    has_age = "tuoi_toi_da" in tc.tham_so
    has_care = "loai_dieu_tri" in tc.tham_so
    if not has_age and not has_care:
        return (
            "can_duoc_si_xem",
            _clip(f"{tc.mo_ta}: thiếu tham số đối tượng người bệnh, cần dược sĩ xem."),
            [],
        )

    states: list[TrangThaiNutBHYT] = []
    parts: list[str] = []
    evidence: list[BangChungBHYT] = []

    if has_age:
        max_age = tc.tham_so.get("tuoi_toi_da")
        if not _is_number(max_age):
            return ("can_duoc_si_xem", _clip(f"{tc.mo_ta}: tuoi_toi_da không hợp lệ."), [])
        tuoi = ca.nguoi_benh.tuoi
        if tuoi is None:
            states.append("khong_du_du_lieu")
            parts.append("Thiếu tuổi người bệnh.")
        else:
            ok = float(tuoi) < float(max_age)
            states.append("dat" if ok else "khong_dat")
            thresh_desc = f"< {_fmt_num(float(max_age))}"
            parts.append(f"Tuổi {tuoi} ({_threshold_status_text(ok, thresh_desc)}).")
            evidence.append(
                BangChungBHYT(
                    loai="nguoi_benh",
                    ban_ghi_id=ca.nguoi_benh.nguoi_benh_id,
                    mo_ta=f"Tuổi {tuoi}",
                    sau_khi_dung=False,
                )
            )

    if has_care:
        expected_care = tc.tham_so.get("loai_dieu_tri")
        if not isinstance(expected_care, str) or not expected_care.strip():
            return ("can_duoc_si_xem", _clip(f"{tc.mo_ta}: loai_dieu_tri không hợp lệ."), [])
        actual_care = ca.dot_dieu_tri.loai_dieu_tri
        if not actual_care:
            states.append("khong_du_du_lieu")
            parts.append("Thiếu loại điều trị.")
        else:
            ok = normalize_key(actual_care) == normalize_key(expected_care)
            states.append("dat" if ok else "khong_dat")
            if ok:
                parts.append(f"Loại điều trị: {actual_care} (đạt yêu cầu {expected_care}).")
            else:
                parts.append(f"Loại điều trị: {actual_care} (chưa đạt: cần {expected_care}).")
            evidence.append(
                BangChungBHYT(
                    loai="y_lenh",
                    ban_ghi_id=ca.dot_dieu_tri.dot_dieu_tri_id,
                    mo_ta=f"Loại điều trị: {actual_care}",
                    sau_khi_dung=False,
                )
            )

    return (_combine_tat_ca(states), _clip(" ".join(parts)), evidence[:MAX_BANG_CHUNG_MOI_LA])


def _eval_cap_cuu(ca: CaBenh) -> tuple[TrangThaiNutBHYT, str, list[BangChungBHYT]]:
    priority = ca.y_lenh_cho_duyet.muc_uu_tien or ""
    if normalize_key(priority) == "cap cuu":
        return (
            "dat",
            "Y lệnh thuộc mức ưu tiên cấp cứu.",
            [
                BangChungBHYT(
                    loai="y_lenh",
                    ban_ghi_id=ca.y_lenh_cho_duyet.y_lenh_id,
                    mo_ta="Mức ưu tiên y lệnh: cap_cuu",
                    sau_khi_dung=False,
                )
            ],
        )
    return ("khong_dat", "Không phải trường hợp cấp cứu theo mức ưu tiên y lệnh.", [])


def _drug_search_terms(
    resolved: KetQuaPhanGiai,
    row: DongDanhMuc,
    line: ChiTietYLenh,
    drugs_by_id: Mapping[str, Thuoc],
    ingredients_by_id: Mapping[str, HoatChat],
) -> tuple[str, ...]:
    raw_terms: list[str] = [row.ten_hoat_chat_van_ban]
    for tp in resolved.thanh_phan:
        raw_terms.append(tp.ten_inn)
        if tp.ten_viet:
            raw_terms.append(tp.ten_viet)
        raw_terms.append(tp.hoat_chat_id.replace("_", " "))
    if line.thuoc_id and line.thuoc_id in drugs_by_id:
        for comp in drugs_by_id[line.thuoc_id].thanh_phan:
            hc = ingredients_by_id.get(comp.hoat_chat_id)
            if hc is not None:
                raw_terms.append(hc.ten_hoat_chat)
                if hc.ten_quoc_te:
                    raw_terms.append(hc.ten_quoc_te)
    cleaned: list[str] = []
    seen: set[str] = set()
    for term in raw_terms:
        norm = normalize_key(term)
        if len(norm) >= 3 and norm not in seen:
            seen.add(norm)
            cleaned.append(norm)
    return tuple(cleaned)


def _eval_hoi_chan(
    ca: CaBenh,
    *,
    t0: datetime,
    hoat_chat_ids: Sequence[str],
    drug_terms: Sequence[str],
) -> tuple[TrangThaiNutBHYT, str, list[BangChungBHYT]]:
    axis_set = set(hoat_chat_ids)
    matched_consults = [
        item
        for item in ca.phieu_hoi_chan
        if item.thoi_diem <= t0 and bool(set(item.hoat_chat_ids) & axis_set)
    ]
    if matched_consults:
        matched_consults.sort(
            key=lambda item: (item.thoi_diem, item.phieu_hoi_chan_id),
            reverse=True,
        )
        evidence = [
            BangChungBHYT(
                loai="phieu_hoi_chan",
                ban_ghi_id=item.phieu_hoi_chan_id,
                mo_ta=_clip(f"Phiếu hội chẩn {item.phieu_hoi_chan_id}, {_fmt_dt(item.thoi_diem)}"),
                sau_khi_dung=False,
            )
            for item in matched_consults[:MAX_BANG_CHUNG_MOI_LA]
        ]
        first = matched_consults[0]
        return (
            "dat",
            _clip(f"Có phiếu hội chẩn {first.phieu_hoi_chan_id} trước khi dùng thuốc."),
            evidence,
        )

    matched_notes = []
    for note in ca.dien_bien:
        if note.thoi_diem_ghi > t0:
            continue
        norm = normalize_key(note.noi_dung)
        if "hoi chan" not in norm:
            continue
        if "chua hoi chan" in norm or "khong hoi chan" in norm:
            continue
        if any(re.search(rf"\b{re.escape(term)}\b", norm) for term in drug_terms):
            matched_notes.append(note)
    if matched_notes:
        matched_notes.sort(key=lambda item: (item.thoi_diem_ghi, item.dien_bien_id), reverse=True)
        evidence = [
            BangChungBHYT(
                loai="phieu_hoi_chan",
                ban_ghi_id=item.dien_bien_id,
                mo_ta=_clip(
                    f"Diễn biến {item.dien_bien_id}, {_fmt_dt(item.thoi_diem_ghi)} "
                    "(nhắc hội chẩn, chưa có phiếu có cấu trúc)"
                ),
                sau_khi_dung=False,
            )
            for item in matched_notes[:MAX_BANG_CHUNG_MOI_LA]
        ]
        return (
            "can_duoc_si_xem",
            "Chưa có phiếu hội chẩn có cấu trúc; diễn biến có nhắc hội chẩn, cần dược sĩ xem.",
            evidence,
        )

    return ("khong_dat", "Chưa có phiếu hội chẩn trước thời điểm bắt đầu dùng thuốc.", [])


def _eval_leaf(
    ca: CaBenh,
    tc: TieuChi,
    *,
    t0: datetime,
    co_so: CoSoBHYT,
    hoat_chat_ids: Sequence[str],
    drug_terms: Sequence[str],
) -> tuple[TrangThaiNutBHYT, str, list[BangChungBHYT], tuple[str, ...]]:
    if tc.loai in ("chan_doan", "tinh_trang_lam_sang"):
        state, text, ev = _eval_chan_doan(ca, tc)
        return state, text, ev, ()
    if tc.loai == "xet_nghiem_nguong":
        state, text, ev = _eval_xet_nghiem_nguong(ca, tc, t0=t0, co_so=co_so)
        return state, text, ev, ()
    if tc.loai == "dau_an_sinh_hoc":
        state, text, ev = _eval_dau_an_sinh_hoc(ca, tc, t0=t0, co_so=co_so)
        return state, text, ev, ()
    if tc.loai == "chi_so_nguoi_benh":
        state, text, ev = _eval_chi_so_nguoi_benh(ca, tc, t0=t0)
        return state, text, ev, ()
    if tc.loai == "doi_tuong_nguoi_benh":
        state, text, ev = _eval_doi_tuong_nguoi_benh(ca, tc)
        return state, text, ev, ()
    if tc.loai == "cap_cuu":
        state, text, ev = _eval_cap_cuu(ca)
        return state, text, ev, ()
    if tc.loai == "hoi_chan":
        state, text, ev = _eval_hoi_chan(
            ca,
            t0=t0,
            hoat_chat_ids=hoat_chat_ids,
            drug_terms=drug_terms,
        )
        return state, text, ev, ()
    if tc.loai == "chi_dinh_theo_tai_lieu":
        return (
            "dat",
            "Quy định chung về chỉ định theo tài liệu chuyên môn (chỉ hiện lưu ý).",
            [],
            (_LUU_Y_CHI_DINH,),
        )
    return (
        "can_duoc_si_xem",
        _clip(f"{tc.mo_ta}: cần dược sĩ đối chiếu hồ sơ lâm sàng."),
        [],
        (),
    )


def _build_noi_dung_model(raw: object) -> NoiDungNhanhBHYT | None:
    if not isinstance(raw, Mapping) or not raw:
        return None
    return NoiDungNhanhBHYT.model_validate(dict(raw))


def _apply_noi_dung(
    base_status: TrangThaiNutBHYT,
    base_without_nd: TrangThaiNutBHYT,
    raw_noi_dung: object,
    co_so: CoSoBHYT,
    explanation: str,
) -> tuple[TrangThaiNutBHYT, TrangThaiNutBHYT, NoiDungNhanhBHYT | None, str]:
    nd_model = _build_noi_dung_model(raw_noi_dung)
    if nd_model is None or not isinstance(raw_noi_dung, Mapping):
        return base_status, base_without_nd, None, explanation
    if _facility_matches_scope(co_so, raw_noi_dung):
        return base_status, base_without_nd, nd_model, explanation
    suffix = "Cơ sở không thuộc nơi dùng được phép."
    combined = f"{explanation} {suffix}".strip() if explanation else suffix
    return "khong_dat", base_without_nd, nd_model, _clip(combined)


def _eval_tree(
    expr: Mapping[str, Any],
    *,
    ca: CaBenh,
    criteria_by_id: Mapping[str, TieuChi],
    t0: datetime,
    co_so: CoSoBHYT,
    hoat_chat_ids: Sequence[str],
    drug_terms: Sequence[str],
) -> _EvalNode:
    raw_rate = expr.get("ty_le")
    ty_le = raw_rate if isinstance(raw_rate, int) and not isinstance(raw_rate, bool) else None
    raw_nd = expr.get("noi_dung")

    if "tieu_chi" in expr:
        tc_id = str(expr["tieu_chi"])
        tc = criteria_by_id.get(tc_id)
        if tc is None:
            base_state: TrangThaiNutBHYT = "can_duoc_si_xem"
            explanation = _clip(f"Không tìm thấy tiêu chí {tc_id}.")
            evidence: list[BangChungBHYT] = []
            notes: tuple[str, ...] = ()
            tc_summary = None
        else:
            base_state, explanation, evidence, notes = _eval_leaf(
                ca,
                tc,
                t0=t0,
                co_so=co_so,
                hoat_chat_ids=hoat_chat_ids,
                drug_terms=drug_terms,
            )
            tc_summary = _make_tc_summary(tc)
        final_state, without_nd, nd_model, final_text = _apply_noi_dung(
            base_state, base_state, raw_nd, co_so, explanation
        )
        return _EvalNode(
            node=NutKetQua(
                phep="tieu_chi",
                trang_thai=final_state,
                ty_le=ty_le,
                noi_dung=nd_model,
                ngoai_pham_vi=False,
                con=[],
                tieu_chi=tc_summary,
                giai_thich=_clip(final_text),
                bang_chung=evidence[:MAX_BANG_CHUNG_MOI_LA],
            ),
            status_without_noi_dung=without_nd,
            luu_y=notes,
        )

    if "tat_ca" in expr:
        raw_children = expr.get("tat_ca") or []
        evaluated = [
            _eval_tree(
                child,
                ca=ca,
                criteria_by_id=criteria_by_id,
                t0=t0,
                co_so=co_so,
                hoat_chat_ids=hoat_chat_ids,
                drug_terms=drug_terms,
            )
            for child in raw_children[:MAX_CON_MOI_NUT]
        ]
        base_state = _combine_tat_ca([item.node.trang_thai for item in evaluated])
        base_without_nd = _combine_tat_ca([item.status_without_noi_dung for item in evaluated])
        explanation = "" if evaluated else "Không có điều kiện lâm sàng riêng."
        final_state, without_nd, nd_model, final_text = _apply_noi_dung(
            base_state, base_without_nd, raw_nd, co_so, explanation
        )
        notes = tuple(note for item in evaluated for note in item.luu_y)
        return _EvalNode(
            node=NutKetQua(
                phep="tat_ca",
                trang_thai=final_state,
                ty_le=ty_le,
                noi_dung=nd_model,
                ngoai_pham_vi=False,
                con=[item.node for item in evaluated],
                tieu_chi=None,
                giai_thich=_clip(final_text),
                bang_chung=[],
            ),
            status_without_noi_dung=without_nd,
            luu_y=notes,
        )

    if "mot_trong" in expr:
        raw_children = expr.get("mot_trong") or []
        evaluated = [
            _eval_tree(
                child,
                ca=ca,
                criteria_by_id=criteria_by_id,
                t0=t0,
                co_so=co_so,
                hoat_chat_ids=hoat_chat_ids,
                drug_terms=drug_terms,
            )
            for child in raw_children[:MAX_CON_MOI_NUT]
        ]
        base_state = _combine_mot_trong([item.node.trang_thai for item in evaluated])
        base_without_nd = _combine_mot_trong([item.status_without_noi_dung for item in evaluated])
        final_state, without_nd, nd_model, final_text = _apply_noi_dung(
            base_state, base_without_nd, raw_nd, co_so, ""
        )
        notes = tuple(note for item in evaluated for note in item.luu_y)
        return _EvalNode(
            node=NutKetQua(
                phep="mot_trong",
                trang_thai=final_state,
                ty_le=ty_le,
                noi_dung=nd_model,
                ngoai_pham_vi=False,
                con=[item.node for item in evaluated],
                tieu_chi=None,
                giai_thich=_clip(final_text),
                bang_chung=[],
            ),
            status_without_noi_dung=without_nd,
            luu_y=notes,
        )

    if "mien_khi" in expr and "thi" in expr:
        eval_x = _eval_tree(
            expr["mien_khi"],
            ca=ca,
            criteria_by_id=criteria_by_id,
            t0=t0,
            co_so=co_so,
            hoat_chat_ids=hoat_chat_ids,
            drug_terms=drug_terms,
        )
        eval_y = _eval_tree(
            expr["thi"],
            ca=ca,
            criteria_by_id=criteria_by_id,
            t0=t0,
            co_so=co_so,
            hoat_chat_ids=hoat_chat_ids,
            drug_terms=drug_terms,
        )
        base_state = _combine_mien_khi(eval_x.node.trang_thai, eval_y.node.trang_thai)
        base_without_nd = _combine_mien_khi(
            eval_x.status_without_noi_dung, eval_y.status_without_noi_dung
        )
        explanation = ""
        if eval_x.node.trang_thai == "dat":
            explanation = "Được miễn điều kiện nhờ thoả nhánh miễn khi."
        final_state, without_nd, nd_model, final_text = _apply_noi_dung(
            base_state, base_without_nd, raw_nd, co_so, explanation
        )
        return _EvalNode(
            node=NutKetQua(
                phep="mien_khi",
                trang_thai=final_state,
                ty_le=ty_le,
                noi_dung=nd_model,
                ngoai_pham_vi=False,
                con=[eval_x.node, eval_y.node],
                tieu_chi=None,
                giai_thich=_clip(final_text),
                bang_chung=[],
            ),
            status_without_noi_dung=without_nd,
            luu_y=(*eval_x.luu_y, *eval_y.luu_y),
        )

    if "chi_ap_dung_tai" in expr and "dieu_kien" in expr:
        scope = expr["chi_ap_dung_tai"]
        in_scope = isinstance(scope, Mapping) and _facility_matches_scope(co_so, scope)
        if not in_scope:
            final_state, without_nd, nd_model, final_text = _apply_noi_dung(
                "dat", "dat", raw_nd, co_so, "Điều kiện không áp dụng tại cơ sở này."
            )
            return _EvalNode(
                node=NutKetQua(
                    phep="chi_ap_dung_tai",
                    trang_thai=final_state,
                    ty_le=ty_le,
                    noi_dung=nd_model,
                    ngoai_pham_vi=True,
                    con=[],
                    tieu_chi=None,
                    giai_thich=_clip(final_text),
                    bang_chung=[],
                ),
                status_without_noi_dung=without_nd,
                luu_y=(),
            )
        eval_child = _eval_tree(
            expr["dieu_kien"],
            ca=ca,
            criteria_by_id=criteria_by_id,
            t0=t0,
            co_so=co_so,
            hoat_chat_ids=hoat_chat_ids,
            drug_terms=drug_terms,
        )
        final_state, without_nd, nd_model, final_text = _apply_noi_dung(
            eval_child.node.trang_thai,
            eval_child.status_without_noi_dung,
            raw_nd,
            co_so,
            "",
        )
        return _EvalNode(
            node=NutKetQua(
                phep="chi_ap_dung_tai",
                trang_thai=final_state,
                ty_le=ty_le,
                noi_dung=nd_model,
                ngoai_pham_vi=False,
                con=[eval_child.node],
                tieu_chi=None,
                giai_thich=_clip(final_text),
                bang_chung=[],
            ),
            status_without_noi_dung=without_nd,
            luu_y=eval_child.luu_y,
        )

    return _EvalNode(
        node=NutKetQua(
            phep="tieu_chi",
            trang_thai="can_duoc_si_xem",
            ty_le=ty_le,
            noi_dung=_build_noi_dung_model(raw_nd),
            ngoai_pham_vi=False,
            con=[],
            tieu_chi=None,
            giai_thich="Cấu trúc nút điều kiện không nhận diện được, cần dược sĩ xem.",
            bang_chung=[],
        ),
        status_without_noi_dung="can_duoc_si_xem",
        luu_y=(),
    )


def _collect_branch_rates(
    node: NutKetQua,
    inherited_rate: int | None,
) -> tuple[bool, list[int], list[int]]:
    """Thu `(co_ty_le_rieng, ty_le_nhanh_dat, ty_le_nhanh_kha_thi)` từ cây kết quả."""
    eff = node.ty_le if node.ty_le is not None else inherited_rate
    self_exp = node.ty_le is not None

    if node.phep == "tieu_chi" or node.ngoai_pham_vi or not node.con:
        rates = [eff] if eff is not None else []
        dat_rates = rates if node.trang_thai == "dat" else []
        poss_rates = rates if node.trang_thai != "khong_dat" else []
        return self_exp, dat_rates, poss_rates

    if node.phep == "chi_ap_dung_tai":
        c_exp, c_dat, c_poss = _collect_branch_rates(node.con[0], eff)
        if node.trang_thai == "khong_dat":
            return self_exp or c_exp, [], []
        return self_exp or c_exp, c_dat if node.trang_thai == "dat" else [], c_poss

    if node.phep == "mot_trong":
        results = [_collect_branch_rates(child, eff) for child in node.con]
        any_exp = self_exp or any(c_exp for c_exp, _, _ in results)
        if node.trang_thai == "khong_dat":
            return any_exp, [], []
        dat_rates: list[int] = []
        poss_rates: list[int] = []
        for child, (_, c_dat, c_poss) in zip(node.con, results, strict=True):
            if node.trang_thai == "dat" and child.trang_thai == "dat":
                dat_rates.extend(c_dat)
            if child.trang_thai != "khong_dat":
                poss_rates.extend(c_poss)
        return any_exp, _dedup_ints(dat_rates), _dedup_ints(poss_rates)

    # tat_ca hoặc mien_khi
    results = [_collect_branch_rates(child, eff) for child in node.con]
    explicit_children = [
        (child, c_dat, c_poss)
        for child, (c_exp, c_dat, c_poss) in zip(node.con, results, strict=True)
        if c_exp
    ]
    if explicit_children:
        if node.trang_thai == "khong_dat":
            return True, [], []
        dat_rates = []
        poss_rates = []
        for _, c_dat, c_poss in explicit_children:
            if node.trang_thai == "dat":
                dat_rates.extend(c_dat)
            poss_rates.extend(c_poss)
        return True, _dedup_ints(dat_rates), _dedup_ints(poss_rates)

    rates = [eff] if eff is not None else []
    dat_rates = rates if node.trang_thai == "dat" else []
    poss_rates = rates if node.trang_thai != "khong_dat" else []
    return self_exp, dat_rates, poss_rates


def _all_declared_tree_rates(node: NutKetQua | None, fallback: int | None) -> list[int]:
    rates: list[int] = []

    def _walk(cur: NutKetQua) -> None:
        if cur.ty_le is not None:
            rates.append(cur.ty_le)
        for child in cur.con:
            _walk(child)

    if node is not None:
        _walk(node)
    unique = _dedup_ints(rates)
    if unique:
        return unique
    return [fallback] if fallback is not None else []


def _collect_decisive_leaves(node: NutKetQua, ket_luan: KetLuanBHYT) -> list[NutKetQua]:
    """Thu các lá quyết định cho tóm tắt, bỏ nhánh ngoài phạm vi và nhánh không quyết định."""
    if node.ngoai_pham_vi:
        return []
    if node.phep == "tieu_chi":
        return [node]
    if node.phep == "chi_ap_dung_tai":
        leaves: list[NutKetQua] = []
        for child in node.con:
            leaves.extend(_collect_decisive_leaves(child, ket_luan))
        return leaves

    if ket_luan == "dat":
        if node.phep in ("mot_trong", "mien_khi") and node.trang_thai != "dat":
            return []
        leaves = []
        for child in node.con:
            if child.trang_thai == "dat":
                leaves.extend(_collect_decisive_leaves(child, ket_luan))
        return leaves

    if node.phep in ("mot_trong", "mien_khi"):
        if node.trang_thai == "dat":
            return []
        leaves = []
        for child in node.con:
            leaves.extend(_collect_decisive_leaves(child, ket_luan))
        return leaves

    if ket_luan == "can_xem":
        failing = [child for child in node.con if child.trang_thai == "khong_dat"]
        targets = failing if failing else node.con
    else:
        targets = [child for child in node.con if child.trang_thai != "dat"]

    leaves = []
    for child in targets:
        leaves.extend(_collect_decisive_leaves(child, ket_luan))
    return leaves


def _build_tom_tat(
    ket_luan: KetLuanBHYT,
    root: NutKetQua | None,
    *,
    failed_only_noi_dung: bool,
    rate_conflict: bool,
    conflict_rates: Sequence[int],
) -> str:
    if failed_only_noi_dung:
        return "Sai nơi dùng: cơ sở không thuộc hạng hoặc chuyên khoa được thanh toán theo ghi chú."
    if rate_conflict:
        rates_text = ", ".join(f"{rate}%" for rate in conflict_rates)
        return _clip(
            f"Nhiều nhánh điều kiện cùng đạt với tỷ lệ khác nhau ({rates_text}), cần dược sĩ chọn."
        )
    if root is None:
        if ket_luan == "dat":
            return "Thuộc danh mục BHYT, không có điều kiện ghi chú riêng."
        return ""
    if root.ngoai_pham_vi:
        return "Điều kiện ghi chú không áp dụng tại hạng và loại cơ sở hiện tại."

    leaves = _collect_decisive_leaves(root, ket_luan)
    if not leaves:
        if ket_luan == "dat":
            return "Đáp ứng điều kiện nơi dùng ghi trong danh mục."
        return root.giai_thich or "Chưa đáp ứng điều kiện nơi dùng."

    chosen: list[NutKetQua] = []
    if ket_luan == "dat":
        chosen = [leaf for leaf in leaves if leaf.trang_thai == "dat"]
    elif ket_luan == "can_xem":
        chosen = [leaf for leaf in leaves if leaf.trang_thai == "khong_dat"]
    elif ket_luan == "khong_du_du_lieu":
        missing = [leaf for leaf in leaves if leaf.trang_thai == "khong_du_du_lieu"]
        review = [leaf for leaf in leaves if leaf.trang_thai == "can_duoc_si_xem"]
        failed = [leaf for leaf in leaves if leaf.trang_thai == "khong_dat"]
        if failed and (missing or review):
            chosen = [failed[0], (missing or review)[0]]
        else:
            chosen = [*missing, *review]

    snippets: list[str] = []
    for leaf in chosen:
        text = leaf.giai_thich.strip().rstrip(".")
        if text and text not in snippets:
            snippets.append(text)
            if len(snippets) >= 2:
                break
    if snippets:
        return _clip("; ".join(snippets) + ".")
    return _clip(root.giai_thich)


def _has_consultation_pair(row: DongDanhMuc) -> bool:
    if row.bieu_thuc_dieu_kien is None:
        return False
    ids = {tc.tieu_chi_id for tc in row.tieu_chi}
    has_hc0 = any(item.endswith(":HC0") for item in ids)
    has_hc1 = any(item.endswith(":HC1") for item in ids)
    return has_hc0 and has_hc1


def _row_fallback_rates(row: DongDanhMuc) -> tuple[int | None, list[int]]:
    if row.ty_le_mac_dinh is not None:
        return row.ty_le_mac_dinh, []
    if row.ty_le_thanh_toan is not None:
        return row.ty_le_thanh_toan, []
    unique = _dedup_ints(row.ty_le_cac_gia_tri)
    if len(unique) == 1:
        return unique[0], []
    if len(unique) > 1:
        return None, unique
    return 100, []


def _candidate_outcome_key(
    result: KetQuaDongBHYT,
) -> tuple[KetLuanBHYT, int | None, int | None, tuple[int, ...]]:
    return (
        result.ket_luan,
        result.ty_le_thanh_toan,
        result.ty_le_neu_dat,
        tuple(result.cac_ty_le_co_the),
    )


def _evaluate_candidate_row_core(
    ca: CaBenh,
    nhom: NhomDongBHYT,
    line: ChiTietYLenh,
    row: DongDanhMuc,
    *,
    ten_hien_thi: str,
    route_group: NhomDuongDungBHYT | None,
    resolved: KetQuaPhanGiai,
    hoat_chat_ids: Sequence[str],
    co_so: CoSoBHYT,
    drugs_by_id: Mapping[str, Thuoc],
    ingredients_by_id: Mapping[str, HoatChat],
) -> KetQuaDongBHYT:
    unapproved = _row_has_unapproved(row)
    base_luu_y: list[str] = []
    if row.can_hoi_chan and not _has_consultation_pair(row):
        base_luu_y.append(_LUU_Y_THIEU_HOI_CHAN)
    capped_hc_ids = list(hoat_chat_ids[:20])

    # Bước 4: kiểm hạng cơ sở ở mức dòng (chỉ Phụ lục I có cột hạng).
    if (
        row.phu_luc == "I"
        and row.noi_dung_cho_phep is not None
        and row.noi_dung_cho_phep.hang
        and co_so.ma_hang_danh_muc not in row.noi_dung_cho_phep.hang
        and not _is_registered_override(co_so, hoat_chat_ids, route_group, row)
    ):
        ty_le_neu_dat, cac_ty_le = _row_fallback_rates(row)
        return KetQuaDongBHYT(
            chi_tiet_y_lenh_id=line.chi_tiet_y_lenh_id,
            ten_hien_thi=ten_hien_thi,
            nhom=nhom,
            hoat_chat_ids=capped_hc_ids,
            nhom_duong_dung=route_group,
            ket_luan="can_xem",
            nhan_hien_thi=_NHAN_KET_LUAN["can_xem"],
            tom_tat="Cơ sở không thuộc hạng được dùng theo danh mục BHYT.",
            dong_danh_muc=row,
            ty_le_thanh_toan=None,
            ty_le_neu_dat=ty_le_neu_dat,
            cac_ty_le_co_the=cac_ty_le,
            cay_ket_qua=None,
            luu_y=_dedup_strings(base_luu_y),
            du_lieu_chua_duyet=unapproved,
        )

    # Bước 5: chấm cây điều kiện.
    default_rate = (
        row.ty_le_mac_dinh
        if row.ty_le_mac_dinh is not None
        else (row.ty_le_thanh_toan if row.ty_le_thanh_toan is not None else 100)
    )
    if row.bieu_thuc_dieu_kien is None:
        all_luu_y = _dedup_strings([_LUU_Y_CHI_DINH, *base_luu_y])
        return KetQuaDongBHYT(
            chi_tiet_y_lenh_id=line.chi_tiet_y_lenh_id,
            ten_hien_thi=ten_hien_thi,
            nhom=nhom,
            hoat_chat_ids=capped_hc_ids,
            nhom_duong_dung=route_group,
            ket_luan="dat",
            nhan_hien_thi=_NHAN_KET_LUAN["dat"],
            tom_tat="Thuộc danh mục BHYT, không có điều kiện ghi chú riêng.",
            dong_danh_muc=row,
            ty_le_thanh_toan=default_rate,
            ty_le_neu_dat=None,
            cac_ty_le_co_the=[],
            cay_ket_qua=None,
            luu_y=all_luu_y,
            du_lieu_chua_duyet=unapproved,
        )

    criteria_by_id = {tc.tieu_chi_id: tc for tc in row.tieu_chi}
    drug_terms = _drug_search_terms(resolved, row, line, drugs_by_id, ingredients_by_id)
    eval_root = _eval_tree(
        row.bieu_thuc_dieu_kien,
        ca=ca,
        criteria_by_id=criteria_by_id,
        t0=line.bat_dau,
        co_so=co_so,
        hoat_chat_ids=hoat_chat_ids,
        drug_terms=drug_terms,
    )
    root_node = eval_root.node
    failed_only_noi_dung = (
        root_node.trang_thai == "khong_dat" and eval_root.status_without_noi_dung != "khong_dat"
    )

    inherited_root = row.ty_le_mac_dinh if row.ty_le_mac_dinh is not None else row.ty_le_thanh_toan
    has_exp, dat_rates, poss_rates = _collect_branch_rates(root_node, inherited_root)
    if not has_exp and inherited_root is None:
        dat_rates = [100] if root_node.trang_thai == "dat" else []
        poss_rates = [100] if root_node.trang_thai != "khong_dat" else []

    rate_conflict = False
    ty_le_thanh_toan: int | None = None
    ty_le_neu_dat: int | None = None
    cac_ty_le_co_the: list[int] = []

    if root_node.trang_thai == "dat":
        if len(dat_rates) > 1:
            rate_conflict = True
            ket_luan: KetLuanBHYT = "khong_du_du_lieu"
            cac_ty_le_co_the = dat_rates
        else:
            ket_luan = "dat"
            ty_le_thanh_toan = dat_rates[0] if dat_rates else default_rate
    elif root_node.trang_thai == "khong_dat":
        ket_luan = "can_xem"
        rates = poss_rates if poss_rates else _all_declared_tree_rates(root_node, default_rate)
        if len(rates) == 1:
            ty_le_neu_dat = rates[0]
        elif len(rates) > 1:
            cac_ty_le_co_the = rates
    else:
        ket_luan = "khong_du_du_lieu"
        rates = poss_rates if poss_rates else _all_declared_tree_rates(root_node, default_rate)
        if len(rates) == 1:
            ty_le_neu_dat = rates[0]
        elif len(rates) > 1:
            cac_ty_le_co_the = rates

    tree_luu_y = list(eval_root.luu_y)
    if ket_luan == "dat":
        tree_luu_y.insert(0, _LUU_Y_CHI_DINH)
    all_luu_y = _dedup_strings([*tree_luu_y, *base_luu_y])
    tom_tat = _build_tom_tat(
        ket_luan,
        root_node,
        failed_only_noi_dung=failed_only_noi_dung,
        rate_conflict=rate_conflict,
        conflict_rates=cac_ty_le_co_the,
    )

    return KetQuaDongBHYT(
        chi_tiet_y_lenh_id=line.chi_tiet_y_lenh_id,
        ten_hien_thi=ten_hien_thi,
        nhom=nhom,
        hoat_chat_ids=capped_hc_ids,
        nhom_duong_dung=route_group,
        ket_luan=ket_luan,
        nhan_hien_thi=_NHAN_KET_LUAN[ket_luan],
        tom_tat=tom_tat,
        dong_danh_muc=row,
        dong_ung_vien=[],
        ty_le_thanh_toan=ty_le_thanh_toan,
        ty_le_neu_dat=ty_le_neu_dat,
        cac_ty_le_co_the=cac_ty_le_co_the,
        cay_ket_qua=root_node,
        luu_y=all_luu_y,
        du_lieu_chua_duyet=unapproved,
    )


def _evaluate_candidate_row(
    ca: CaBenh,
    nhom: NhomDongBHYT,
    line: ChiTietYLenh,
    row: DongDanhMuc,
    *,
    ten_hien_thi: str,
    route_group: NhomDuongDungBHYT | None,
    resolved: KetQuaPhanGiai,
    hoat_chat_ids: Sequence[str],
    co_so: CoSoBHYT,
    drugs_by_id: Mapping[str, Thuoc],
    ingredients_by_id: Mapping[str, HoatChat],
    ten_goi: str | None = None,
) -> KetQuaDongBHYT:
    if ten_goi is not None:
        hoat_chat_ids = list(dict.fromkeys(item.hoat_chat_id for item in row.thanh_phan))
    result = _evaluate_candidate_row_core(
        ca,
        nhom,
        line,
        row,
        ten_hien_thi=ten_hien_thi,
        route_group=route_group,
        resolved=resolved,
        hoat_chat_ids=hoat_chat_ids,
        co_so=co_so,
        drugs_by_id=drugs_by_id,
        ingredients_by_id=ingredients_by_id,
    )
    if ten_goi is None:
        return result
    return result.model_copy(
        update={
            "luu_y": _dedup_strings(
                [
                    f'Khớp theo tên gọi "{ten_goi.capitalize()}", chờ dược sĩ duyệt.',
                    *result.luu_y,
                ]
            ),
            "du_lieu_chua_duyet": True,
        }
    )


def _evaluate_line(
    ca: CaBenh,
    nhom: NhomDongBHYT,
    line: ChiTietYLenh,
    *,
    resolve: Callable[[CaBenh, ChiTietYLenh], KetQuaPhanGiai],
    tra_cuu: Callable[[str], TraCuuBHYT],
    co_so: CoSoBHYT,
    drugs_by_id: Mapping[str, Thuoc],
    ingredients_by_id: Mapping[str, HoatChat],
    ten_goi_khac: Sequence[TenGoiKhacBHYT] = (),
    dong_theo_id: Callable[[Sequence[str]], list[DongDanhMuc]] | None = None,
) -> KetQuaDongBHYT:
    ten_hien_thi = _display_line_name(line, drugs_by_id)
    raw_route = _line_raw_route(line, drugs_by_id)
    route_group = nhom_duong_dung(raw_route)

    # Bước 1: bỏ qua dòng không áp dụng.
    if line.doi_tuong_thanh_toan in {"tu_tuc", "dich_vu"}:
        return KetQuaDongBHYT(
            chi_tiet_y_lenh_id=line.chi_tiet_y_lenh_id,
            ten_hien_thi=ten_hien_thi,
            nhom=nhom,
            hoat_chat_ids=[],
            nhom_duong_dung=route_group,
            ket_luan="khong_ap_dung",
            nhan_hien_thi=_NHAN_KET_LUAN["khong_ap_dung"],
            tom_tat="Dòng thuốc tự túc hoặc dịch vụ, không thuộc đối tượng chi trả BHYT.",
        )
    if line.loai_san_pham == "tpcn":
        return KetQuaDongBHYT(
            chi_tiet_y_lenh_id=line.chi_tiet_y_lenh_id,
            ten_hien_thi=ten_hien_thi,
            nhom=nhom,
            hoat_chat_ids=[],
            nhom_duong_dung=route_group,
            ket_luan="khong_ap_dung",
            nhan_hien_thi=_NHAN_KET_LUAN["khong_ap_dung"],
            tom_tat=_TOM_TAT_KHONG_PHAI_THUOC,
        )

    # Bước 2: phân giải hoạt chất về mã trục.
    # Với loai_san_pham thuộc {"khac", "dinh_duong"}, chỉ coi là không áp dụng khi bộ phân giải
    # không ra thành phần hoạt chất (xét nghiệm, theo dõi, dinh dưỡng...); dịch truyền như
    # Natri clorid vẫn có thành phần dù bộ phân giải đánh dấu không áp dụng tra tương tác.
    resolved = resolve(ca, line)
    hoat_chat_ids = list(
        dict.fromkeys(tp.hoat_chat_id for tp in resolved.thanh_phan if tp.hoat_chat_id)
    )
    alias: TenGoiKhacBHYT | None = None
    if not hoat_chat_ids:
        # Tên tự do được ưu tiên; chỉ khớp tiền tố trọn từ, không dò giữa câu.
        name = normalize_key(line.ten_tu_do or ten_hien_thi)
        alias = next(
            (
                item
                for item in sorted(ten_goi_khac, key=lambda item: -len(item.ten_goi))
                if re.match(rf"^{re.escape(normalize_key(item.ten_goi))}(?!\w)", name)
            ),
            None,
        )
    if not hoat_chat_ids and alias is None:
        if line.loai_san_pham in {"khac", "dinh_duong"}:
            return KetQuaDongBHYT(
                chi_tiet_y_lenh_id=line.chi_tiet_y_lenh_id,
                ten_hien_thi=ten_hien_thi,
                nhom=nhom,
                hoat_chat_ids=[],
                nhom_duong_dung=route_group,
                ket_luan="khong_ap_dung",
                nhan_hien_thi=_NHAN_KET_LUAN["khong_ap_dung"],
                tom_tat=_TOM_TAT_KHONG_PHAI_THUOC,
            )
        return KetQuaDongBHYT(
            chi_tiet_y_lenh_id=line.chi_tiet_y_lenh_id,
            ten_hien_thi=ten_hien_thi,
            nhom=nhom,
            hoat_chat_ids=[],
            nhom_duong_dung=route_group,
            ket_luan="khong_du_du_lieu",
            nhan_hien_thi=_NHAN_KET_LUAN["khong_du_du_lieu"],
            tom_tat="Chưa xác định được hoạt chất.",
        )
    if hoat_chat_ids and resolved.trang_thai == "mot_phan":
        return KetQuaDongBHYT(
            chi_tiet_y_lenh_id=line.chi_tiet_y_lenh_id,
            ten_hien_thi=ten_hien_thi,
            nhom=nhom,
            hoat_chat_ids=hoat_chat_ids[:20],
            nhom_duong_dung=route_group,
            ket_luan="khong_du_du_lieu",
            nhan_hien_thi=_NHAN_KET_LUAN["khong_du_du_lieu"],
            tom_tat="Chưa xác định đủ toàn bộ thành phần hoạt chất của dòng thuốc.",
        )

    # Bước 3: tìm dòng danh mục khớp tập hoạt chất và nhóm đường dùng.
    if alias is not None and dong_theo_id is not None:
        ingredient_matched = dong_theo_id(alias.dong_ids)
        candidates = [
            row
            for row in ingredient_matched
            if route_group is None or not row.nhom_duong_dung or route_group in row.nhom_duong_dung
        ]
        hoat_chat_ids = list(
            dict.fromkeys(
                item.hoat_chat_id for row in ingredient_matched for item in row.thanh_phan
            )
        )
    else:
        candidates, ingredient_matched = _find_matching_rows(tra_cuu, hoat_chat_ids, route_group)
    alias_notes = (
        [f'Khớp theo tên gọi "{alias.ten_goi.capitalize()}", chờ dược sĩ duyệt.']
        if alias is not None
        else []
    )
    if not candidates:
        if ingredient_matched:
            allowed_routes = _dedup_route_labels(ingredient_matched)
            routes_text = ", ".join(allowed_routes) if allowed_routes else "khác"
            line_route_text = (
                _TEN_NHOM_DUONG_DUNG[route_group] if route_group is not None else "không rõ"
            )
            candidate_ids = [item.dong_id for item in ingredient_matched[:MAX_DONG_UNG_VIEN]]
            tom_tat = _clip(
                f"Hoạt chất có trong danh mục BHYT nhưng chỉ cho đường dùng: {routes_text} "
                f"(dòng thuốc này dùng đường {line_route_text})."
            )
            return KetQuaDongBHYT(
                chi_tiet_y_lenh_id=line.chi_tiet_y_lenh_id,
                ten_hien_thi=ten_hien_thi,
                nhom=nhom,
                hoat_chat_ids=hoat_chat_ids[:20],
                nhom_duong_dung=route_group,
                ket_luan="ngoai_danh_muc",
                nhan_hien_thi=_NHAN_KET_LUAN["ngoai_danh_muc"],
                tom_tat=tom_tat,
                dong_ung_vien=candidate_ids,
                luu_y=alias_notes,
                du_lieu_chua_duyet=alias is not None
                or any(_row_has_unapproved(item) for item in ingredient_matched),
            )
        return KetQuaDongBHYT(
            chi_tiet_y_lenh_id=line.chi_tiet_y_lenh_id,
            ten_hien_thi=ten_hien_thi,
            nhom=nhom,
            hoat_chat_ids=hoat_chat_ids[:20],
            nhom_duong_dung=route_group,
            ket_luan="ngoai_danh_muc",
            nhan_hien_thi=_NHAN_KET_LUAN["ngoai_danh_muc"],
            tom_tat="Không có dòng thuốc phù hợp trong danh mục BHYT hiện hành.",
            luu_y=alias_notes,
            du_lieu_chua_duyet=alias is not None,
        )

    if len(candidates) > 1:
        # Bước 3a: thu hẹp theo dạng dùng "truyền" nếu chắc chắn chỉ có một ứng viên.
        if raw_route and "truyen" in normalize_key(raw_route):
            truyen_matches = [
                item for item in candidates if "truyen" in normalize_key(item.duong_dung_van_ban)
            ]
            if len(truyen_matches) == 1:
                candidates = truyen_matches

    if len(candidates) > 1:
        candidate_ids = [item.dong_id for item in candidates[:MAX_DONG_UNG_VIEN]]
        # Bước 3b: chấm từng ứng viên (trần MAX_DONG_UNG_VIEN); chỉ gộp khi mọi ứng viên
        # cùng kết luận và cùng các trường tỷ lệ.
        if len(candidates) <= MAX_DONG_UNG_VIEN:
            first = _evaluate_candidate_row(
                ca,
                nhom,
                line,
                candidates[0],
                ten_goi=alias.ten_goi if alias is not None else None,
                ten_hien_thi=ten_hien_thi,
                route_group=route_group,
                resolved=resolved,
                hoat_chat_ids=hoat_chat_ids,
                co_so=co_so,
                drugs_by_id=drugs_by_id,
                ingredients_by_id=ingredients_by_id,
            )
            first_key = _candidate_outcome_key(first)
            all_same = True
            any_unapproved = first.du_lieu_chua_duyet
            for item in candidates[1:]:
                item_res = _evaluate_candidate_row(
                    ca,
                    nhom,
                    line,
                    item,
                    ten_goi=alias.ten_goi if alias is not None else None,
                    ten_hien_thi=ten_hien_thi,
                    route_group=route_group,
                    resolved=resolved,
                    hoat_chat_ids=hoat_chat_ids,
                    co_so=co_so,
                    drugs_by_id=drugs_by_id,
                    ingredients_by_id=ingredients_by_id,
                )
                if _candidate_outcome_key(item_res) != first_key:
                    all_same = False
                    break
                any_unapproved = any_unapproved or item_res.du_lieu_chua_duyet
            if all_same:
                merged_note = f"Khớp {len(candidates)} dòng danh mục cho cùng kết quả."
                return first.model_copy(
                    update={
                        "dong_ung_vien": candidate_ids,
                        "luu_y": _dedup_strings([*first.luu_y, merged_note]),
                        "du_lieu_chua_duyet": any_unapproved,
                    }
                )

        return KetQuaDongBHYT(
            chi_tiet_y_lenh_id=line.chi_tiet_y_lenh_id,
            ten_hien_thi=ten_hien_thi,
            nhom=nhom,
            hoat_chat_ids=hoat_chat_ids[:20],
            nhom_duong_dung=route_group,
            ket_luan="khong_du_du_lieu",
            nhan_hien_thi=_NHAN_KET_LUAN["khong_du_du_lieu"],
            tom_tat=_clip(
                f"Khớp {len(candidates)} dòng danh mục BHYT, cần dược sĩ chọn dòng áp dụng."
            ),
            dong_ung_vien=candidate_ids,
            luu_y=alias_notes,
            du_lieu_chua_duyet=alias is not None
            or any(_row_has_unapproved(item) for item in candidates),
        )

    return _evaluate_candidate_row(
        ca,
        nhom,
        line,
        candidates[0],
        ten_goi=alias.ten_goi if alias is not None else None,
        ten_hien_thi=ten_hien_thi,
        route_group=route_group,
        resolved=resolved,
        hoat_chat_ids=hoat_chat_ids,
        co_so=co_so,
        drugs_by_id=drugs_by_id,
        ingredients_by_id=ingredients_by_id,
    )


def evaluate_case(
    ca: CaBenh,
    resolve: Callable[[CaBenh, ChiTietYLenh], KetQuaPhanGiai],
    store: BhytStore,
    co_so: CoSoBHYT,
) -> KetQuaBHYTCa:
    """Chấm điều kiện BHYT cho mọi dòng chờ duyệt và đang dùng của ca bệnh (tối đa 60 dòng)."""
    van_ban = store.van_ban().dang_dung
    co_so_note = (
        "Cơ sở giả lập cho MVP, không phải cơ sở thật"
        if co_so.la_gia_lap
        else "Cấu hình cơ sở áp dụng cho đối chiếu BHYT"
    )
    co_so_tom_tat = CoSoTomTat(
        ten_hien_thi=_clip(co_so.ten_hien_thi),
        hang=co_so.hang,
        ma_hang_danh_muc=co_so.ma_hang_danh_muc,
        loai_benh_vien=co_so.loai_benh_vien,
        ghi_chu=co_so_note,
    )

    tagged_lines: list[tuple[NhomDongBHYT, ChiTietYLenh]] = [
        *[("cho_duyet", item) for item in ca.y_lenh_cho_duyet.chi_tiet],
        *[("dang_dung", item) for item in ca.thuoc_dang_dung],
    ]
    bi_cat = len(tagged_lines) > MAX_DONG_CA_BHYT
    selected = tagged_lines[:MAX_DONG_CA_BHYT]

    drugs_by_id = {drug.thuoc_id: drug for drug in ca.danh_muc_thuoc}
    ingredients_by_id = {hc.hoat_chat_id: hc for hc in ca.danh_muc_hoat_chat}
    lookup_cache: dict[str, TraCuuBHYT | None] = {}

    def _cached_tra_cuu(hoat_chat_id: str) -> TraCuuBHYT:
        if hoat_chat_id in lookup_cache:
            cached = lookup_cache[hoat_chat_id]
            if cached is None:
                raise HoatChatKhongTonTaiError(hoat_chat_id)
            return cached
        try:
            result = store.tra_cuu(hoat_chat_id)
        except HoatChatKhongTonTaiError:
            lookup_cache[hoat_chat_id] = None
            raise
        lookup_cache[hoat_chat_id] = result
        return result

    results = [
        _evaluate_line(
            ca,
            nhom,
            line,
            resolve=resolve,
            tra_cuu=_cached_tra_cuu,
            co_so=co_so,
            drugs_by_id=drugs_by_id,
            ingredients_by_id=ingredients_by_id,
            ten_goi_khac=getattr(store, "ten_goi_khac", ()),
            dong_theo_id=getattr(store, "dong_theo_id", None),
        )
        for nhom, line in selected
    ]

    return KetQuaBHYTCa(
        ca_id=ca.ca_id,
        co_so=co_so_tom_tat,
        van_ban=van_ban,
        dong=results,
        bi_cat=bi_cat,
        mien_tru=MIEN_TRU_BHYT_CA,
    )
