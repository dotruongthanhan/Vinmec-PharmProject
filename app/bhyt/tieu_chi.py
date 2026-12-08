"""Đọc, kiểm định dạng nghiêm ngặt các tệp YAML tiêu chí BHYT và gộp vào dòng danh mục."""

from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml
from pydantic import ValidationError

from app.bhyt.models import (
    MAX_CON_MOI_NUT,
    MAX_DO_SAU_CAY_BHYT,
    BanGhiDanhMucBHYT,
    TieuChi,
)

VALID_HANG_CO_SO: frozenset[str] = frozenset({"DB_I", "II", "III_IV", "PK_TRAM"})
_ALLOWED_ENTRY_KEYS: frozenset[str] = frozenset(
    {
        "dong_id",
        "ten_hoat_chat_van_ban",
        "ty_le_mac_dinh",
        "bieu_thuc_dieu_kien",
        "tieu_chi",
        "ghi_chu_nguoi_duyet",
    }
)
_META_NODE_KEYS: frozenset[str] = frozenset({"ty_le", "noi_dung"})
_ALLOWED_SCOPE_KEYS: frozenset[str] = frozenset({"hang", "loai_benh_vien"})


class TieuChiError(ValueError):
    """Lỗi định dạng, cây điều kiện hoặc không khớp nguyên văn trong tệp tiêu chí BHYT."""


@dataclass(frozen=True)
class MucTieuChi:
    """Một mục tiêu chí tương ứng với một `dong_id` đọc từ `phan_*.yaml`."""

    dong_id: str
    ten_hoat_chat_van_ban: str
    ty_le_mac_dinh: int | None
    bieu_thuc_dieu_kien: dict[str, Any] | None
    tieu_chi: tuple[TieuChi, ...]
    ghi_chu_nguoi_duyet: str
    nguon_tep: str


def _is_strict_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _format_error(file_name: str, dong_id: str | None, detail: str) -> str:
    prefix = f"{file_name} [{dong_id}]" if dong_id else file_name
    return f"{prefix}: {detail}"


def _validate_scope(
    scope: object,
    *,
    field_name: str,
    file_name: str,
    dong_id: str,
) -> None:
    if not isinstance(scope, Mapping) or not scope:
        raise TieuChiError(
            _format_error(file_name, dong_id, f"{field_name} phải là ánh xạ không rỗng")
        )
    unknown = set(scope) - _ALLOWED_SCOPE_KEYS
    if unknown:
        keys = ", ".join(sorted(str(key) for key in unknown))
        raise TieuChiError(
            _format_error(file_name, dong_id, f"{field_name} chứa khoá không hợp lệ: {keys}")
        )
    has_constraint = False
    if "hang" in scope:
        hang_val = scope["hang"]
        if not isinstance(hang_val, list) or not all(
            isinstance(item, str) and item in VALID_HANG_CO_SO for item in hang_val
        ):
            valid_ranks = sorted(VALID_HANG_CO_SO)
            detail = f"{field_name}.hang phải là danh sách mã hạng hợp lệ ({valid_ranks})"
            raise TieuChiError(_format_error(file_name, dong_id, detail))
        if hang_val:
            has_constraint = True
    if "loai_benh_vien" in scope:
        types_val = scope["loai_benh_vien"]
        if not isinstance(types_val, list) or not all(
            isinstance(item, str) and item.strip() for item in types_val
        ):
            raise TieuChiError(
                _format_error(
                    file_name,
                    dong_id,
                    f"{field_name}.loai_benh_vien phải là danh sách chuỗi không rỗng",
                )
            )
        if types_val:
            has_constraint = True
    if not has_constraint:
        raise TieuChiError(
            _format_error(
                file_name,
                dong_id,
                f"{field_name} cần ít nhất một giá trị trong hang hoặc loai_benh_vien",
            )
        )


def _validate_node(
    node: object,
    *,
    file_name: str,
    dong_id: str,
    depth: int,
    referenced_ids: set[str],
) -> None:
    if depth > MAX_DO_SAU_CAY_BHYT:
        raise TieuChiError(
            _format_error(file_name, dong_id, f"độ sâu cây vượt quá {MAX_DO_SAU_CAY_BHYT}")
        )
    if not isinstance(node, Mapping):
        raise TieuChiError(_format_error(file_name, dong_id, "mỗi nút cây phải là ánh xạ"))

    if "ty_le" in node:
        rate = node["ty_le"]
        if not _is_strict_int(rate) or not 0 <= rate <= 100:
            raise TieuChiError(
                _format_error(file_name, dong_id, "ty_le trên nút phải là số nguyên 0–100")
            )
    if "noi_dung" in node:
        _validate_scope(
            node["noi_dung"],
            field_name="noi_dung",
            file_name=file_name,
            dong_id=dong_id,
        )

    op_keys = set(node) - _META_NODE_KEYS
    if op_keys == {"tieu_chi"}:
        tc_id = node["tieu_chi"]
        if not isinstance(tc_id, str) or not tc_id.strip():
            raise TieuChiError(
                _format_error(file_name, dong_id, "nút tieu_chi phải chứa mã tiêu chí chuỗi")
            )
        referenced_ids.add(tc_id)
        return

    if op_keys == {"tat_ca"}:
        children = node["tat_ca"]
        if not isinstance(children, list):
            raise TieuChiError(_format_error(file_name, dong_id, "tat_ca phải là danh sách"))
        if len(children) > MAX_CON_MOI_NUT:
            raise TieuChiError(
                _format_error(file_name, dong_id, f"tat_ca vượt quá {MAX_CON_MOI_NUT} nhánh con")
            )
        for child in children:
            _validate_node(
                child,
                file_name=file_name,
                dong_id=dong_id,
                depth=depth + 1,
                referenced_ids=referenced_ids,
            )
        return

    if op_keys == {"mot_trong"}:
        children = node["mot_trong"]
        if not isinstance(children, list) or not children:
            raise TieuChiError(
                _format_error(file_name, dong_id, "mot_trong phải là danh sách không rỗng")
            )
        if len(children) > MAX_CON_MOI_NUT:
            raise TieuChiError(
                _format_error(
                    file_name,
                    dong_id,
                    f"mot_trong vượt quá {MAX_CON_MOI_NUT} nhánh con",
                )
            )
        for child in children:
            _validate_node(
                child,
                file_name=file_name,
                dong_id=dong_id,
                depth=depth + 1,
                referenced_ids=referenced_ids,
            )
        return

    if op_keys == {"mien_khi", "thi"}:
        _validate_node(
            node["mien_khi"],
            file_name=file_name,
            dong_id=dong_id,
            depth=depth + 1,
            referenced_ids=referenced_ids,
        )
        _validate_node(
            node["thi"],
            file_name=file_name,
            dong_id=dong_id,
            depth=depth + 1,
            referenced_ids=referenced_ids,
        )
        return

    if op_keys == {"chi_ap_dung_tai", "dieu_kien"}:
        _validate_scope(
            node["chi_ap_dung_tai"],
            field_name="chi_ap_dung_tai",
            file_name=file_name,
            dong_id=dong_id,
        )
        _validate_node(
            node["dieu_kien"],
            file_name=file_name,
            dong_id=dong_id,
            depth=depth + 1,
            referenced_ids=referenced_ids,
        )
        return

    keys_str = ", ".join(sorted(str(key) for key in op_keys)) or "(rỗng)"
    raise TieuChiError(
        _format_error(file_name, dong_id, f"tổ hợp khoá nút cây không hợp lệ: {keys_str}")
    )


def _parse_entry(raw: object, *, file_name: str, index: int) -> MucTieuChi:
    if not isinstance(raw, Mapping):
        raise TieuChiError(_format_error(file_name, None, f"mục #{index} phải là ánh xạ"))
    raw_dong = raw.get("dong_id")
    if not isinstance(raw_dong, str) or not raw_dong.strip():
        raise TieuChiError(_format_error(file_name, None, f"mục #{index} thiếu dong_id hợp lệ"))
    dong_id = raw_dong.strip()

    unknown_keys = set(raw) - _ALLOWED_ENTRY_KEYS
    if unknown_keys:
        keys = ", ".join(sorted(str(key) for key in unknown_keys))
        raise TieuChiError(_format_error(file_name, dong_id, f"chứa khoá lạ: {keys}"))

    rate = raw.get("ty_le_mac_dinh")
    if rate is not None and (not _is_strict_int(rate) or not 0 <= rate <= 100):
        raise TieuChiError(
            _format_error(file_name, dong_id, "ty_le_mac_dinh phải là số nguyên 0–100 hoặc null")
        )

    raw_criteria = raw.get("tieu_chi")
    if raw_criteria is None:
        raw_criteria = []
    if not isinstance(raw_criteria, list):
        raise TieuChiError(_format_error(file_name, dong_id, "tieu_chi phải là danh sách"))

    criteria: list[TieuChi] = []
    declared_ids: set[str] = set()
    for tc_idx, tc_raw in enumerate(raw_criteria, start=1):
        try:
            tc = TieuChi.model_validate(tc_raw)
        except ValidationError as exc:
            summary = "; ".join(
                f"{'.'.join(str(part) for part in err['loc'])}: {err['msg']}"
                for err in exc.errors(include_input=False, include_context=False)
            )
            raise TieuChiError(
                _format_error(file_name, dong_id, f"tiêu chí #{tc_idx} không hợp lệ: {summary}")
            ) from exc
        if tc.tieu_chi_id in declared_ids:
            raise TieuChiError(
                _format_error(file_name, dong_id, f"trùng tieu_chi_id: {tc.tieu_chi_id}")
            )
        declared_ids.add(tc.tieu_chi_id)
        criteria.append(tc)

    expr = raw.get("bieu_thuc_dieu_kien")
    referenced_ids: set[str] = set()
    if expr is not None:
        _validate_node(
            expr,
            file_name=file_name,
            dong_id=dong_id,
            depth=1,
            referenced_ids=referenced_ids,
        )
        expr_dict: dict[str, Any] | None = dict(expr)
    else:
        expr_dict = None

    missing_defs = sorted(referenced_ids - declared_ids)
    if missing_defs:
        raise TieuChiError(
            _format_error(
                file_name,
                dong_id,
                f"cây trỏ tới tiêu chí chưa khai báo: {', '.join(missing_defs)}",
            )
        )
    orphan_defs = sorted(declared_ids - referenced_ids)
    if orphan_defs:
        raise TieuChiError(
            _format_error(
                file_name,
                dong_id,
                f"tiêu chí mồ côi không được cây trỏ tới: {', '.join(orphan_defs)}",
            )
        )

    ten_hc = raw.get("ten_hoat_chat_van_ban")
    ghi_chu = raw.get("ghi_chu_nguoi_duyet")
    return MucTieuChi(
        dong_id=dong_id,
        ten_hoat_chat_van_ban=str(ten_hc) if ten_hc is not None else "",
        ty_le_mac_dinh=rate,
        bieu_thuc_dieu_kien=expr_dict,
        tieu_chi=tuple(criteria),
        ghi_chu_nguoi_duyet=str(ghi_chu) if ghi_chu is not None else "",
        nguon_tep=file_name,
    )


def load_tieu_chi_file(path: Path) -> list[MucTieuChi]:
    """Đọc và kiểm định dạng một tệp `phan_*.yaml`."""
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise TieuChiError(f"{path.name}: không đọc được YAML ({type(exc).__name__})") from exc
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise TieuChiError(f"{path.name}: gốc tệp YAML phải là danh sách mục")
    entries: list[MucTieuChi] = []
    seen_ids: set[str] = set()
    for idx, item in enumerate(raw, start=1):
        entry = _parse_entry(item, file_name=path.name, index=idx)
        if entry.dong_id in seen_ids:
            raise TieuChiError(
                _format_error(path.name, entry.dong_id, "trùng dong_id trong cùng tệp")
            )
        seen_ids.add(entry.dong_id)
        entries.append(entry)
    return entries


def load_tieu_chi_dir(tieu_chi_dir: Path) -> list[MucTieuChi]:
    """Đọc và kiểm toàn bộ `phan_*.yaml` trong thư mục; báo lỗi rõ khi trùng `dong_id`."""
    if not tieu_chi_dir.is_dir():
        raise TieuChiError(f"Không tìm thấy thư mục tiêu chí BHYT: {tieu_chi_dir}")
    files = sorted(path for path in tieu_chi_dir.glob("phan_*.yaml") if path.is_file())
    all_entries: list[MucTieuChi] = []
    seen_by_dong: dict[str, str] = {}
    for path in files:
        for entry in load_tieu_chi_file(path):
            prev_file = seen_by_dong.get(entry.dong_id)
            if prev_file is not None:
                raise TieuChiError(
                    _format_error(
                        path.name,
                        entry.dong_id,
                        f"trùng dong_id đã xuất hiện ở {prev_file}",
                    )
                )
            seen_by_dong[entry.dong_id] = path.name
            all_entries.append(entry)
    return all_entries


def merge_tieu_chi(
    records: Sequence[BanGhiDanhMucBHYT],
    entries: Sequence[MucTieuChi],
    *,
    ignored_dong_ids: Collection[str] = (),
) -> list[BanGhiDanhMucBHYT]:
    """Kiểm đoạn nguyên văn và gộp tiêu chí, cây điều kiện, tỷ lệ mặc định vào bản ghi danh mục."""
    by_id = {rec.dong_id: rec for rec in records}
    ignored = set(ignored_dong_ids)
    updates: dict[str, MucTieuChi] = {}

    for entry in entries:
        if entry.dong_id in ignored:
            continue
        rec = by_id.get(entry.dong_id)
        if rec is None:
            raise TieuChiError(
                _format_error(
                    entry.nguon_tep,
                    entry.dong_id,
                    "dong_id không tồn tại trong danh mục BHYT",
                )
            )
        note = rec.ghi_chu_nguyen_van or ""
        for tc in entry.tieu_chi:
            if tc.doan_nguyen_van == "(*)":
                continue
            if tc.doan_nguyen_van not in note:
                detail = (
                    f"doan_nguyen_van của {tc.tieu_chi_id} "
                    "không phải chuỗi con của ghi chú nguyên văn"
                )
                raise TieuChiError(_format_error(entry.nguon_tep, entry.dong_id, detail))
        updates[entry.dong_id] = entry

    merged: list[BanGhiDanhMucBHYT] = []
    for rec in records:
        entry = updates.get(rec.dong_id)
        if entry is None:
            merged.append(rec)
            continue
        merged.append(
            rec.model_copy(
                update={
                    "tieu_chi": list(entry.tieu_chi),
                    "bieu_thuc_dieu_kien": entry.bieu_thuc_dieu_kien,
                    "ty_le_mac_dinh": entry.ty_le_mac_dinh,
                }
            )
        )
    return merged
