"""Kiểm thử kho đọc BHYT (tệp cục bộ, PostgreSQL giả lập), quy định chung và DDL."""

from __future__ import annotations

import ast
import json
import os
import re
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date
from pathlib import Path
from typing import Any

import psycopg
import pytest
from pydantic import ValidationError

from app.bhyt.models import (
    MAX_DONG_MOI_NHOM,
    MAX_GHI_CHU_KY_TU,
    MAX_THANH_PHAN_THIEU,
    MAX_THANH_PHAN_THIEU_KY_TU,
    BanGhiDanhMucBHYT,
    DongDanhMuc,
)
from app.bhyt.store import (
    BhytChuaNapError,
    FileBhytStore,
    HoatChatKhongTonTaiError,
    IngredientInfo,
    PgBhytStore,
    build_bhyt_store,
    clear_bhyt_cache,
    load_quy_dinh_chung_yaml,
    resolve_bhyt_mode,
)
from app.config.settings import load_settings
from app.db.reader import DatabaseReadError

ROOT = Path(__file__).resolve().parents[2]
FIXTURE_PATH = Path(__file__).resolve().parent / "fixtures/danh_muc_mau.jsonl"
QUY_DINH_PATH = ROOT / "data/kb_curated/bhyt/quy_dinh_chung.yaml"
BHYT_SQL_PATH = ROOT / "db/bhyt.sql"

SAMPLE_CATALOG: dict[str, IngredientInfo] = {
    "albumin": IngredientInfo("albumin", "Albumin", "Albumin"),
    "isosorbide": IngredientInfo("isosorbide", "isosorbide", "Isosorbid"),
    "isosorbide_dinitrate": IngredientInfo(
        "isosorbide_dinitrate",
        "isosorbide dinitrate",
        "Isosorbid dinitrat",
    ),
    "isosorbide_mononitrate": IngredientInfo(
        "isosorbide_mononitrate",
        "isosorbide mononitrate",
        "Isosorbid mononitrat",
    ),
    "levetiracetam": IngredientInfo("levetiracetam", "levetiracetam", "Levetiracetam"),
    "trastuzumab": IngredientInfo("trastuzumab", "trastuzumab", "Trastuzumab"),
    "meropenem": IngredientInfo("meropenem", "meropenem", "Meropenem"),
    "amoxicillin": IngredientInfo("amoxicillin", "amoxicillin", "Amoxicillin"),
    "clavulanic_acid": IngredientInfo("clavulanic_acid", "clavulanic acid", "Acid clavulanic"),
    "sorbitol": IngredientInfo("sorbitol", "sorbitol", "Sorbitol"),
    "glucosamine": IngredientInfo("glucosamine", "glucosamine", "Glucosamin"),
    "gluco_partial": IngredientInfo("gluco_partial", "Gluco", None),
    "thuoc_ngoai_dm": IngredientInfo("thuoc_ngoai_dm", "Example Outside", "Thuốc ngoài danh mục"),
}


def _fixture_store() -> FileBhytStore:
    return FileBhytStore(
        FIXTURE_PATH,
        QUY_DINH_PATH,
        ingredient_lookup=SAMPLE_CATALOG.get,
    )


def test_file_store_splits_single_and_combo_and_preserves_fields() -> None:
    store = _fixture_store()

    amox = store.tra_cuu("amoxicillin")
    assert amox.thuoc_danh_muc is True
    assert amox.so_dong_chua_anh_xa == 1
    assert [row.dong_id for row in amox.don_chat] == ["TT-20-2022:PL1:168:1"]
    assert [row.dong_id for row in amox.phoi_hop] == ["TT-20-2022:PL1:169:1"]
    assert amox.phoi_hop[0].la_phoi_hop is True
    assert [tp.hoat_chat_id for tp in amox.phoi_hop[0].thanh_phan] == [
        "amoxicillin",
        "clavulanic_acid",
    ]
    assert "chưa tính mức hưởng của thẻ" in amox.ghi_chu_ty_le
    assert "BHXH" in amox.mien_tru
    assert len(amox.quy_dinh_chung) == 7

    clav = store.tra_cuu("clavulanic_acid")
    assert clav.thuoc_danh_muc is True
    assert clav.don_chat == []
    assert [row.dong_id for row in clav.phoi_hop] == ["TT-20-2022:PL1:169:1"]


def test_file_store_sample_drugs_match_contract_and_default_confidence() -> None:
    store = _fixture_store()

    alb = store.tra_cuu("albumin")
    assert alb.thuoc_danh_muc is True
    assert len(alb.don_chat) == 1
    alb_row = alb.don_chat[0]
    assert alb_row.stt == 463
    assert alb_row.ty_le_thanh_toan == 70
    assert alb_row.ghi_chu_nguyen_van is not None
    assert "≤ 2,5 g/dl" in alb_row.ghi_chu_nguyen_van
    assert alb_row.trang_pdf_vbhn15 == 37
    assert alb_row.thanh_phan[0].do_tin_cay_anh_xa == "can_duyet"
    assert alb_row.khop_theo_ten is False
    assert alb_row.dang_thay_the is False
    assert alb_row.thanh_phan_thieu == []

    iso = store.tra_cuu("isosorbide")
    assert len(iso.don_chat) == 2
    assert iso.phoi_hop == []
    assert all(row.ghi_chu_nguyen_van is None for row in iso.don_chat)
    assert all(row.la_phoi_hop is False for row in iso.don_chat)
    assert all(row.dang_thay_the is True for row in iso.don_chat)
    assert all(row.thanh_phan_thieu == [] for row in iso.don_chat)
    assert all(len(row.thanh_phan) == 2 for row in iso.don_chat)
    # Dòng 490:1 trong tệp mẫu cố ý bỏ qua do_tin_cay_anh_xa để kiểm mặc định tu_dong.
    assert iso.don_chat[0].thanh_phan[0].do_tin_cay_anh_xa == "tu_dong"
    assert iso.don_chat[1].thanh_phan[0].do_tin_cay_anh_xa == "chac_chan"

    iso_dn = store.tra_cuu("isosorbide_dinitrate")
    assert [row.dong_id for row in iso_dn.don_chat] == [
        "TT-20-2022:PL1:490:1",
        "TT-20-2022:PL1:490:2",
    ]
    assert iso_dn.phoi_hop == []

    sorb = store.tra_cuu("sorbitol")
    assert sorb.thuoc_danh_muc is True
    assert sorb.don_chat == []
    assert [row.dong_id for row in sorb.phoi_hop] == ["TT-20-2022:PL1:146:1"]
    assert sorb.phoi_hop[0].la_phoi_hop is True
    assert sorb.phoi_hop[0].dang_thay_the is False
    assert [tp.hoat_chat_id for tp in sorb.phoi_hop[0].thanh_phan] == ["sorbitol"]
    assert sorb.phoi_hop[0].thanh_phan_thieu == ["than hoạt"]

    lev = store.tra_cuu("levetiracetam")
    assert len(lev.don_chat) == 2
    assert lev.don_chat[0].ghi_chu_nguyen_van is None
    assert lev.don_chat[1].ghi_chu_nguyen_van is not None
    assert "tâm thần" in lev.don_chat[1].ghi_chu_nguyen_van

    tras = store.tra_cuu("trastuzumab")
    assert len(tras.don_chat) == 1
    assert tras.don_chat[0].co_ty_le_theo_nhanh is True
    assert tras.don_chat[0].ty_le_thanh_toan is None
    assert tras.don_chat[0].ty_le_cac_gia_tri == [60, 50]

    mero = store.tra_cuu("meropenem")
    assert len(mero.don_chat) == 1
    assert mero.don_chat[0].can_hoi_chan is True


def test_file_store_name_fallback_exact_only_and_not_in_catalog() -> None:
    store = _fixture_store()

    gluc = store.tra_cuu("glucosamine")
    assert gluc.thuoc_danh_muc is True
    assert len(gluc.don_chat) == 1
    assert gluc.don_chat[0].dong_id == "TT-20-2022:PL1:80:1"
    assert gluc.don_chat[0].khop_theo_ten is True
    assert gluc.so_dong_chua_anh_xa == 1

    partial = store.tra_cuu("gluco_partial")
    assert partial.thuoc_danh_muc is False
    assert partial.don_chat == []
    assert partial.phoi_hop == []
    assert partial.so_dong_chua_anh_xa == 1

    outside = store.tra_cuu("thuoc_ngoai_dm")
    assert outside.thuoc_danh_muc is False
    assert outside.don_chat == []
    assert outside.phoi_hop == []
    assert outside.so_dong_chua_anh_xa == 1


def test_unmapped_name_match_follows_la_phoi_hop_and_model_bounds(tmp_path: Path) -> None:
    combo_unmapped = BanGhiDanhMucBHYT(
        dong_id="TT-20-2022:PL1:901:1",
        phu_luc="I",
        stt=901,
        thu_tu_dong=1,
        ten_hoat_chat_van_ban="Hon hop A + B",
        la_phoi_hop=True,
        thanh_phan=[],
        thanh_phan_thieu=["A", "B"],
        duong_dung_van_ban="Uống",
        nhom_duong_dung=["uong"],
        ty_le_thanh_toan=100,
    )
    data_file = tmp_path / "unmapped_combo.jsonl"
    data_file.write_text(combo_unmapped.model_dump_json() + "\n", encoding="utf-8")
    store = FileBhytStore(
        data_file,
        QUY_DINH_PATH,
        ingredient_lookup={
            "hon_hop_ab": IngredientInfo("hon_hop_ab", "Hon hop A + B", None),
        }.get,
    )
    res = store.tra_cuu("hon_hop_ab")
    assert res.don_chat == []
    assert len(res.phoi_hop) == 1
    assert res.phoi_hop[0].khop_theo_ten is True
    assert res.phoi_hop[0].thanh_phan_thieu == ["A", "B"]

    base_row: dict[str, Any] = {
        "dong_id": "TT-20-2022:PL1:902:1",
        "phu_luc": "I",
        "stt": 902,
        "thu_tu_dong": 1,
        "ten_hoat_chat_van_ban": "Mẫu",
    }
    ok_row = DongDanhMuc.model_validate(base_row)
    assert ok_row.dang_thay_the is False
    assert ok_row.thanh_phan_thieu == []

    with pytest.raises(ValidationError):
        DongDanhMuc.model_validate(
            {**base_row, "thanh_phan_thieu": ["x"] * (MAX_THANH_PHAN_THIEU + 1)}
        )
    with pytest.raises(ValidationError):
        DongDanhMuc.model_validate(
            {**base_row, "thanh_phan_thieu": ["a" * (MAX_THANH_PHAN_THIEU_KY_TU + 1)]}
        )


def test_file_store_missing_file_empty_file_and_unknown_ingredient(tmp_path: Path) -> None:
    missing_store = FileBhytStore(
        tmp_path / "khong_ton_tai.jsonl",
        QUY_DINH_PATH,
        ingredient_lookup=SAMPLE_CATALOG.get,
    )
    with pytest.raises(BhytChuaNapError):
        missing_store.tra_cuu("albumin")
    with pytest.raises(BhytChuaNapError):
        missing_store.van_ban()

    empty_file = tmp_path / "rong.jsonl"
    empty_file.write_text("\n   \n", encoding="utf-8")
    empty_store = FileBhytStore(empty_file, QUY_DINH_PATH, ingredient_lookup=SAMPLE_CATALOG.get)
    with pytest.raises(BhytChuaNapError):
        empty_store.tra_cuu("albumin")

    with pytest.raises(HoatChatKhongTonTaiError):
        _fixture_store().tra_cuu("khong_co_ma_nay")


def test_file_store_truncates_long_note_and_caps_group_size(tmp_path: Path) -> None:
    long_note = "A" * (MAX_GHI_CHU_KY_TU + 250)
    lines: list[str] = []
    for idx in range(1, 56):
        rec = BanGhiDanhMucBHYT(
            dong_id=f"TT-20-2022:PL1:{idx}:1",
            phu_luc="I",
            stt=idx,
            thu_tu_dong=1,
            ten_hoat_chat_van_ban="Albumin",
            la_phoi_hop=False,
            thanh_phan=[{"hoat_chat_id": "albumin", "ten": "Albumin", "cach_khop": "tu_dong"}],
            duong_dung_van_ban="Tiêm",
            nhom_duong_dung=["tiem"],
            ty_le_thanh_toan=100,
            ghi_chu_nguyen_van=long_note if idx == 1 else None,
        )
        lines.append(rec.model_dump_json())
    for idx in range(1, 54):
        combo = BanGhiDanhMucBHYT(
            dong_id=f"TT-20-2022:PL1:{100 + idx}:1",
            phu_luc="I",
            stt=100 + idx,
            thu_tu_dong=1,
            ten_hoat_chat_van_ban="Albumin + chất khác",
            la_phoi_hop=True,
            thanh_phan=[
                {"hoat_chat_id": "albumin", "ten": "Albumin", "cach_khop": "tu_dong"},
                {"hoat_chat_id": "amoxicillin", "ten": "Amoxicillin", "cach_khop": "tu_dong"},
            ],
            duong_dung_van_ban="Tiêm",
            nhom_duong_dung=["tiem"],
            ty_le_thanh_toan=100,
        )
        lines.append(combo.model_dump_json())

    data_file = tmp_path / "nhieu_dong.jsonl"
    data_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
    store = FileBhytStore(data_file, QUY_DINH_PATH, ingredient_lookup=SAMPLE_CATALOG.get)
    res = store.tra_cuu("albumin")
    assert len(res.don_chat) == MAX_DONG_MOI_NHOM
    assert len(res.phoi_hop) == MAX_DONG_MOI_NHOM
    assert res.don_chat[0].ghi_chu_nguyen_van is not None
    assert len(res.don_chat[0].ghi_chu_nguyen_van) == MAX_GHI_CHU_KY_TU


def test_van_ban_and_quy_dinh_chung_yaml() -> None:
    rules, extra_doc = load_quy_dinh_chung_yaml(QUY_DINH_PATH)
    expected_codes = {
        "chi_dinh_bon_nguon",
        "cap_cuu_khong_thay_the",
        "khong_thanh_toan_rieng",
        "muoi_dong_phan",
        "dau_sao_hoi_chan",
        "dieu_kien_co_so_cot_ghi_chu",
        "thuoc_ung_thu",
    }
    assert {rule.ma for rule in rules} == expected_codes
    assert all("TT 37/2024" in rule.can_cu for rule in rules)
    assert extra_doc is not None and extra_doc.van_ban_id == "TT-37-2024"

    docs = _fixture_store().van_ban()
    assert docs.dang_dung.van_ban_id == "TT-20-2022"
    assert docs.dang_dung.so_hieu == "20/2022/TT-BYT"
    assert any(doc.van_ban_id == "TT-37-2024" for doc in docs.khac)


def test_resolve_bhyt_mode_follows_config_and_kb_source(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("BHYT_SOURCE", "file")
    assert resolve_bhyt_mode(load_settings("test")) == "file"

    monkeypatch.setenv("BHYT_SOURCE", "db")
    assert resolve_bhyt_mode(load_settings("test")) == "db"

    monkeypatch.setenv("BHYT_SOURCE", "auto")
    monkeypatch.setenv("KB_SOURCE", "file")
    assert resolve_bhyt_mode(load_settings("test")) == "file"

    monkeypatch.setenv("KB_SOURCE", "db")
    assert resolve_bhyt_mode(load_settings("test")) == "db"


class _FakeCursor:
    def __init__(self, rows: list[dict[str, Any]]) -> None:
        self._rows = rows

    def fetchall(self) -> list[dict[str, Any]]:
        return list(self._rows)

    def fetchone(self) -> dict[str, Any] | None:
        return self._rows[0] if self._rows else None


class _FakePgConnection:
    """Giả lập kết nối read_pool trả dữ liệu theo câu SQL tham số hoá."""

    def __init__(
        self,
        *,
        van_ban: list[dict[str, Any]],
        hoat_chat: dict[str, dict[str, Any]],
        dong: list[dict[str, Any]],
        links: list[dict[str, Any]],
        quy_dinh: list[dict[str, Any]],
    ) -> None:
        self.van_ban = van_ban
        self.hoat_chat = hoat_chat
        self.dong = dong
        self.links = links
        self.quy_dinh = quy_dinh
        self.executed: list[tuple[str, Any]] = []

    def execute(self, sql_text: str, params: Any = None) -> _FakeCursor:
        self.executed.append((sql_text, params))
        if "FROM tri_thuc.bhyt_van_ban" in sql_text:
            return _FakeCursor(self.van_ban)
        if "COUNT(*) AS n FROM tri_thuc.bhyt_danh_muc_dong WHERE van_ban_id" in sql_text:
            doc_id = params[0]
            count = sum(1 for row in self.dong if row["van_ban_id"] == doc_id)
            return _FakeCursor([{"n": count}])
        if "FROM tri_thuc.tra_cuu_hoat_chat" in sql_text:
            row = self.hoat_chat.get(params[0])
            return _FakeCursor([row] if row else [])
        if "COUNT(*) AS n FROM tri_thuc.bhyt_danh_muc_dong d" in sql_text:
            doc_id = params[0]
            mapped_ids = {item["dong_id"] for item in self.links}
            count = sum(
                1
                for row in self.dong
                if row["van_ban_id"] == doc_id and row["dong_id"] not in mapped_ids
            )
            return _FakeCursor([{"n": count}])
        if "AND hc.hoat_chat_id = %s" in sql_text:
            doc_id, hid = params
            matched_ids = {item["dong_id"] for item in self.links if item["hoat_chat_id"] == hid}
            return _FakeCursor(
                [
                    row
                    for row in self.dong
                    if row["van_ban_id"] == doc_id and row["dong_id"] in matched_ids
                ]
            )
        if "AND d.dong_id = ANY(%s)" in sql_text:
            doc_id, ids = params
            return _FakeCursor(
                [row for row in self.dong if row["van_ban_id"] == doc_id and row["dong_id"] in ids]
            )
        if "AND NOT EXISTS" in sql_text and "FROM tri_thuc.bhyt_danh_muc_dong d" in sql_text:
            doc_id = params[0]
            mapped_ids = {item["dong_id"] for item in self.links}
            return _FakeCursor(
                [
                    row
                    for row in self.dong
                    if row["van_ban_id"] == doc_id and row["dong_id"] not in mapped_ids
                ]
            )
        if "FROM tri_thuc.bhyt_danh_muc_hoat_chat hc" in sql_text:
            dong_ids = set(params[0])
            return _FakeCursor([item for item in self.links if item["dong_id"] in dong_ids])
        if "FROM tri_thuc.bhyt_tieu_chi" in sql_text:
            return _FakeCursor([])
        if "FROM tri_thuc.bhyt_quy_dinh_chung" in sql_text:
            return _FakeCursor(self.quy_dinh)
        raise AssertionError(f"Truy vấn bất ngờ: {sql_text}")


def test_pg_store_with_fake_connection_handles_code_name_and_empty() -> None:
    dong_rows: list[dict[str, Any]] = []
    link_rows: list[dict[str, Any]] = []
    for raw_line in FIXTURE_PATH.read_text(encoding="utf-8").splitlines():
        item = json.loads(raw_line)
        dong_rows.append(item)
        for idx, tp in enumerate(item.get("thanh_phan", []), start=1):
            link_rows.append(
                {
                    "dong_id": item["dong_id"],
                    "hoat_chat_id": tp["hoat_chat_id"],
                    "ten": tp.get("ten", tp["hoat_chat_id"]),
                    "cach_khop": tp.get("cach_khop", "tu_dong"),
                    "do_tin_cay_anh_xa": tp.get("do_tin_cay_anh_xa"),
                    "thu_tu": idx,
                }
            )

    fake_conn = _FakePgConnection(
        van_ban=[
            {
                "van_ban_id": "TT-20-2022",
                "so_hieu": "20/2022/TT-BYT",
                "ngay_ky": date(2022, 12, 31),
                "hieu_luc_tu": date(2023, 3, 1),
                "hieu_luc_den": None,
                "nguon_lay": "Bảng HTML thứ cấp",
                "sha256": "abc",
                "ngay_lay": date(2026, 12, 2),
                "dang_dung": True,
            }
        ],
        hoat_chat={
            hid: {
                "hoat_chat_id": info.hoat_chat_id,
                "ten_inn": info.ten_inn,
                "ten_viet": info.ten_viet,
            }
            for hid, info in SAMPLE_CATALOG.items()
        },
        dong=dong_rows,
        links=link_rows,
        quy_dinh=[
            {
                "ma": "chi_dinh_bon_nguon",
                "noi_dung": "Chỉ định phù hợp bốn tài liệu.",
                "can_cu": "TT 37/2024, Điều 8, khoản 3",
                "ap_dung": "luu_y",
            }
        ],
    )

    @contextmanager
    def open_fake(url: str) -> Iterator[_FakePgConnection]:
        assert url == "postgresql://fake"
        yield fake_conn

    pg_store = PgBhytStore(lambda: "postgresql://fake", connection_factory=open_fake)

    alb = pg_store.tra_cuu("albumin")
    assert alb.thuoc_danh_muc is True
    assert alb.don_chat[0].ty_le_thanh_toan == 70
    assert alb.don_chat[0].thanh_phan[0].do_tin_cay_anh_xa == "can_duyet"
    assert alb.don_chat[0].dang_thay_the is False
    assert alb.don_chat[0].thanh_phan_thieu == []
    assert alb.so_dong_chua_anh_xa == 1

    iso = pg_store.tra_cuu("isosorbide")
    assert len(iso.don_chat) == 2
    assert iso.phoi_hop == []
    assert all(row.dang_thay_the is True for row in iso.don_chat)

    sorb = pg_store.tra_cuu("sorbitol")
    assert sorb.don_chat == []
    assert [row.dong_id for row in sorb.phoi_hop] == ["TT-20-2022:PL1:146:1"]
    assert sorb.phoi_hop[0].thanh_phan_thieu == ["than hoạt"]

    gluc = pg_store.tra_cuu("glucosamine")
    assert gluc.thuoc_danh_muc is True
    assert gluc.don_chat[0].khop_theo_ten is True

    row_select_sqls = [sql for sql, _ in fake_conn.executed if "SELECT d.dong_id," in sql]
    assert len(row_select_sqls) >= 2
    assert all("d.dang_thay_the" in sql and "d.thanh_phan_thieu" in sql for sql in row_select_sqls)

    outside = pg_store.tra_cuu("thuoc_ngoai_dm")
    assert outside.thuoc_danh_muc is False
    assert outside.so_dong_chua_anh_xa == 1

    with pytest.raises(HoatChatKhongTonTaiError):
        pg_store.tra_cuu("khong_ton_tai")

    docs = pg_store.van_ban()
    assert docs.dang_dung.van_ban_id == "TT-20-2022"

    # Bảng rỗng -> BhytChuaNapError (sau khi xoá bộ đệm tra cứu).
    fake_conn.dong = []
    pg_store.clear_cache()
    with pytest.raises(BhytChuaNapError):
        pg_store.tra_cuu("albumin")


def _make_fake_pg_connection() -> _FakePgConnection:
    dong_rows: list[dict[str, Any]] = []
    link_rows: list[dict[str, Any]] = []
    for raw_line in FIXTURE_PATH.read_text(encoding="utf-8").splitlines():
        item = json.loads(raw_line)
        dong_rows.append(item)
        for idx, tp in enumerate(item.get("thanh_phan", []), start=1):
            link_rows.append(
                {
                    "dong_id": item["dong_id"],
                    "hoat_chat_id": tp["hoat_chat_id"],
                    "ten": tp.get("ten", tp["hoat_chat_id"]),
                    "cach_khop": tp.get("cach_khop", "tu_dong"),
                    "do_tin_cay_anh_xa": tp.get("do_tin_cay_anh_xa"),
                    "thu_tu": idx,
                }
            )
    return _FakePgConnection(
        van_ban=[
            {
                "van_ban_id": "TT-20-2022",
                "so_hieu": "20/2022/TT-BYT",
                "ngay_ky": date(2022, 12, 31),
                "hieu_luc_tu": date(2023, 3, 1),
                "hieu_luc_den": None,
                "nguon_lay": "Bảng HTML thứ cấp",
                "sha256": "abc",
                "ngay_lay": date(2026, 12, 2),
                "dang_dung": True,
            }
        ],
        hoat_chat={
            hid: {
                "hoat_chat_id": info.hoat_chat_id,
                "ten_inn": info.ten_inn,
                "ten_viet": info.ten_viet,
            }
            for hid, info in SAMPLE_CATALOG.items()
        },
        dong=dong_rows,
        links=link_rows,
        quy_dinh=[],
    )


def test_dong_theo_id_file_and_pg_preserve_rows_and_use_bounded_cache(tmp_path: Path) -> None:
    fake = _make_fake_pg_connection()
    now = [10.0]
    opens = []
    fail = [False]

    @contextmanager
    def open_fake(url: str) -> Iterator[_FakePgConnection]:
        opens.append(url)
        if fail[0]:
            raise psycopg.OperationalError("Lỗi giả lập")
        yield fake

    pg = PgBhytStore(
        lambda: "offline",
        connection_factory=open_fake,
        cache_ttl_seconds=5,
        max_cache_items=1,
        clock=lambda: now[0],
    )
    file = _fixture_store()
    albumin = "TT-20-2022:PL1:463:1"
    combo = "TT-20-2022:PL1:169:1"
    assert pg.dong_theo_id([]) == [] and not opens
    first = pg.dong_theo_id([albumin, albumin])
    assert first == file.dong_theo_id([albumin])
    assert first[0].khop_theo_ten is True
    first[0].thanh_phan.clear()
    assert pg.dong_theo_id([albumin])[0].thanh_phan
    assert len(opens) == 1
    assert len(pg.dong_theo_id([combo])[0].thanh_phan) == 2
    pg.dong_theo_id([albumin])
    assert len(opens) == 3
    now[0] = 16.0
    pg.dong_theo_id([albumin])
    assert len(opens) == 4
    pg.clear_cache()
    pg.dong_theo_id([albumin])
    assert len(opens) == 5
    fail[0] = True
    for _ in range(2):
        with pytest.raises(DatabaseReadError):
            pg.dong_theo_id([combo])
    assert len(opens) == 7
    attack = "x'); DROP TABLE tri_thuc.bhyt_danh_muc_dong; --"
    fail[0] = False
    assert pg.dong_theo_id([attack]) == []
    query, params = next((q, p) for q, p in reversed(fake.executed) if "d.dong_id = ANY" in q)
    assert attack not in query and params == ("TT-20-2022", [attack])


def test_missing_alias_file_keeps_previous_behavior(tmp_path: Path) -> None:
    store = FileBhytStore(FIXTURE_PATH, ten_goi_khac_path=tmp_path / "absent.yaml")
    assert store.ten_goi_khac == ()
    assert store.dong_theo_id(["TT-20-2022:PL1:463:1"])[0].stt == 463


def test_pg_store_cache_hit_clear_ttl_errors_and_capacity(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake_conn = _make_fake_pg_connection()
    now = [100.0]
    open_calls = [0]
    fail_db = [False]

    @contextmanager
    def open_fake(_url: str) -> Iterator[_FakePgConnection]:
        open_calls[0] += 1
        if fail_db[0]:
            raise psycopg.OperationalError("mat ket noi gia lap")
        yield fake_conn

    pg_store = PgBhytStore(
        lambda: "postgresql://fake",
        connection_factory=open_fake,
        cache_ttl_seconds=600,
        max_cache_items=2,
        clock=lambda: now[0],
    )

    # 1. Gọi tra_cuu hai lần cùng mã -> chỉ mở kết nối một lần.
    first = pg_store.tra_cuu("albumin")
    second = pg_store.tra_cuu("albumin")
    assert first == second
    assert open_calls[0] == 1

    # van_ban cũng được đệm trong cùng TTL.
    doc_1 = pg_store.van_ban()
    doc_2 = pg_store.van_ban()
    assert doc_1 == doc_2
    assert open_calls[0] == 2

    # 2. Sau clear_cache() phải đọc lại từ DB.
    pg_store.clear_cache()
    pg_store.tra_cuu("albumin")
    pg_store.van_ban()
    assert open_calls[0] == 4

    # 3. Lỗi HoatChatKhongTonTaiError và lỗi DB không được đệm.
    with pytest.raises(HoatChatKhongTonTaiError):
        pg_store.tra_cuu("khong_ton_tai")
    with pytest.raises(HoatChatKhongTonTaiError):
        pg_store.tra_cuu("khong_ton_tai")
    assert open_calls[0] == 6

    fail_db[0] = True
    with pytest.raises(DatabaseReadError):
        pg_store.tra_cuu("meropenem")
    with pytest.raises(DatabaseReadError):
        pg_store.tra_cuu("meropenem")
    assert open_calls[0] == 8

    # Sau khi DB hết lỗi, gọi lại thành công và được đệm.
    fail_db[0] = False
    pg_store.tra_cuu("meropenem")
    pg_store.tra_cuu("meropenem")
    assert open_calls[0] == 9

    # 4. Hết TTL (giả đồng hồ) -> đọc lại cả tra_cuu và van_ban.
    now[0] = 699.0
    pg_store.tra_cuu("albumin")
    pg_store.van_ban()
    assert open_calls[0] == 9

    now[0] = 700.0
    pg_store.tra_cuu("albumin")
    pg_store.van_ban()
    assert open_calls[0] == 11

    # 5. Giới hạn số mục (max_cache_items=2): đẩy mục cũ nhất ra khi tràn.
    pg_store.clear_cache()
    open_calls[0] = 0
    pg_store.tra_cuu("albumin")
    pg_store.tra_cuu("meropenem")
    pg_store.tra_cuu("trastuzumab")
    assert open_calls[0] == 3
    # meropenem và trastuzumab còn trong đệm, albumin đã bị đẩy ra.
    pg_store.tra_cuu("meropenem")
    pg_store.tra_cuu("trastuzumab")
    assert open_calls[0] == 3
    pg_store.tra_cuu("albumin")
    assert open_calls[0] == 4

    # 6. Cấu hình mặc định bhyt.bo_dem_giay = 600 và build_bhyt_store truyền vào PgBhytStore.
    monkeypatch.setenv("BHYT_SOURCE", "db")
    settings = load_settings("test")
    assert settings.bhyt.bo_dem_giay == 600
    built = build_bhyt_store(settings)
    assert isinstance(built, PgBhytStore)
    assert built._cache_ttl == 600.0
    clear_bhyt_cache()


def test_bhyt_sql_ddl_and_no_fstring_in_sql_modules() -> None:
    ddl = BHYT_SQL_PATH.read_text(encoding="utf-8")
    tables = (
        "tri_thuc.bhyt_van_ban",
        "tri_thuc.bhyt_danh_muc_dong",
        "tri_thuc.bhyt_danh_muc_hoat_chat",
        "tri_thuc.bhyt_tieu_chi",
        "tri_thuc.bhyt_quy_dinh_chung",
    )
    for table in tables:
        assert f"CREATE TABLE IF NOT EXISTS {table}" in ddl
        assert f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;" in ddl
    assert "REFERENCES tri_thuc.tra_cuu_hoat_chat (hoat_chat_id)" in ddl
    assert "ON tri_thuc.bhyt_danh_muc_hoat_chat (hoat_chat_id)" in ddl
    assert "dang_thay_the boolean NOT NULL DEFAULT false" in ddl
    assert "thanh_phan_thieu text[] NOT NULL DEFAULT '{}'" in ddl
    assert "FROM PUBLIC;" in ddl
    assert "FROM anon" in ddl
    assert "FROM authenticated" in ddl
    assert len(re.findall(r"\bCHECK\s*\(", ddl)) >= 10

    for rel in ("app/bhyt/store.py", "app/bhyt/nap.py"):
        tree = ast.parse((ROOT / rel).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.JoinedStr):
                literal_parts = "".join(
                    part.value
                    for part in node.values
                    if isinstance(part, ast.Constant) and isinstance(part.value, str)
                )
                assert not re.search(
                    r"\b(?:SELECT|INSERT|UPDATE|DELETE|TRUNCATE)\b",
                    literal_parts,
                    re.I,
                ), f"Không được dùng f-string trong SQL tại {rel}"


@pytest.mark.skipif(
    not os.getenv("BHYT_TEST_DB_URL"),
    reason="Thiếu BHYT_TEST_DB_URL; bỏ qua kiểm thử kết nối PostgreSQL thật.",
)
def test_pg_store_live_db_smoke() -> None:
    store = PgBhytStore(lambda: os.environ["BHYT_TEST_DB_URL"])
    docs = store.van_ban()
    assert docs.dang_dung.van_ban_id
