"""Kiểm định 10 hồ sơ nặng pilot: schema, chất lượng lâm sàng, DB batch và chạy thử pipeline.

Chạy: uv run python tools/kiem_pilot_10_ca.py [PILOT-01 ...]
Chỉ đọc, không sửa dữ liệu. Mã thoát 1 nếu có lỗi.
"""

from __future__ import annotations

import json
import re
import sys
from datetime import date, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.db.mapping import ADMINISTRATIVE_COLUMNS, TABLES  # noqa: E402
from app.db.sources import Batch, add_encounter, add_gold, read_json  # noqa: E402
from app.domain.models import CaBenh, DapAn  # noqa: E402
from app.kb.names import normalize_key  # noqa: E402
from app.kb.resolver.resolver import DrugResolver  # noqa: E402
from app.pipeline import run_case  # noqa: E402
from app.rules.renal_dose import load_renal_rules  # noqa: E402
from tools.kiem_ho_so_gia_lap import DOT_KEYS, LOAI_YL, TOP_KEYS, TRANG_THAI_YL, VAI_TRO, YL_KEYS  # noqa: E402
from tools.kiem_phieu_dieu_tri import KEYS as PDT_KEYS  # noqa: E402
from tools.kiem_phieu_dieu_tri import NUMBER as PDT_NUMBER_RE  # noqa: E402
from tools.kiem_phieu_dieu_tri import ROLES as PDT_ROLES  # noqa: E402
from tools.kiem_phieu_dieu_tri import TEXT as PDT_TEXT_FIELDS  # noqa: E402
from tools.kiem_y_lenh_gia_lap import kiem as kiem_y_lenh  # noqa: E402

PILOT_MOCK_DIR = ROOT / "data" / "mock" / "pilot_10_ca_nang"
PILOT_GOLD_DIR = ROOT / "data" / "gold" / "pilot_10_ca_nang"
KB_HOAT_CHAT_PATH = ROOT / "data" / "kb" / "hoat_chat.json"
RENAL_RULES_PATH = ROOT / "data" / "kb" / "quy_tac_lieu_than.json"

_BANNED_CHO_DUYET_RE = re.compile(r"chờ\s+duyệt", re.IGNORECASE)
_NON_MED_KEYWORDS_RE = re.compile(
    r"(?i)\b(điện\s*tâm\s*đồ|ecg|xét\s*nghiệm|công\s*thức\s*máu|thở\s*oxy|spo2|siêu\s*âm|chụp\s*x[\s-]*quang)\b"
)


def _dt(value: object) -> datetime | None:
    try:
        parsed = datetime.fromisoformat(str(value))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else None


def _build_cabenh_view(data: dict[str, Any]) -> CaBenh:
    """Dựng khung nhìn CaBenh cho đợt điều trị cuối và y lệnh trọng tâm."""
    last = data["dot_dieu_tri"][-1]
    focus = next(y for y in last["y_lenh"] if y["trang_thai"] == "cho_duyet")
    active = [
        line
        for y in last["y_lenh"]
        if y is not focus
        for line in y["chi_tiet"]
        if line["trang_thai_dong"] == "active"
    ]
    dien_bien = [
        {
            k: v
            for k, v in d.items()
            if k in {"dien_bien_id", "loai_ho_so", "noi_dung", "thoi_diem_ghi"}
        }
        for d in last["dien_bien"]
    ]
    view = {
        "ca_id": data["ho_so_id"],
        "mo_ta_ngan": last["tom_tat"] or "hồ sơ nặng pilot",
        "nguoi_benh": data["nguoi_benh"],
        "tinh_trang_di_ung": data["tinh_trang_di_ung"],
        "di_ung": data["di_ung"],
        "dot_dieu_tri": {
            "dot_dieu_tri_id": last["dot_dieu_tri_id"],
            "khoa_dieu_tri": last["khoa_dieu_tri"],
            "loai_dieu_tri": last["loai_dieu_tri"],
            "thoi_diem_bat_dau": last["thoi_diem_bat_dau"],
        },
        "chan_doan": last["chan_doan"],
        "co_dia": last["co_dia"],
        "sinh_hieu": last["sinh_hieu"],
        "xet_nghiem": last["xet_nghiem"],
        "vi_sinh": last["vi_sinh"],
        "dien_bien": dien_bien,
        "thuoc_dang_dung": active,
        "y_lenh_cho_duyet": {
            "y_lenh_id": focus["y_lenh_id"],
            "khoa_ke_don": focus["khoa_ke_don"],
            "luong_duyet": focus["luong_duyet"],
            "muc_uu_tien": focus["muc_uu_tien"],
            "thoi_diem_ke": focus["thoi_diem_ke"],
            "chi_tiet": focus["chi_tiet"],
        },
        "danh_muc_thuoc": data["danh_muc_thuoc"],
        "danh_muc_hoat_chat": data["danh_muc_hoat_chat"],
    }
    return CaBenh.model_validate(view)


def _build_local_resolver(cases: list[dict[str, Any]]) -> DrugResolver:
    """Dựng DrugResolver trong bộ nhớ từ data/kb/hoat_chat.json và danh mục của các ca."""
    kb_items = read_json(KB_HOAT_CHAT_PATH)["hoat_chat"]
    axis_map: dict[str, tuple[str, str, str | None, str, str, str | None]] = {}
    synonym_set: set[tuple[str, str, str]] = set()
    case_codes: dict[str, str] = {}

    for item in kb_items:
        hid = item["hoat_chat_id"]
        inn = item.get("ten_inn") or hid
        viet = item.get("ten_viet")
        axis_map[hid] = (hid, inn, viet, "[]", "thuoc", None)
        for name in (hid, inn, viet, *(item.get("dong_nghia") or [])):
            if name:
                key = normalize_key(str(name))
                if key:
                    synonym_set.add((key, hid, "thuoc"))
        case_codes[f"HC-{hid.upper()}"] = hid

    for case in cases:
        for row in case.get("danh_muc_hoat_chat", []):
            ma_ca = str(row["hoat_chat_id"])
            norm_id = ma_ca.removeprefix("HC-").lower()
            case_codes[ma_ca] = norm_id
            if norm_id not in axis_map:
                inn = row.get("ten_quoc_te") or row.get("ten_hoat_chat") or norm_id
                viet = row.get("ten_hoat_chat")
                atc = [row["ma_atc"]] if row.get("ma_atc") else []
                axis_map[norm_id] = (norm_id, str(inn), viet, json.dumps(atc), "thuoc", None)
            for name in (norm_id, row.get("ten_quoc_te"), row.get("ten_hoat_chat")):
                if name:
                    key = normalize_key(str(name))
                    if key:
                        synonym_set.add((key, norm_id, "thuoc"))

    return DrugResolver._build(
        axis_map.values(),
        sorted(synonym_set),
        case_codes.items(),
        [],
        [],
    )


def _check_admin_and_management(data: dict[str, Any]) -> list[str]:
    """Kiểm thông tin hành chính giả lập và quản lý đợt (không trùng tên người báo tin)."""
    errs: list[str] = []
    admin = data.get("hanh_chinh")
    if not isinstance(admin, dict):
        return ["thiếu hanh_chinh"]
    missing_admin = set(ADMINISTRATIVE_COLUMNS["nghiep_vu.nguoi_benh"]) - set(admin)
    if missing_admin:
        errs.append(f"thiếu trường hanh_chinh: {sorted(missing_admin)}")
    contact = admin.get("nguoi_bao_tin")
    if isinstance(contact, dict):
        if contact.get("ho_ten") and contact.get("ho_ten") == admin.get("ho_ten"):
            errs.append("nguoi_bao_tin.ho_ten trùng hanh_chinh.ho_ten")
    for idx, dot in enumerate(data.get("dot_dieu_tri", []), start=1):
        mgmt = dot.get("quan_ly")
        if not isinstance(mgmt, dict):
            errs.append(f"đợt {idx}: thiếu quan_ly")
            continue
        missing_mgmt = set(ADMINISTRATIVE_COLUMNS["nghiep_vu.dot_dieu_tri"]) - set(mgmt)
        if missing_mgmt:
            errs.append(f"đợt {idx} thiếu quan_ly: {sorted(missing_mgmt)}")
        if mgmt.get("bac_si_dieu_tri") != "Bác sĩ điều trị":
            errs.append(f"đợt {idx}: quan_ly.bac_si_dieu_tri chỉ ghi vai trò 'Bác sĩ điều trị'")
    return errs


def _check_phieu_dieu_tri(
    ho_so_id: str,
    dot: dict[str, Any],
    seen_pdt_ids: set[str],
) -> list[str]:
    """Kiểm phiếu điều trị theo chuẩn loại điều trị và dữ liệu lâm sàng thực tế."""
    errs: list[str] = []
    forms = dot.get("phieu_dieu_tri")
    if not isinstance(forms, list):
        return [f"đợt {dot['thu_tu']}: thiếu danh sách phieu_dieu_tri"]

    if dot["loai_dieu_tri"] == "ngoai_tru":
        if forms:
            errs.append(f"đợt {dot['thu_tu']} ngoại trú nhưng phieu_dieu_tri không rỗng")
        return errs

    start = _dt(dot["thoi_diem_bat_dau"])
    orders = dot["y_lenh"]
    if start is None or not orders:
        return errs
    end_candidates = [_dt(y["thoi_diem_ke"]) for y in orders]
    end = _dt(dot.get("thoi_diem_ket_thuc")) or max(t for t in end_candidates if t is not None)
    days = dot.get("so_ngay_dieu_tri") or max(1, (end.date() - start.date()).days + 1)

    lookup = {y["y_lenh_id"]: y for y in orders}
    clinical = json.dumps(
        [dot["sinh_hieu"], dot["xet_nghiem"], dot["vi_sinh"]],
        ensure_ascii=False,
    ).lower()
    available_numbers = [float(x) for x in re.findall(r"(?<![\w-])\d+(?:\.\d+)?", clinical)]

    numbers: list[int] = []
    previous: datetime | None = None
    seen_text: set[tuple[str, ...]] = set()
    for form in forms:
        if not isinstance(form, dict) or set(form) != PDT_KEYS:
            errs.append(f"đợt {dot['thu_tu']}: phiếu thiếu hoặc thừa khóa")
            continue
        ident = form["phieu_dieu_tri_id"]
        n = form["ngay_dieu_tri"]
        expected_id = f"PDT-{ho_so_id}-{dot['thu_tu']}-{n:02d}"
        if type(n) is not int or not 1 <= n <= days:
            errs.append(f"{ident}: ngay_dieu_tri {n} ngoài 1..{days}")
            continue
        if ident != expected_id or ident in seen_pdt_ids:
            errs.append(f"{ident}: ID phiếu sai chuẩn ({expected_id}) hoặc trùng")
        seen_pdt_ids.add(ident)
        numbers.append(n)

        ts = _dt(form["thoi_diem_lap"])
        if (
            ts is None
            or not start <= ts <= end
            or ((ts.date() - start.date()).days + 1) != n
            or (previous is not None and ts <= previous)
        ):
            errs.append(f"{ident}: thoi_diem_lap không hợp lệ")
        previous = ts

        if form["vai_tro_nguoi_lap"] not in PDT_ROLES:
            errs.append(f"{ident}: vai_tro_nguoi_lap sai")

        for field in PDT_TEXT_FIELDS:
            if not isinstance(form[field], str) or not form[field].strip():
                errs.append(f"{ident}: trường {field} rỗng")
            elif _BANNED_CHO_DUYET_RE.search(form[field]):
                errs.append(f"{ident}: chứa cụm cấm 'chờ duyệt' trong {field}")

        content = tuple(str(form[k]) for k in PDT_TEXT_FIELDS)
        total_len = sum(map(len, content))
        if not 450 <= total_len <= 1300:
            errs.append(f"{ident}: tổng độ dài văn bản {total_len} ngoài 450–1300")
        if content in seen_text:
            errs.append(f"{ident}: trùng nguyên văn trong đợt")
        seen_text.add(content)

        for match in PDT_NUMBER_RE.finditer(" ".join(content)):
            for value in re.findall(r"\d+(?:[.,]\d+)?", match.group(2)):
                num = float(value.replace(",", "."))
                if num not in available_numbers:
                    errs.append(
                        f"{ident}: số liệu '{match.group()}' không khớp sinh_hieu/xet_nghiem"
                    )

        for oid in form["y_lenh_trong_ngay"]:
            order = lookup.get(oid)
            if order is None or ts is None:
                errs.append(f"{ident}: y_lenh_trong_ngay tham chiếu sai {oid}")
                continue
            current_day: date = ts.date()
            ke_dt = _dt(order["thoi_diem_ke"])
            ngung_dt = _dt(order.get("thoi_diem_ngung")) if order.get("thoi_diem_ngung") else None
            if (
                ke_dt is None
                or ke_dt.date() > current_day
                or (ngung_dt is not None and ngung_dt.date() < current_day)
                or (order["trang_thai"] == "cho_duyet" and ke_dt.date() != current_day)
            ):
                errs.append(f"{ident}: y lệnh {oid} không hiệu lực trong ngày {current_day}")

        if form["che_do_cham_soc"] not in {"cấp 1", "cấp 2", "cấp 3"}:
            errs.append(f"{ident}: che_do_cham_soc '{form['che_do_cham_soc']}' sai")
        if not form["che_do_an"].strip() or not 1 <= len(form["theo_doi"]) <= 4:
            errs.append(f"{ident}: che_do_an hoặc theo_doi không hợp lệ")

    if numbers != sorted(set(numbers)) or len(numbers) != min(days, 10):
        errs.append(f"đợt {dot['thu_tu']}: thiếu hoặc sai thứ tự ngày phiếu ({numbers})")
    required_days = {1, days}
    required_days.update(
        (_dt(y["thoi_diem_ngung"]).date() - start.date()).days + 1
        for y in orders
        if y.get("thoi_diem_ngung") and _dt(y["thoi_diem_ngung"]) is not None
    )
    required_days.update(
        (_dt(y["thoi_diem_ke"]).date() - start.date()).days + 1
        for y in orders
        if y.get("thay_the_y_lenh_id") and _dt(y["thoi_diem_ke"]) is not None
    )
    if not required_days.issubset(numbers):
        errs.append(
            f"đợt {dot['thu_tu']}: thiếu phiếu cho ngày {sorted(required_days - set(numbers))}"
        )
    return errs


def check_one_case(
    ho_so_id: str,
    scenario: dict[str, Any],
    seen_pdt_ids: set[str],
) -> tuple[list[str], dict[str, Any] | None]:
    """Kiểm đầy đủ 1 hồ sơ pilot và file đáp án tương ứng."""
    errs: list[str] = []
    mock_path = PILOT_MOCK_DIR / f"{ho_so_id}.json"
    gold_path = PILOT_GOLD_DIR / f"{ho_so_id}.json"
    if not mock_path.exists():
        return [f"thiếu tệp {mock_path}"], None
    if not gold_path.exists():
        errs.append(f"thiếu tệp đáp án {gold_path}")

    data = read_json(mock_path)
    missing_top = TOP_KEYS - set(data)
    extra_top = set(data) - TOP_KEYS
    if missing_top or extra_top:
        return [f"lệch khóa cấp 1: thiếu={sorted(missing_top)}, thừa={sorted(extra_top)}"], None

    if data["ho_so_id"] != ho_so_id or data["la_gia_lap"] is not True:
        errs.append("ho_so_id sai hoặc la_gia_lap != true")

    nb = data["nguoi_benh"]
    if nb.get("tuoi") != scenario["tuoi"] or nb.get("gioi_tinh") != scenario["gioi"]:
        errs.append(f"tuổi/giới lệch kịch bản: {nb}")

    dots = data["dot_dieu_tri"]
    if len(dots) != scenario["so_dot"]:
        errs.append(f"số đợt {len(dots)} khác kịch bản {scenario['so_dot']}")
    if dots and dots[-1]["loai_dieu_tri"] != scenario["loai"]:
        errs.append(f"loại điều trị đợt cuối {dots[-1]['loai_dieu_tri']} != {scenario['loai']}")

    trang_thai_du = data["tinh_trang_di_ung"].get("trang_thai")
    if (trang_thai_du == "co_di_ung") != bool(data["di_ung"]):
        errs.append("tinh_trang_di_ung và danh sách di_ung không nhất quán")

    errs.extend(_check_admin_and_management(data))

    hc_ids = {h["hoat_chat_id"] for h in data["danh_muc_hoat_chat"]}
    thuoc_ids = {t["thuoc_id"] for t in data["danh_muc_thuoc"]}
    for t in data["danh_muc_thuoc"]:
        for tp in t.get("thanh_phan", []):
            if tp["hoat_chat_id"] not in hc_ids:
                errs.append(f"thuốc {t['thuoc_id']} trỏ thiếu hoạt chất {tp['hoat_chat_id']}")

    focus_ids: list[str] = []
    all_order_ids: set[str] = set()
    for idx, dot in enumerate(dots, start=1):
        if set(dot) - DOT_KEYS - {"phieu_dieu_tri"} or DOT_KEYS - set(dot):
            errs.append(f"đợt {idx}: lệch khóa cấu trúc")
            continue
        if dot["thu_tu"] != idx:
            errs.append(f"đợt {idx}: thu_tu sai ({dot['thu_tu']})")
        dot_start = _dt(dot["thoi_diem_bat_dau"])
        if dot_start is None:
            errs.append(f"đợt {idx}: thoi_diem_bat_dau sai định dạng ISO có múi giờ")
        for xn in dot["xet_nghiem"]:
            xn_dt = _dt(xn.get("thoi_diem_ket_qua"))
            if xn_dt is None:
                errs.append(f"đợt {idx}: {xn.get('xet_nghiem_id')} thiếu múi giờ")
            elif dot_start is not None and xn_dt < dot_start:
                errs.append(f"đợt {idx}: xét nghiệm {xn['xet_nghiem_id']} có giờ trước khi vào đợt")
        for db in dot["dien_bien"]:
            if _BANNED_CHO_DUYET_RE.search(str(db.get("noi_dung", ""))):
                errs.append(f"đợt {idx}: {db['dien_bien_id']} chứa 'chờ duyệt'")
        for yl in dot["y_lenh"]:
            if set(yl) != YL_KEYS:
                errs.append(f"y lệnh {yl.get('y_lenh_id')}: khóa lệch {set(yl) ^ YL_KEYS}")
                continue
            if yl["y_lenh_id"] in all_order_ids:
                errs.append(f"trùng y_lenh_id {yl['y_lenh_id']}")
            all_order_ids.add(yl["y_lenh_id"])
            if yl["trang_thai"] not in TRANG_THAI_YL or yl["loai"] not in LOAI_YL:
                errs.append(f"{yl['y_lenh_id']}: trang_thai hoặc loai sai")
            if yl["vai_tro_nguoi_ke"] not in VAI_TRO:
                errs.append(f"{yl['y_lenh_id']}: vai_tro_nguoi_ke sai")
            if yl["trang_thai"] == "cho_duyet":
                focus_ids.append(yl["y_lenh_id"])
            for line in yl["chi_tiet"]:
                tid = line.get("thuoc_id")
                if tid is not None and tid not in thuoc_ids:
                    errs.append(f"{line['chi_tiet_y_lenh_id']}: {tid} ngoài danh_muc_thuoc")
                label = f"{line.get('ten_tu_do') or ''} {line.get('cach_dung') or ''}"
                if _NON_MED_KEYWORDS_RE.search(label) and line.get("loai_san_pham") == "thuoc":
                    errs.append(
                        f"{line['chi_tiet_y_lenh_id']}: nghi nhét ECG/XN/Oxy vào y_lenh thuốc"
                    )
        errs.extend(_check_phieu_dieu_tri(ho_so_id, dot, seen_pdt_ids))

    if len(focus_ids) != 1 or focus_ids[0] != data["y_lenh_trong_tam"]:
        errs.append(f"phải có đúng 1 y_lenh cho_duyet trùng y_lenh_trong_tam ({focus_ids})")
    elif dots:
        last_ids = {y["y_lenh_id"] for y in dots[-1]["y_lenh"]}
        if data["y_lenh_trong_tam"] not in last_ids:
            errs.append("y_lenh_trong_tam không nằm trong đợt cuối")

    # Kiểm độ dày thuốc ở đợt cuối (đang active hoặc chờ duyệt)
    if dots:
        active_pending_keys: set[str] = set()
        for yl in dots[-1]["y_lenh"]:
            if yl["trang_thai"] not in {"cho_duyet", "dang_thuc_hien", "da_duyet"}:
                continue
            for line in yl["chi_tiet"]:
                if line["trang_thai_dong"] in {"active", "pending"}:
                    key = (
                        line.get("thuoc_id") or line.get("ten_tu_do") or line["chi_tiet_y_lenh_id"]
                    )
                    active_pending_keys.add(str(key))
        min_drugs = int(scenario.get("so_thuoc_toi_thieu", 6))
        if len(active_pending_keys) < min_drugs:
            errs.append(
                f"đợt cuối chỉ có {len(active_pending_keys)} thuốc/sản phẩm, cần >= {min_drugs}"
            )

    # Kiểm qua kiem_y_lenh_gia_lap (PILOT-04 được phép có đúng 1 lỗi lịch dùng BN03 cố ý)
    yl_errors, yl_warnings = kiem_y_lenh(mock_path)
    for err in yl_errors:
        if ho_so_id == "PILOT-04" and "lịch dùng không đều theo khoảng cách" in err:
            continue
        errs.append(f"kiem_y_lenh: {err}")
    for warn in yl_warnings:
        if "thiếu số lần mỗi ngày" in warn or "thiếu cách dùng" in warn:
            errs.append(f"kiem_y_lenh_canh_bao: {warn}")

    # Nạp thử Pydantic CaBenh
    try:
        _build_cabenh_view(data)
    except Exception as exc:  # noqa: BLE001
        errs.append(f"CaBenh lỗi: {exc}")

    # Kiểm đáp án vàng
    if gold_path.exists():
        try:
            gold = DapAn.model_validate(read_json(gold_path))
        except Exception as exc:  # noqa: BLE001
            errs.append(f"DapAn lỗi: {exc}")
        else:
            if gold.ca_id != ho_so_id:
                errs.append(f"DapAn.ca_id {gold.ca_id} != {ho_so_id}")
            if gold.van_ban_bat_thuong:
                errs.append("DapAn.van_ban_bat_thuong phải là false (không Prompt Injection)")
            expected = scenario["dap_an"]
            verdicts = {f.ket_luan for f in gold.phat_hien_ky_vong}
            if expected == "dat" and gold.phat_hien_ky_vong:
                errs.append("ca 'dat' phải có phat_hien_ky_vong rỗng")
            if expected != "dat" and expected not in verdicts:
                errs.append(f"đáp án cần chứa '{expected}', hiện có {verdicts}")
            if dots and focus_ids:
                focus_order = next(y for y in dots[-1]["y_lenh"] if y["y_lenh_id"] == focus_ids[0])
                focus_line_ids = {c["chi_tiet_y_lenh_id"] for c in focus_order["chi_tiet"]}
                for f in gold.phat_hien_ky_vong:
                    if not set(f.chi_tiet_y_lenh_id) <= focus_line_ids:
                        errs.append(f"đáp án trỏ ID ngoài y lệnh trọng tâm: {f.chi_tiet_y_lenh_id}")

    return errs, data


def _check_global_batch(cases: list[tuple[Path, dict[str, Any]]]) -> list[str]:
    """Kiểm nạp chung toàn bộ các ca vào Batch của DB để chắc chắn không trùng/mồ côi khóa."""
    errs: list[str] = []
    batch = Batch(tuple(name for name in TABLES if name.startswith("nghiep_vu.")))
    seen_hoat_chat: set[str] = set()
    drug_sigs: dict[str, tuple[Any, ...]] = {}

    for path, case in cases:
        src = path.relative_to(ROOT).as_posix()
        for hc in case.get("danh_muc_hoat_chat", []):
            hid = hc["hoat_chat_id"].removeprefix("HC-").lower()
            if hid not in seen_hoat_chat:
                batch.add("tri_thuc.hoat_chat", {**hc, "hoat_chat_id": hid}, src)
                seen_hoat_chat.add(hid)
        patient = case["nguoi_benh"]
        pid = patient["nguoi_benh_id"]
        batch.add(
            "nghiep_vu.nguoi_benh",
            {
                **patient,
                **case.get("hanh_chinh", {}),
                "tinh_trang_di_ung": case["tinh_trang_di_ung"],
            },
            src,
        )
        for du in case.get("di_ung", []):
            batch.add("nghiep_vu.di_ung", {**du, "nguoi_benh_id": pid}, src)
        for drug in case.get("danh_muc_thuoc", []):
            tid = drug["thuoc_id"]
            comps = sorted(
                (
                    tp["hoat_chat_id"].removeprefix("HC-").lower(),
                    tp.get("ham_luong_thanh_phan"),
                    tp.get("don_vi"),
                )
                for tp in drug.get("thanh_phan", [])
            )
            sig = (drug.get("ten_thuoc"), drug.get("ham_luong"), tuple(comps))
            if tid in drug_sigs:
                if drug_sigs[tid] != sig:
                    errs.append(f"trùng thuoc_id '{tid}' khác thành phần tại {path.name}")
            else:
                drug_sigs[tid] = sig
                batch.add("nghiep_vu.thuoc", drug, src)
                for tp in drug.get("thanh_phan", []):
                    batch.add(
                        "nghiep_vu.thuoc_hoat_chat",
                        {
                            **tp,
                            "hoat_chat_id": tp["hoat_chat_id"].removeprefix("HC-").lower(),
                            "thuoc_id": tid,
                        },
                        src,
                    )
        focus_id = case["y_lenh_trong_tam"]
        summary = (case["dot_dieu_tri"][-1].get("tom_tat") or "")[:200]
        for dot in case["dot_dieu_tri"]:
            enc = {
                **dot,
                "y_lenh": [
                    {
                        **yl,
                        "ca_id": case["ho_so_id"] if yl["y_lenh_id"] == focus_id else None,
                        "mo_ta_ngan": summary if yl["y_lenh_id"] == focus_id else None,
                    }
                    for yl in dot["y_lenh"]
                ],
            }
            add_encounter(batch, enc, pid, src, new_format=True)
        add_gold(batch, path, ROOT, focus_id)

    for rej in batch.rejected:
        errs.append(f"DB batch reject [{rej.bang}] {rej.nguon_tep}: {rej.ly_do}")
    for orphan in batch.orphans():
        errs.append(f"DB batch orphan: {orphan}")
    return errs


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    scenarios = read_json(PILOT_MOCK_DIR / "_kich_ban.json")["kich_ban"]
    by_id = {s["id"]: s for s in scenarios}
    targets = sys.argv[1:] or sorted(by_id)

    seen_pdt_ids: set[str] = set()
    loaded_cases: list[tuple[Path, dict[str, Any]]] = []
    bad = 0

    for pid in targets:
        if pid not in by_id:
            print(f"[LỖI] Không có kịch bản {pid} trong _kich_ban.json")
            bad += 1
            continue
        errs, data = check_one_case(pid, by_id[pid], seen_pdt_ids)
        if data is not None:
            loaded_cases.append((PILOT_MOCK_DIR / f"{pid}.json", data))
        if errs:
            bad += 1
            print(f"[LỖI] {pid}")
            for e in errs:
                print(f"   - {e}")
        else:
            print(f"[ĐẠT] {pid}")

    if loaded_cases:
        batch_errs = _check_global_batch([pair for pair in loaded_cases])
        if batch_errs:
            bad += 1
            print("[LỖI] Kiểm tra nạp DB Batch:")
            for e in batch_errs:
                print(f"   - {e}")

        resolver = _build_local_resolver([case for _, case in loaded_cases])
        renal_rules = load_renal_rules(RENAL_RULES_PATH)
        print("\n=== KẾT QUẢ CHẠY THỬ PIPELINE (app.pipeline.run_case) ===")
        for path, case in loaded_cases:
            try:
                ca_obj = _build_cabenh_view(case)
                kq = run_case(ca_obj, renal_rules, resolver, interactions=None)
            except Exception as exc:  # noqa: BLE001
                bad += 1
                print(f"[LỖI PIPELINE] {path.stem}: {exc}")
                continue
            metrics = ", ".join(
                f"{m.cong_thuc}={m.ket_qua:.1f}"
                if m.ket_qua is not None
                else f"{m.cong_thuc}=thiếu"
                for m in kq.chi_so
            )
            print(f"- {path.stem}: {metrics} | {len(kq.phat_hien)} phát hiện:")
            for ph in kq.phat_hien:
                print(f"    * [Y{ph.yeu_to}][{ph.ket_luan}/{ph.muc_do}] {ph.ma_luat}: {ph.mo_ta}")

    print(f"\nTổng {len(targets)} ca pilot kiểm tra, {bad} ca/nhóm lỗi")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
