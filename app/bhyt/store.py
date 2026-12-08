"""Kho đọc danh mục điều kiện chi trả BHYT từ tệp cục bộ hoặc PostgreSQL."""

from __future__ import annotations

import hashlib
import json
import time
from collections import OrderedDict
from collections.abc import Callable, Mapping, Sequence
from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from threading import Lock
from typing import Any, Literal, Protocol

import psycopg
import yaml
from pydantic import TypeAdapter

from app.bhyt.models import (
    GHI_CHU_TY_LE,
    MAX_DONG_MOI_NHOM,
    MIEN_TRU_BHYT,
    BanGhiDanhMucBHYT,
    CoSoBHYT,
    DanhSachVanBanBHYT,
    DongDanhMuc,
    NoiDungChoPhep,
    QuyDinhChung,
    TenGoiKhacBHYT,
    ThanhPhanBHYT,
    TieuChi,
    TraCuuBHYT,
    VanBanBHYT,
    truncate_note,
)
from app.bhyt.tieu_chi import load_tieu_chi_dir, merge_tieu_chi
from app.config.settings import Settings, get_secret, load_settings
from app.core.errors import ConfigError
from app.db.bang_luat_store import register_cache_clear
from app.db.read_pool import read_pool
from app.db.reader import DatabaseReadError
from app.kb.names import normalize_key

_ROOT = Path(__file__).resolve().parents[2]
_DEFAULT_NGAY_LAY = date(2026, 12, 2)
_PG_CACHE_DEFAULT_TTL = 600
_PG_CACHE_MAX_ITEMS = 2000
_DEFAULT_TEN_GOI_PATH = _ROOT / "data/kb_curated/bhyt/ten_goi_khac.yaml"

_SQL_VAN_BAN = (
    "SELECT van_ban_id, so_hieu, ngay_ky, hieu_luc_tu, hieu_luc_den, "
    "nguon_lay, sha256, ngay_lay, dang_dung "
    "FROM tri_thuc.bhyt_van_ban "
    "ORDER BY dang_dung DESC, hieu_luc_tu DESC NULLS LAST, van_ban_id ASC"
)
_SQL_COUNT_DONG = "SELECT COUNT(*) AS n FROM tri_thuc.bhyt_danh_muc_dong WHERE van_ban_id = %s"
_SQL_HOAT_CHAT = (
    "SELECT hoat_chat_id, ten_inn, ten_viet FROM tri_thuc.tra_cuu_hoat_chat WHERE hoat_chat_id = %s"
)
_SQL_COUNT_UNMAPPED = (
    "SELECT COUNT(*) AS n "
    "FROM tri_thuc.bhyt_danh_muc_dong d "
    "WHERE d.van_ban_id = %s "
    "AND NOT EXISTS ("
    "SELECT 1 FROM tri_thuc.bhyt_danh_muc_hoat_chat hc WHERE hc.dong_id = d.dong_id"
    ")"
)
_SQL_DONG_BY_HC = (
    "SELECT d.dong_id, d.phu_luc, d.stt, d.thu_tu_dong, d.nhom_tac_dung, "
    "d.ten_hoat_chat_van_ban, d.la_phoi_hop, d.dang_thay_the, d.thanh_phan_thieu, "
    "d.duong_dung_van_ban, d.nhom_duong_dung, d.noi_dung_cho_phep, d.can_hoi_chan, "
    "d.ty_le_thanh_toan, d.co_ty_le_theo_nhanh, d.ty_le_cac_gia_tri, "
    "d.ghi_chu_nguyen_van, d.ghi_chu_dung_chung, d.bieu_thuc_dieu_kien, "
    "d.trang_pdf_vbhn15, d.do_tin_cay_trich, d.trang_thai "
    "FROM tri_thuc.bhyt_danh_muc_dong d "
    "WHERE d.van_ban_id = %s "
    "AND EXISTS ("
    "SELECT 1 FROM tri_thuc.bhyt_danh_muc_hoat_chat hc "
    "WHERE hc.dong_id = d.dong_id AND hc.hoat_chat_id = %s"
    ") "
    "ORDER BY d.phu_luc ASC, d.stt ASC, d.thu_tu_dong ASC, d.dong_id ASC"
)
_SQL_DONG_UNMAPPED = (
    "SELECT d.dong_id, d.phu_luc, d.stt, d.thu_tu_dong, d.nhom_tac_dung, "
    "d.ten_hoat_chat_van_ban, d.la_phoi_hop, d.dang_thay_the, d.thanh_phan_thieu, "
    "d.duong_dung_van_ban, d.nhom_duong_dung, d.noi_dung_cho_phep, d.can_hoi_chan, "
    "d.ty_le_thanh_toan, d.co_ty_le_theo_nhanh, d.ty_le_cac_gia_tri, "
    "d.ghi_chu_nguyen_van, d.ghi_chu_dung_chung, d.bieu_thuc_dieu_kien, "
    "d.trang_pdf_vbhn15, d.do_tin_cay_trich, d.trang_thai "
    "FROM tri_thuc.bhyt_danh_muc_dong d "
    "WHERE d.van_ban_id = %s "
    "AND NOT EXISTS ("
    "SELECT 1 FROM tri_thuc.bhyt_danh_muc_hoat_chat hc WHERE hc.dong_id = d.dong_id"
    ") "
    "ORDER BY d.phu_luc ASC, d.stt ASC, d.thu_tu_dong ASC, d.dong_id ASC"
)
_SQL_DONG_BY_ID = (
    _SQL_DONG_BY_HC.split("AND EXISTS (", 1)[0]
    + "AND d.dong_id = ANY(%s) "
    + "ORDER BY d.phu_luc, d.stt, d.thu_tu_dong, d.dong_id"
)
_SQL_THANH_PHAN_BY_DONG = (
    "SELECT hc.dong_id, hc.hoat_chat_id, "
    "COALESCE(NULLIF(hc.ten, ''), th.ten_inn, hc.hoat_chat_id) AS ten, "
    "hc.cach_khop, hc.do_tin_cay_anh_xa "
    "FROM tri_thuc.bhyt_danh_muc_hoat_chat hc "
    "LEFT JOIN tri_thuc.tra_cuu_hoat_chat th ON th.hoat_chat_id = hc.hoat_chat_id "
    "WHERE hc.dong_id = ANY(%s) "
    "ORDER BY hc.dong_id ASC, hc.thu_tu ASC, hc.hoat_chat_id ASC"
)
_SQL_TIEU_CHI_BY_DONG = (
    "SELECT tieu_chi_id, dong_id, loai, mo_ta, doan_nguyen_van, "
    "tham_so, may_kiem_duoc, nguon_bang_chung, trang_thai "
    "FROM tri_thuc.bhyt_tieu_chi "
    "WHERE dong_id = ANY(%s) "
    "ORDER BY dong_id ASC, tieu_chi_id ASC"
)
_SQL_QUY_DINH_CHUNG = (
    "SELECT ma, noi_dung, can_cu, ap_dung "
    "FROM tri_thuc.bhyt_quy_dinh_chung "
    "ORDER BY thu_tu ASC, ma ASC"
)


class BhytChuaNapError(RuntimeError):
    """Ném khi danh mục BHYT chưa được nạp (thiếu tệp hoặc bảng rỗng)."""


class HoatChatKhongTonTaiError(KeyError):
    """Ném khi hoat_chat_id không tồn tại trong danh mục hoạt chất chuẩn."""


@dataclass(frozen=True)
class IngredientInfo:
    """Thông tin tối thiểu của hoạt chất đọc từ tra_cuu_hoat_chat."""

    hoat_chat_id: str
    ten_inn: str
    ten_viet: str | None = None

    @property
    def ten_hien_thi(self) -> str:
        """Ưu tiên tên Việt nếu có, không thì tên INN hoặc mã hoạt chất."""
        if self.ten_viet and self.ten_viet.strip():
            return self.ten_viet.strip()
        if self.ten_inn.strip():
            return self.ten_inn.strip()
        return self.hoat_chat_id

    def name_keys(self) -> set[str]:
        """Tập khoá tên đã chuẩn hoá dùng để so bằng với dòng chưa có mã."""
        keys: set[str] = set()
        for raw in (self.ten_inn, self.ten_viet):
            if raw:
                norm = normalize_key(raw)
                if norm:
                    keys.add(norm)
        return keys


class BhytStore(Protocol):
    """Giao diện chỉ đọc của kho danh mục điều kiện chi trả BHYT."""

    ten_goi_khac: Sequence[TenGoiKhacBHYT]

    def dong_theo_id(self, dong_ids: Sequence[str]) -> list[DongDanhMuc]:
        """Lấy các dòng của văn bản đang dùng theo mã dòng."""
        ...

    def tra_cuu(self, hoat_chat_id: str) -> TraCuuBHYT:
        """Tra cứu các dòng danh mục BHYT theo hoat_chat_id."""
        ...

    def van_ban(self) -> DanhSachVanBanBHYT:
        """Lấy thông tin văn bản danh mục đang dùng và các văn bản liên quan."""
        ...


def default_van_ban(van_ban_id: str, sha256: str | None = None) -> VanBanBHYT:
    """Trả thông tin văn bản mặc định theo mã văn bản đã biết trong plan 1.12."""
    if van_ban_id == "TT-20-2022":
        return VanBanBHYT(
            van_ban_id="TT-20-2022",
            so_hieu="20/2022/TT-BYT",
            ngay_ky=date(2022, 12, 31),
            hieu_luc_tu=date(2023, 3, 1),
            hieu_luc_den=None,
            nguon_lay="Bảng HTML thứ cấp, đối chiếu VBHN 15/VBHN-BYT",
            sha256=sha256,
            ngay_lay=_DEFAULT_NGAY_LAY,
        )
    if van_ban_id == "TT-37-2024":
        return VanBanBHYT(
            van_ban_id="TT-37-2024",
            so_hieu="37/2024/TT-BYT",
            ngay_ky=None,
            hieu_luc_tu=date(2025, 1, 1),
            hieu_luc_den=None,
            nguon_lay="Bản PDF Thông tư 37/2024/TT-BYT",
            sha256=sha256,
            ngay_lay=_DEFAULT_NGAY_LAY,
        )
    return VanBanBHYT(van_ban_id=van_ban_id, so_hieu=van_ban_id, sha256=sha256)


def load_quy_dinh_chung_yaml(path: Path | None) -> tuple[list[QuyDinhChung], VanBanBHYT | None]:
    """Đọc tệp YAML quy định chung TT 37/2024; thiếu tệp trả danh sách rỗng."""
    if path is None or not path.is_file():
        return [], None
    raw_bytes = path.read_bytes()
    raw = yaml.safe_load(raw_bytes.decode("utf-8"))
    if not isinstance(raw, Mapping):
        return [], None
    items = raw.get("quy_dinh")
    if not isinstance(items, list):
        return [], None
    rules = [QuyDinhChung.model_validate(item) for item in items]
    van_ban_id = raw.get("van_ban_id")
    extra_doc: VanBanBHYT | None = None
    if isinstance(van_ban_id, str) and van_ban_id.strip():
        digest = hashlib.sha256(raw_bytes).hexdigest()
        extra_doc = default_van_ban(van_ban_id.strip(), sha256=digest)
        so_hieu = raw.get("so_hieu")
        if isinstance(so_hieu, str) and so_hieu.strip():
            extra_doc = extra_doc.model_copy(update={"so_hieu": so_hieu.strip()})
    return rules, extra_doc


def load_ten_goi_khac(path: Path) -> tuple[TenGoiKhacBHYT, ...]:
    """Thiếu tệp tên gọi trả rỗng; dữ liệu hỏng không được bỏ qua."""
    if not path.is_file():
        return ()
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    entries = TypeAdapter(list[TenGoiKhacBHYT]).validate_python(raw)
    return tuple(entries)


def load_co_so_bhyt(path: Path) -> CoSoBHYT:
    """Đọc cấu hình cơ sở BHYT từ tệp YAML; thiếu tệp ném BhytChuaNapError."""
    if not path.is_file():
        raise BhytChuaNapError("Chưa có tệp cấu hình cơ sở BHYT.")
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise ConfigError(f"Không đọc được cấu hình cơ sở BHYT {path.name}") from exc
    if not isinstance(raw, Mapping):
        raise ConfigError(f"{path.name}: gốc YAML cơ sở BHYT phải là ánh xạ")
    return CoSoBHYT.model_validate(raw)


def _split_don_chat_phoi_hop(
    rows: Sequence[DongDanhMuc],
) -> tuple[list[DongDanhMuc], list[DongDanhMuc]]:
    """Tách dòng khớp vào đơn chất hoặc phối hợp theo la_phoi_hop, tối đa 50 mỗi nhóm."""
    ordered = sorted(
        rows,
        key=lambda item: (item.phu_luc, item.stt, item.thu_tu_dong, item.dong_id),
    )
    don_chat: list[DongDanhMuc] = []
    phoi_hop: list[DongDanhMuc] = []
    for row in ordered:
        if row.la_phoi_hop:
            phoi_hop.append(row)
        else:
            don_chat.append(row)
    return don_chat[:MAX_DONG_MOI_NHOM], phoi_hop[:MAX_DONG_MOI_NHOM]


def _default_ingredient_lookup(hoat_chat_id: str) -> IngredientInfo | None:
    """Đọc định danh hoạt chất qua lớp tra cứu chuẩn (tệp SQLite hoặc PostgreSQL)."""
    from app.api import lookup

    identity = lookup.drug_identity(hoat_chat_id)
    if identity is None:
        return None
    return IngredientInfo(
        hoat_chat_id=identity.hoat_chat_id,
        ten_inn=identity.ten_inn,
        ten_viet=identity.ten_viet,
    )


@dataclass(frozen=True)
class _FileCatalogSnapshot:
    """Ảnh chụp bộ nhớ của tệp danh mục JSONL và tiêu chí YAML theo mtime và kích thước."""

    signature: tuple[int, int, tuple[tuple[str, int, int], ...]]
    van_ban_dang_dung: VanBanBHYT
    van_ban_khac: tuple[VanBanBHYT, ...]
    by_hc: Mapping[str, tuple[BanGhiDanhMucBHYT, ...]]
    by_id: Mapping[str, BanGhiDanhMucBHYT]
    unmapped_by_norm: Mapping[str, tuple[BanGhiDanhMucBHYT, ...]]
    so_dong_chua_anh_xa: int


class FileBhytStore:
    """Đọc danh mục BHYT từ `danh_muc.jsonl`, `quy_dinh_chung.yaml` và thư mục `tieu_chi/`."""

    def __init__(
        self,
        danh_muc_path: Path,
        quy_dinh_chung_path: Path | None = None,
        *,
        tieu_chi_dir: Path | None = None,
        ingredient_lookup: Callable[[str], IngredientInfo | None] | None = None,
        ten_goi_khac_path: Path = _DEFAULT_TEN_GOI_PATH,
    ) -> None:
        self._danh_muc_path = Path(danh_muc_path)
        self.ten_goi_khac = load_ten_goi_khac(ten_goi_khac_path)
        self._quy_dinh_path = Path(quy_dinh_chung_path) if quy_dinh_chung_path else None
        self._tieu_chi_dir = Path(tieu_chi_dir) if tieu_chi_dir else None
        self._ingredient_lookup = ingredient_lookup or _default_ingredient_lookup
        self._lock = Lock()
        self._catalog: _FileCatalogSnapshot | None = None
        self._rules_sig: tuple[int, int] | None = None
        self._rules: tuple[list[QuyDinhChung], VanBanBHYT | None] = ([], None)

    def clear_cache(self) -> None:
        """Xoá bộ nhớ đệm của kho tệp."""
        with self._lock:
            self._catalog = None
            self._rules_sig = None
            self._rules = ([], None)

    def _criteria_signature(self) -> tuple[tuple[str, int, int], ...]:
        if self._tieu_chi_dir is None or not self._tieu_chi_dir.is_dir():
            return ()
        items: list[tuple[str, int, int]] = []
        for path in sorted(self._tieu_chi_dir.glob("phan_*.yaml")):
            if not path.is_file():
                continue
            stat = path.stat()
            items.append((path.name, stat.st_mtime_ns, stat.st_size))
        return tuple(items)

    def _load_catalog(self) -> _FileCatalogSnapshot:
        try:
            stat = self._danh_muc_path.stat()
        except OSError as exc:
            with self._lock:
                self._catalog = None
            raise BhytChuaNapError("Chưa nạp danh mục BHYT.") from exc

        signature = (stat.st_mtime_ns, stat.st_size, self._criteria_signature())
        with self._lock:
            if self._catalog is not None and self._catalog.signature == signature:
                return self._catalog

        raw_bytes = self._danh_muc_path.read_bytes()
        digest = hashlib.sha256(raw_bytes).hexdigest()
        records: list[BanGhiDanhMucBHYT] = []
        for raw_line in raw_bytes.decode("utf-8").splitlines():
            stripped = raw_line.strip()
            if not stripped:
                continue
            records.append(BanGhiDanhMucBHYT.model_validate(json.loads(stripped)))

        if not records:
            raise BhytChuaNapError("Danh mục BHYT chưa có dòng dữ liệu.")

        if self._tieu_chi_dir is not None and self._tieu_chi_dir.is_dir():
            entries = load_tieu_chi_dir(self._tieu_chi_dir)
            if entries:
                records = merge_tieu_chi(records, entries)

        doc_ids = list(dict.fromkeys(rec.van_ban_id for rec in records))
        active_id = doc_ids[0]
        active_records = [rec for rec in records if rec.van_ban_id == active_id]

        by_hc_tmp: dict[str, list[BanGhiDanhMucBHYT]] = {}
        unmapped_tmp: dict[str, list[BanGhiDanhMucBHYT]] = {}
        unmapped_count = 0
        for rec in active_records:
            if not rec.thanh_phan:
                unmapped_count += 1
                norm_name = normalize_key(rec.ten_hoat_chat_van_ban)
                if norm_name:
                    unmapped_tmp.setdefault(norm_name, []).append(rec)
                continue
            for hid in dict.fromkeys(tp.hoat_chat_id for tp in rec.thanh_phan):
                by_hc_tmp.setdefault(hid, []).append(rec)

        snapshot = _FileCatalogSnapshot(
            signature=signature,
            van_ban_dang_dung=default_van_ban(active_id, sha256=digest),
            van_ban_khac=tuple(default_van_ban(doc_id) for doc_id in doc_ids[1:]),
            by_hc={hid: tuple(items) for hid, items in by_hc_tmp.items()},
            by_id={rec.dong_id: rec for rec in active_records},
            unmapped_by_norm={key: tuple(items) for key, items in unmapped_tmp.items()},
            so_dong_chua_anh_xa=unmapped_count,
        )
        with self._lock:
            self._catalog = snapshot
        return snapshot

    def _load_quy_dinh(self) -> tuple[list[QuyDinhChung], VanBanBHYT | None]:
        if self._quy_dinh_path is None:
            return [], None
        try:
            stat = self._quy_dinh_path.stat()
        except OSError:
            with self._lock:
                self._rules_sig = None
                self._rules = ([], None)
            return [], None
        signature = (stat.st_mtime_ns, stat.st_size)
        with self._lock:
            if self._rules_sig == signature:
                return list(self._rules[0]), self._rules[1]
        loaded = load_quy_dinh_chung_yaml(self._quy_dinh_path)
        with self._lock:
            self._rules_sig = signature
            self._rules = loaded
        return list(loaded[0]), loaded[1]

    def dong_theo_id(self, dong_ids: Sequence[str]) -> list[DongDanhMuc]:
        """Tra mã dòng từ ảnh chụp đã gộp tiêu chí, không cần mã hoạt chất."""
        snapshot = self._load_catalog()
        return [
            row.to_dong_danh_muc(khop_theo_ten=True)
            for code in sorted(set(dong_ids))
            if (row := snapshot.by_id.get(code)) is not None
        ]

    def tra_cuu(self, hoat_chat_id: str) -> TraCuuBHYT:
        """Tra cứu dòng danh mục BHYT của hoạt chất từ tệp JSONL cục bộ."""
        snapshot = self._load_catalog()
        ingredient = self._ingredient_lookup(hoat_chat_id)
        if ingredient is None:
            raise HoatChatKhongTonTaiError(hoat_chat_id)

        code_matches = snapshot.by_hc.get(hoat_chat_id, ())
        matched: list[DongDanhMuc] = []
        if code_matches:
            matched = [rec.to_dong_danh_muc(khop_theo_ten=False) for rec in code_matches]
        else:
            seen_ids: set[str] = set()
            for key in ingredient.name_keys():
                for rec in snapshot.unmapped_by_norm.get(key, ()):
                    if rec.dong_id not in seen_ids:
                        seen_ids.add(rec.dong_id)
                        matched.append(rec.to_dong_danh_muc(khop_theo_ten=True))

        don_chat, phoi_hop = _split_don_chat_phoi_hop(matched)
        quy_dinh, _ = self._load_quy_dinh()
        return TraCuuBHYT(
            hoat_chat_id=ingredient.hoat_chat_id,
            ten_hien_thi=ingredient.ten_hien_thi,
            van_ban=snapshot.van_ban_dang_dung,
            thuoc_danh_muc=bool(don_chat or phoi_hop),
            so_dong_chua_anh_xa=snapshot.so_dong_chua_anh_xa,
            don_chat=don_chat,
            phoi_hop=phoi_hop,
            quy_dinh_chung=quy_dinh,
            ghi_chu_ty_le=GHI_CHU_TY_LE,
            mien_tru=MIEN_TRU_BHYT,
        )

    def van_ban(self) -> DanhSachVanBanBHYT:
        """Trả văn bản danh mục đang dùng và các văn bản liên quan."""
        snapshot = self._load_catalog()
        _, extra_doc = self._load_quy_dinh()
        khac = list(snapshot.van_ban_khac)
        seen_ids = {snapshot.van_ban_dang_dung.van_ban_id, *(doc.van_ban_id for doc in khac)}
        if extra_doc is not None and extra_doc.van_ban_id not in seen_ids:
            khac.append(extra_doc)
        return DanhSachVanBanBHYT(dang_dung=snapshot.van_ban_dang_dung, khac=khac)


def _decode_json_obj(value: Any) -> dict[str, Any] | None:
    """Giải mã cột jsonb dạng dict hoặc chuỗi JSON sang dict."""
    if value is None:
        return None
    if isinstance(value, str):
        parsed = json.loads(value)
        return parsed if isinstance(parsed, dict) else None
    if isinstance(value, Mapping):
        return dict(value)
    return None


def _as_str_list(value: Any) -> list[str]:
    if value is None:
        return []
    return [str(item) for item in value]


def _as_int_list(value: Any) -> list[int]:
    if value is None:
        return []
    return [int(item) for item in value]


def _van_ban_from_row(row: Mapping[str, Any]) -> VanBanBHYT:
    return VanBanBHYT(
        van_ban_id=str(row["van_ban_id"]),
        so_hieu=str(row["so_hieu"]),
        ngay_ky=row.get("ngay_ky"),
        hieu_luc_tu=row.get("hieu_luc_tu"),
        hieu_luc_den=row.get("hieu_luc_den"),
        nguon_lay=row.get("nguon_lay"),
        sha256=row.get("sha256"),
        ngay_lay=row.get("ngay_lay"),
    )


def _dong_from_row(
    row: Mapping[str, Any],
    thanh_phan: list[ThanhPhanBHYT],
    tieu_chi: list[TieuChi],
    *,
    khop_theo_ten: bool,
) -> DongDanhMuc:
    raw_allow = _decode_json_obj(row.get("noi_dung_cho_phep"))
    noi_dung_cho_phep = NoiDungChoPhep.model_validate(raw_allow) if raw_allow is not None else None
    return DongDanhMuc(
        dong_id=str(row["dong_id"]),
        phu_luc=row["phu_luc"],
        stt=int(row["stt"]),
        thu_tu_dong=int(row["thu_tu_dong"]),
        nhom_tac_dung=row.get("nhom_tac_dung"),
        ten_hoat_chat_van_ban=str(row["ten_hoat_chat_van_ban"]),
        la_phoi_hop=bool(row["la_phoi_hop"]),
        dang_thay_the=bool(row.get("dang_thay_the", False)),
        thanh_phan_thieu=_as_str_list(row.get("thanh_phan_thieu")),
        thanh_phan=thanh_phan,
        khop_theo_ten=khop_theo_ten,
        duong_dung_van_ban=str(row.get("duong_dung_van_ban") or ""),
        nhom_duong_dung=_as_str_list(row.get("nhom_duong_dung")),  # type: ignore[arg-type]
        noi_dung_cho_phep=noi_dung_cho_phep,
        can_hoi_chan=bool(row.get("can_hoi_chan", False)),
        ty_le_thanh_toan=(
            int(row["ty_le_thanh_toan"]) if row.get("ty_le_thanh_toan") is not None else None
        ),
        co_ty_le_theo_nhanh=bool(row.get("co_ty_le_theo_nhanh", False)),
        ty_le_cac_gia_tri=_as_int_list(row.get("ty_le_cac_gia_tri")),
        ghi_chu_nguyen_van=truncate_note(row.get("ghi_chu_nguyen_van")),
        ghi_chu_dung_chung=_as_str_list(row.get("ghi_chu_dung_chung")),
        tieu_chi=tieu_chi,
        bieu_thuc_dieu_kien=_decode_json_obj(row.get("bieu_thuc_dieu_kien")),
        trang_pdf_vbhn15=(
            int(row["trang_pdf_vbhn15"]) if row.get("trang_pdf_vbhn15") is not None else None
        ),
        do_tin_cay_trich=row["do_tin_cay_trich"],
        trang_thai=row["trang_thai"],
    )


class PgBhytStore:
    """Đọc danh mục BHYT từ các bảng `tri_thuc.bhyt_*` trên PostgreSQL qua `read_pool`."""

    def __init__(
        self,
        db_url_getter: Callable[[], str] | None = None,
        *,
        connection_factory: Callable[[str], AbstractContextManager[Any]] | None = None,
        cache_ttl_seconds: float = _PG_CACHE_DEFAULT_TTL,
        max_cache_items: int = _PG_CACHE_MAX_ITEMS,
        clock: Callable[[], float] = time.monotonic,
        ten_goi_khac_path: Path = _DEFAULT_TEN_GOI_PATH,
    ) -> None:
        self._db_url_getter = db_url_getter or self._default_db_url
        self.ten_goi_khac = load_ten_goi_khac(ten_goi_khac_path)
        self._connection_factory = connection_factory or read_pool.connection
        self._cache_ttl = max(0.0, float(cache_ttl_seconds))
        self._max_cache_items = max(1, int(max_cache_items))
        self._clock = clock
        self._lock = Lock()
        self._cache_generation = 0
        self._tra_cuu_cache: OrderedDict[str, tuple[float, TraCuuBHYT]] = OrderedDict()
        self._dong_cache: OrderedDict[tuple[str, ...], tuple[float, list[DongDanhMuc]]] = (
            OrderedDict()
        )
        self._van_ban_cache: tuple[float, DanhSachVanBanBHYT] | None = None

    def clear_cache(self) -> None:
        """Xoá bộ nhớ đệm trong tiến trình của kho PostgreSQL."""
        with self._lock:
            self._cache_generation += 1
            self._tra_cuu_cache.clear()
            self._dong_cache.clear()
            self._van_ban_cache = None

    def _get_cached_tra_cuu(self, hoat_chat_id: str) -> tuple[TraCuuBHYT | None, int]:
        with self._lock:
            gen = self._cache_generation
            if self._cache_ttl <= 0:
                return None, gen
            entry = self._tra_cuu_cache.get(hoat_chat_id)
            if entry is None:
                return None, gen
            expires_at, cached = entry
            if self._clock() < expires_at:
                self._tra_cuu_cache.move_to_end(hoat_chat_id)
                return cached, gen
            self._tra_cuu_cache.pop(hoat_chat_id, None)
            return None, gen

    def _set_cached_tra_cuu(self, hoat_chat_id: str, result: TraCuuBHYT, gen: int) -> None:
        if self._cache_ttl <= 0:
            return
        now = self._clock()
        with self._lock:
            if self._cache_generation != gen:
                return
            if hoat_chat_id in self._tra_cuu_cache:
                self._tra_cuu_cache[hoat_chat_id] = (now + self._cache_ttl, result)
                self._tra_cuu_cache.move_to_end(hoat_chat_id)
                return
            if len(self._tra_cuu_cache) >= self._max_cache_items:
                expired = [key for key, (exp, _) in self._tra_cuu_cache.items() if now >= exp]
                for key in expired:
                    self._tra_cuu_cache.pop(key, None)
                while len(self._tra_cuu_cache) >= self._max_cache_items:
                    self._tra_cuu_cache.popitem(last=False)
            self._tra_cuu_cache[hoat_chat_id] = (now + self._cache_ttl, result)

    def _get_cached_van_ban(self) -> tuple[DanhSachVanBanBHYT | None, int]:
        with self._lock:
            gen = self._cache_generation
            if self._cache_ttl <= 0 or self._van_ban_cache is None:
                return None, gen
            expires_at, cached = self._van_ban_cache
            if self._clock() < expires_at:
                return cached, gen
            self._van_ban_cache = None
            return None, gen

    def _set_cached_van_ban(self, result: DanhSachVanBanBHYT, gen: int) -> None:
        if self._cache_ttl <= 0:
            return
        now = self._clock()
        with self._lock:
            if self._cache_generation != gen:
                return
            self._van_ban_cache = (now + self._cache_ttl, result)

    @staticmethod
    def _default_db_url() -> str:
        url_env = load_settings().database.url_env
        try:
            url = get_secret(url_env).strip()
        except ConfigError as exc:
            raise DatabaseReadError("Chưa cấu hình kết nối cơ sở dữ liệu.") from exc
        if not url:
            raise DatabaseReadError("Chưa cấu hình kết nối cơ sở dữ liệu.")
        return url

    def _open_connection(self) -> AbstractContextManager[Any]:
        return self._connection_factory(self._db_url_getter())

    @staticmethod
    def _fetch_active_docs(conn: Any) -> tuple[VanBanBHYT, list[VanBanBHYT]]:
        doc_rows = list(conn.execute(_SQL_VAN_BAN).fetchall())
        if not doc_rows:
            raise BhytChuaNapError("Chưa nạp danh mục BHYT.")
        docs = [_van_ban_from_row(row) for row in doc_rows]
        active = docs[0]
        count_row = conn.execute(_SQL_COUNT_DONG, (active.van_ban_id,)).fetchone()
        total = int(count_row["n"]) if count_row is not None else 0
        if total <= 0:
            raise BhytChuaNapError("Danh mục BHYT chưa có dòng dữ liệu.")
        return active, docs[1:]

    @staticmethod
    def _fetch_criteria(conn: Any, dong_ids: list[str]) -> dict[str, list[TieuChi]]:
        if not dong_ids:
            return {}
        rows = list(conn.execute(_SQL_TIEU_CHI_BY_DONG, (dong_ids,)).fetchall())
        grouped: dict[str, list[TieuChi]] = {}
        for row in rows:
            dong_id = str(row["dong_id"])
            grouped.setdefault(dong_id, []).append(
                TieuChi(
                    tieu_chi_id=str(row["tieu_chi_id"]),
                    loai=row["loai"],
                    mo_ta=str(row["mo_ta"]),
                    doan_nguyen_van=str(row["doan_nguyen_van"]),
                    tham_so=_decode_json_obj(row.get("tham_so")) or {},
                    may_kiem_duoc=bool(row.get("may_kiem_duoc", False)),
                    nguon_bang_chung=row.get("nguon_bang_chung"),
                    trang_thai=row["trang_thai"],
                )
            )
        return grouped

    @staticmethod
    def _fetch_components(conn: Any, dong_ids: list[str]) -> dict[str, list[ThanhPhanBHYT]]:
        if not dong_ids:
            return {}
        rows = list(conn.execute(_SQL_THANH_PHAN_BY_DONG, (dong_ids,)).fetchall())
        grouped: dict[str, list[ThanhPhanBHYT]] = {}
        for row in rows:
            dong_id = str(row["dong_id"])
            grouped.setdefault(dong_id, []).append(
                ThanhPhanBHYT(
                    hoat_chat_id=str(row["hoat_chat_id"]),
                    ten=str(row.get("ten") or row["hoat_chat_id"]),
                    cach_khop=row.get("cach_khop"),
                    do_tin_cay_anh_xa=row.get("do_tin_cay_anh_xa"),
                )
            )
        return grouped

    def dong_theo_id(self, dong_ids: Sequence[str]) -> list[DongDanhMuc]:
        """Tra mã dòng bằng tham số, có TTL và trần bộ đệm như tra hoạt chất."""
        key = tuple(sorted(set(dong_ids)))
        if not key:
            return []
        with self._lock:
            gen = self._cache_generation
            entry = self._dong_cache.get(key)
            if self._cache_ttl > 0 and entry and self._clock() < entry[0]:
                self._dong_cache.move_to_end(key)
                return [row.model_copy(deep=True) for row in entry[1]]
            self._dong_cache.pop(key, None)
        try:
            with self._open_connection() as conn:
                active, _ = self._fetch_active_docs(conn)
                rows = list(
                    conn.execute(_SQL_DONG_BY_ID, (active.van_ban_id, list(key))).fetchall()
                )
                ids = [str(row["dong_id"]) for row in rows]
                components = self._fetch_components(conn, ids)
                criteria = self._fetch_criteria(conn, ids)
                result = [
                    _dong_from_row(
                        row,
                        components.get(str(row["dong_id"]), []),
                        criteria.get(str(row["dong_id"]), []),
                        khop_theo_ten=True,
                    )
                    for row in rows
                ]
        except psycopg.errors.UndefinedTable:
            raise BhytChuaNapError("Bảng danh mục BHYT chưa được khởi tạo.") from None
        except psycopg.Error:
            raise DatabaseReadError("Không đọc được dữ liệu BHYT từ cơ sở dữ liệu.") from None
        with self._lock:
            if self._cache_ttl > 0 and gen == self._cache_generation:
                while len(self._dong_cache) >= self._max_cache_items:
                    self._dong_cache.popitem(last=False)
                self._dong_cache[key] = (self._clock() + self._cache_ttl, result)
        return [row.model_copy(deep=True) for row in result]

    def tra_cuu(self, hoat_chat_id: str) -> TraCuuBHYT:
        """Tra cứu các dòng danh mục BHYT của một hoạt chất trên PostgreSQL."""
        cached, gen = self._get_cached_tra_cuu(hoat_chat_id)
        if cached is not None:
            return cached
        try:
            with self._open_connection() as conn:
                active_doc, _ = self._fetch_active_docs(conn)
                hc_row = conn.execute(_SQL_HOAT_CHAT, (hoat_chat_id,)).fetchone()
                if hc_row is None:
                    raise HoatChatKhongTonTaiError(hoat_chat_id)

                ingredient = IngredientInfo(
                    hoat_chat_id=str(hc_row["hoat_chat_id"]),
                    ten_inn=str(hc_row["ten_inn"]),
                    ten_viet=hc_row.get("ten_viet"),
                )
                unmapped_row = conn.execute(
                    _SQL_COUNT_UNMAPPED,
                    (active_doc.van_ban_id,),
                ).fetchone()
                unmapped_count = int(unmapped_row["n"]) if unmapped_row is not None else 0

                code_rows = list(
                    conn.execute(
                        _SQL_DONG_BY_HC,
                        (active_doc.van_ban_id, hoat_chat_id),
                    ).fetchall()
                )
                matched: list[DongDanhMuc] = []
                if code_rows:
                    dong_ids = [str(row["dong_id"]) for row in code_rows]
                    comps = self._fetch_components(conn, dong_ids)
                    criteria = self._fetch_criteria(conn, dong_ids)
                    matched = [
                        _dong_from_row(
                            row,
                            comps.get(str(row["dong_id"]), []),
                            criteria.get(str(row["dong_id"]), []),
                            khop_theo_ten=False,
                        )
                        for row in code_rows
                    ]
                elif unmapped_count > 0:
                    name_keys = ingredient.name_keys()
                    if name_keys:
                        unmapped_rows = list(
                            conn.execute(
                                _SQL_DONG_UNMAPPED,
                                (active_doc.van_ban_id,),
                            ).fetchall()
                        )
                        name_rows = [
                            row
                            for row in unmapped_rows
                            if normalize_key(str(row["ten_hoat_chat_van_ban"])) in name_keys
                        ]
                        dong_ids = [str(row["dong_id"]) for row in name_rows]
                        criteria = self._fetch_criteria(conn, dong_ids)
                        matched = [
                            _dong_from_row(
                                row,
                                [],
                                criteria.get(str(row["dong_id"]), []),
                                khop_theo_ten=True,
                            )
                            for row in name_rows
                        ]

                rule_rows = list(conn.execute(_SQL_QUY_DINH_CHUNG).fetchall())
                quy_dinh = [
                    QuyDinhChung(
                        ma=str(row["ma"]),
                        noi_dung=str(row["noi_dung"]),
                        can_cu=str(row["can_cu"]),
                        ap_dung=row["ap_dung"],
                    )
                    for row in rule_rows
                ]
        except psycopg.errors.UndefinedTable:
            raise BhytChuaNapError("Bảng danh mục BHYT chưa được khởi tạo.") from None
        except psycopg.Error:
            raise DatabaseReadError("Không đọc được dữ liệu BHYT từ cơ sở dữ liệu.") from None

        don_chat, phoi_hop = _split_don_chat_phoi_hop(matched)
        result = TraCuuBHYT(
            hoat_chat_id=ingredient.hoat_chat_id,
            ten_hien_thi=ingredient.ten_hien_thi,
            van_ban=active_doc,
            thuoc_danh_muc=bool(don_chat or phoi_hop),
            so_dong_chua_anh_xa=unmapped_count,
            don_chat=don_chat,
            phoi_hop=phoi_hop,
            quy_dinh_chung=quy_dinh,
            ghi_chu_ty_le=GHI_CHU_TY_LE,
            mien_tru=MIEN_TRU_BHYT,
        )
        self._set_cached_tra_cuu(hoat_chat_id, result, gen)
        return result

    def van_ban(self) -> DanhSachVanBanBHYT:
        """Lấy văn bản danh mục BHYT đang áp dụng và các văn bản khác trên PostgreSQL."""
        cached, gen = self._get_cached_van_ban()
        if cached is not None:
            return cached
        try:
            with self._open_connection() as conn:
                active_doc, others = self._fetch_active_docs(conn)
        except psycopg.errors.UndefinedTable:
            raise BhytChuaNapError("Bảng danh mục BHYT chưa được khởi tạo.") from None
        except psycopg.Error:
            raise DatabaseReadError("Không đọc được dữ liệu BHYT từ cơ sở dữ liệu.") from None
        result = DanhSachVanBanBHYT(dang_dung=active_doc, khac=others)
        self._set_cached_van_ban(result, gen)
        return result


def _resolve_path(raw_path: str) -> Path:
    path = Path(raw_path)
    return path if path.is_absolute() else _ROOT / path


def _has_database_url(settings: Settings) -> bool:
    try:
        return bool(get_secret(settings.database.url_env).strip())
    except ConfigError:
        return False


def resolve_bhyt_mode(settings: Settings) -> Literal["file", "db"]:
    """Chọn chế độ đọc file hay db theo `bhyt.nguon`, `KB_SOURCE` và sự tồn tại của tệp."""
    nguon = settings.bhyt.nguon
    if nguon == "file":
        return "file"
    if nguon == "db":
        return "db"
    kb_source = settings.app.kb_source
    if kb_source == "file":
        return "file"
    if kb_source == "db":
        return "db"
    danh_muc_path = _resolve_path(settings.bhyt.danh_muc_tep)
    if danh_muc_path.is_file():
        return "file"
    if _has_database_url(settings):
        return "db"
    return "file"


def build_bhyt_store(settings: Settings | None = None) -> BhytStore:
    """Dựng thực thể `FileBhytStore` hoặc `PgBhytStore` theo cấu hình hiện hành."""
    active_settings = load_settings() if settings is None else settings
    mode = resolve_bhyt_mode(active_settings)
    if mode == "db":
        url_env = active_settings.database.url_env

        def _get_url() -> str:
            try:
                url = get_secret(url_env).strip()
            except ConfigError as exc:
                raise DatabaseReadError("Chưa cấu hình kết nối cơ sở dữ liệu.") from exc
            if not url:
                raise DatabaseReadError("Chưa cấu hình kết nối cơ sở dữ liệu.")
            return url

        return PgBhytStore(
            db_url_getter=_get_url,
            cache_ttl_seconds=active_settings.bhyt.bo_dem_giay,
            ten_goi_khac_path=_resolve_path(active_settings.bhyt.ten_goi_khac_tep),
        )
    return FileBhytStore(
        _resolve_path(active_settings.bhyt.danh_muc_tep),
        _resolve_path(active_settings.bhyt.quy_dinh_chung_tep),
        tieu_chi_dir=_resolve_path(active_settings.bhyt.thu_muc_tieu_chi),
        ten_goi_khac_path=_resolve_path(active_settings.bhyt.ten_goi_khac_tep),
    )


_STORE_LOCK = Lock()
_STORE_KEY: tuple[str, str, str, str, str, str, int] | None = None
_STORE_INSTANCE: BhytStore | None = None
_CO_SO_KEY: tuple[str, int, int] | None = None
_CO_SO_INSTANCE: CoSoBHYT | None = None


def clear_bhyt_cache() -> None:
    """Xoá bộ nhớ đệm kho BHYT và cấu hình cơ sở dùng chung."""
    global _STORE_KEY, _STORE_INSTANCE, _CO_SO_KEY, _CO_SO_INSTANCE
    with _STORE_LOCK:
        if isinstance(_STORE_INSTANCE, (FileBhytStore, PgBhytStore)):
            _STORE_INSTANCE.clear_cache()
        _STORE_KEY = None
        _STORE_INSTANCE = None
        _CO_SO_KEY = None
        _CO_SO_INSTANCE = None


register_cache_clear(clear_bhyt_cache)


def get_co_so_bhyt(settings: Settings | None = None) -> CoSoBHYT:
    """Đọc và đệm cấu hình cơ sở BHYT theo `bhyt.co_so`; thiếu tệp ném BhytChuaNapError."""
    global _CO_SO_KEY, _CO_SO_INSTANCE
    active_settings = load_settings() if settings is None else settings
    path = _resolve_path(active_settings.bhyt.co_so)
    try:
        stat = path.stat()
    except OSError as exc:
        with _STORE_LOCK:
            _CO_SO_KEY = None
            _CO_SO_INSTANCE = None
        raise BhytChuaNapError("Chưa có tệp cấu hình cơ sở BHYT.") from exc
    key = (str(path), stat.st_mtime_ns, stat.st_size)
    with _STORE_LOCK:
        if _CO_SO_INSTANCE is not None and _CO_SO_KEY == key:
            return _CO_SO_INSTANCE
    loaded = load_co_so_bhyt(path)
    with _STORE_LOCK:
        _CO_SO_KEY = key
        _CO_SO_INSTANCE = loaded
    return loaded


def get_bhyt_store(settings: Settings | None = None) -> BhytStore:
    """Lấy kho BHYT dùng chung theo cấu hình, tự tạo lại khi đổi chế độ hoặc đường dẫn."""
    global _STORE_KEY, _STORE_INSTANCE
    active_settings = load_settings() if settings is None else settings
    mode = resolve_bhyt_mode(active_settings)
    key = (
        mode,
        str(_resolve_path(active_settings.bhyt.danh_muc_tep)),
        str(_resolve_path(active_settings.bhyt.quy_dinh_chung_tep)),
        str(_resolve_path(active_settings.bhyt.thu_muc_tieu_chi)),
        str(_resolve_path(active_settings.bhyt.ten_goi_khac_tep)),
        active_settings.database.url_env,
        active_settings.bhyt.bo_dem_giay,
    )
    with _STORE_LOCK:
        if _STORE_INSTANCE is not None and _STORE_KEY == key:
            return _STORE_INSTANCE
        instance = build_bhyt_store(active_settings)
        _STORE_KEY = key
        _STORE_INSTANCE = instance
        return instance
