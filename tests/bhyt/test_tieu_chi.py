"""Kiểm thử cấu hình cơ sở BHYT, bộ đọc/gộp tiêu chí YAML, nạp DB và SQL B4."""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date
from pathlib import Path
from typing import Any

import pytest
import yaml
from pydantic import ValidationError

from app.bhyt import nap
from app.bhyt.models import BanGhiDanhMucBHYT
from app.bhyt.store import (
    BhytChuaNapError,
    FileBhytStore,
    IngredientInfo,
    PgBhytStore,
    load_co_so_bhyt,
)
from app.bhyt.tieu_chi import TieuChiError, load_tieu_chi_dir, load_tieu_chi_file, merge_tieu_chi
from tests.bhyt.test_nap import _RecordingLoaderConnection
from tests.bhyt.test_store import FIXTURE_PATH, QUY_DINH_PATH, SAMPLE_CATALOG

ROOT = Path(__file__).resolve().parents[2]
CO_SO_PATH = ROOT / "config/bhyt/co_so.yaml"
REAL_DANH_MUC = ROOT / "data/kb_curated/bhyt/danh_muc.jsonl"
REAL_TIEU_CHI_DIR = ROOT / "data/kb_curated/bhyt/tieu_chi"
SQL_B4_PATH = ROOT / "db/bhyt_b4.sql"


def test_load_co_so_bhyt_valid_missing_and_extra_field(tmp_path: Path) -> None:
    co_so = load_co_so_bhyt(CO_SO_PATH)
    assert co_so.ma_co_so == "BVX-GIA-LAP"
    assert co_so.la_gia_lap is True
    assert "giả lập" in co_so.ten_hien_thi.lower()
    assert co_so.hang == "I"
    assert co_so.ma_hang_danh_muc == "DB_I"
    assert co_so.loai_benh_vien == "da_khoa"
    assert "co_xuong_khop" in co_so.danh_sach_khoa
    assert co_so.cua_so_xet_nghiem_ngay_mac_dinh == 7
    assert co_so.xet_nghiem_sau_khi_dung_gio == 6

    with pytest.raises(BhytChuaNapError):
        load_co_so_bhyt(tmp_path / "khong_ton_tai.yaml")

    bad_yaml = tmp_path / "co_so_sai.yaml"
    raw = yaml.safe_load(CO_SO_PATH.read_text(encoding="utf-8"))
    raw["truong_la"] = "khong_cho_phep"
    bad_yaml.write_text(yaml.safe_dump(raw, allow_unicode=True), encoding="utf-8")
    with pytest.raises(ValidationError):
        load_co_so_bhyt(bad_yaml)


def _sample_record(
    dong_id: str = "TT-20-2022:PL1:463:1",
    note: str | None = "Quỹ BHYT thanh toán tỷ lệ 70% với albumin máu ≤ 2,5 g/dl hoặc sốc.",
) -> BanGhiDanhMucBHYT:
    return BanGhiDanhMucBHYT(
        dong_id=dong_id,
        phu_luc="I",
        stt=463,
        thu_tu_dong=1,
        ten_hoat_chat_van_ban="Albumin",
        la_phoi_hop=False,
        thanh_phan=[{"hoat_chat_id": "albumin", "ten": "Albumin", "cach_khop": "tu_dong"}],
        duong_dung_van_ban="Tiêm truyền",
        nhom_duong_dung=["tiem"],
        noi_dung_cho_phep={"hang": ["DB_I", "II", "III_IV"]},
        ty_le_thanh_toan=70,
        ghi_chu_nguyen_van=note,
    )


def test_tieu_chi_rejects_non_substring_and_allows_asterisk(tmp_path: Path) -> None:
    bad_file = tmp_path / "phan_01.yaml"
    bad_file.write_text(
        yaml.safe_dump(
            [
                {
                    "dong_id": "TT-20-2022:PL1:463:1",
                    "ten_hoat_chat_van_ban": "Albumin",
                    "ty_le_mac_dinh": 70,
                    "bieu_thuc_dieu_kien": {"tieu_chi": "TT-20-2022:PL1:463:1:TC1"},
                    "tieu_chi": [
                        {
                            "tieu_chi_id": "TT-20-2022:PL1:463:1:TC1",
                            "loai": "xet_nghiem_nguong",
                            "mo_ta": "Albumin máu <= 2,5 g/dl",
                            "doan_nguyen_van": "đoạn văn không tồn tại trong nguyên văn",
                            "tham_so": {
                                "ma_xet_nghiem": "albumin",
                                "toan_tu": "<=",
                                "gia_tri": 2.5,
                                "don_vi": "g/dl",
                            },
                            "may_kiem_duoc": True,
                            "nguon_bang_chung": "xet_nghiem",
                            "trang_thai": "cho_duoc_si_duyet",
                        }
                    ],
                }
            ],
            allow_unicode=True,
        ),
        encoding="utf-8",
    )
    entries = load_tieu_chi_file(bad_file)
    with pytest.raises(TieuChiError, match=r"phan_01\.yaml.*TT-20-2022:PL1:463:1"):
        merge_tieu_chi([_sample_record()], entries)

    # Dấu "(*)" cho phép ngay cả khi ghi chú nguyên văn rỗng.
    star_file = tmp_path / "phan_02.yaml"
    star_file.write_text(
        yaml.safe_dump(
            [
                {
                    "dong_id": "TT-20-2022:PL1:204:1",
                    "ten_hoat_chat_van_ban": "Meropenem",
                    "ty_le_mac_dinh": 100,
                    "bieu_thuc_dieu_kien": {
                        "mien_khi": {"tieu_chi": "TT-20-2022:PL1:204:1:HC0"},
                        "thi": {"tieu_chi": "TT-20-2022:PL1:204:1:HC1"},
                    },
                    "tieu_chi": [
                        {
                            "tieu_chi_id": "TT-20-2022:PL1:204:1:HC0",
                            "loai": "cap_cuu",
                            "mo_ta": "Cấp cứu",
                            "doan_nguyen_van": "(*)",
                            "tham_so": {},
                            "may_kiem_duoc": True,
                            "nguon_bang_chung": "y_lenh",
                            "trang_thai": "cho_duoc_si_duyet",
                        },
                        {
                            "tieu_chi_id": "TT-20-2022:PL1:204:1:HC1",
                            "loai": "hoi_chan",
                            "mo_ta": "Hội chẩn trước khi dùng",
                            "doan_nguyen_van": "(*)",
                            "tham_so": {},
                            "may_kiem_duoc": True,
                            "nguon_bang_chung": "phieu_hoi_chan",
                            "trang_thai": "cho_duoc_si_duyet",
                        },
                    ],
                }
            ],
            allow_unicode=True,
        ),
        encoding="utf-8",
    )
    merged = merge_tieu_chi(
        [_sample_record(dong_id="TT-20-2022:PL1:204:1", note=None)],
        load_tieu_chi_file(star_file),
    )
    assert len(merged[0].tieu_chi) == 2


def test_tieu_chi_rejects_orphan_missing_invalid_key_rank_and_duplicate(tmp_path: Path) -> None:
    def _write(name: str, payload: Any) -> Path:
        path = tmp_path / name
        path.write_text(yaml.safe_dump(payload, allow_unicode=True), encoding="utf-8")
        return path

    # Tiêu chí mồ côi.
    orphan = _write(
        "phan_orphan.yaml",
        [
            {
                "dong_id": "TT-20-2022:PL1:1:1",
                "bieu_thuc_dieu_kien": {"tieu_chi": "TT-20-2022:PL1:1:1:TC1"},
                "tieu_chi": [
                    {
                        "tieu_chi_id": "TT-20-2022:PL1:1:1:TC1",
                        "loai": "cap_cuu",
                        "mo_ta": "Cấp cứu",
                        "doan_nguyen_van": "(*)",
                    },
                    {
                        "tieu_chi_id": "TT-20-2022:PL1:1:1:TC2",
                        "loai": "hoi_chan",
                        "mo_ta": "Mồ côi",
                        "doan_nguyen_van": "(*)",
                    },
                ],
            }
        ],
    )
    with pytest.raises(TieuChiError, match="mồ côi"):
        load_tieu_chi_file(orphan)

    # Cây trỏ tiêu chí chưa khai báo.
    missing = _write(
        "phan_missing.yaml",
        [
            {
                "dong_id": "TT-20-2022:PL1:2:1",
                "bieu_thuc_dieu_kien": {"tieu_chi": "TT-20-2022:PL1:2:1:TC99"},
                "tieu_chi": [],
            }
        ],
    )
    with pytest.raises(TieuChiError, match="chưa khai báo"):
        load_tieu_chi_file(missing)

    # Khoá nút không hợp lệ.
    bad_op = _write(
        "phan_badop.yaml",
        [
            {
                "dong_id": "TT-20-2022:PL1:3:1",
                "bieu_thuc_dieu_kien": {"phep_la": []},
                "tieu_chi": [],
            }
        ],
    )
    with pytest.raises(TieuChiError, match="không hợp lệ"):
        load_tieu_chi_file(bad_op)

    # Mã hạng không hợp lệ.
    bad_rank = _write(
        "phan_badrank.yaml",
        [
            {
                "dong_id": "TT-20-2022:PL1:4:1",
                "bieu_thuc_dieu_kien": {"tat_ca": [], "noi_dung": {"hang": ["HANG_X"]}},
                "tieu_chi": [],
            }
        ],
    )
    with pytest.raises(TieuChiError, match="hang"):
        load_tieu_chi_file(bad_rank)

    # Trùng dong_id giữa hai tệp phan_*.yaml.
    dup_dir = tmp_path / "dup"
    dup_dir.mkdir()
    item = [
        {
            "dong_id": "TT-20-2022:PL1:5:1",
            "bieu_thuc_dieu_kien": None,
            "tieu_chi": [],
        }
    ]
    (dup_dir / "phan_01.yaml").write_text(yaml.safe_dump(item), encoding="utf-8")
    (dup_dir / "phan_02.yaml").write_text(yaml.safe_dump(item), encoding="utf-8")
    with pytest.raises(TieuChiError, match="trùng dong_id"):
        load_tieu_chi_dir(dup_dir)


def test_file_store_nap_db_and_pg_store_preserve_criteria_and_source(tmp_path: Path) -> None:
    tc_dir = tmp_path / "tieu_chi"
    tc_dir.mkdir()
    (tc_dir / "phan_01.yaml").write_text(
        yaml.safe_dump(
            [
                {
                    "dong_id": "TT-20-2022:PL1:463:1",
                    "ten_hoat_chat_van_ban": "Albumin",
                    "ty_le_mac_dinh": 70,
                    "bieu_thuc_dieu_kien": {"tieu_chi": "TT-20-2022:PL1:463:1:TC1"},
                    "tieu_chi": [
                        {
                            "tieu_chi_id": "TT-20-2022:PL1:463:1:TC1",
                            "loai": "xet_nghiem_nguong",
                            "mo_ta": "Albumin máu ≤ 2,5 g/dl",
                            "doan_nguyen_van": "albumin máu ≤ 2,5 g/dl",
                            "tham_so": {
                                "ma_xet_nghiem": "albumin",
                                "toan_tu": "<=",
                                "gia_tri": 2.5,
                                "don_vi": "g/dl",
                                "cua_so_ngay": 7,
                            },
                            "may_kiem_duoc": True,
                            "nguon_bang_chung": "xet_nghiem",
                            "trang_thai": "cho_duoc_si_duyet",
                        }
                    ],
                }
            ],
            allow_unicode=True,
        ),
        encoding="utf-8",
    )

    store = FileBhytStore(
        FIXTURE_PATH,
        QUY_DINH_PATH,
        tieu_chi_dir=tc_dir,
        ingredient_lookup=SAMPLE_CATALOG.get,
    )
    alb_row = store.tra_cuu("albumin").don_chat[0]
    assert alb_row.ty_le_thanh_toan == 70
    assert alb_row.ty_le_mac_dinh == 70
    assert alb_row.bieu_thuc_dieu_kien == {"tieu_chi": "TT-20-2022:PL1:463:1:TC1"}
    assert len(alb_row.tieu_chi) == 1
    assert alb_row.tieu_chi[0].nguon_bang_chung == "xet_nghiem"

    # Kiểm tra nap.load_bhyt_to_db gộp tiêu chí và chèn nguon_bang_chung.
    batch = nap.prepare_bhyt_batch(FIXTURE_PATH, set(SAMPLE_CATALOG))
    conn = _RecordingLoaderConnection()
    loaded = nap.load_bhyt_to_db(
        conn,
        batch.hop_le,
        quy_dinh_chung_path=QUY_DINH_PATH,
        tieu_chi_dir=tc_dir,
    )
    assert loaded == 11
    insert_tc = next(
        (stmt, rows)
        for stmt, rows in conn.committed
        if "INSERT INTO tri_thuc.bhyt_tieu_chi" in stmt
    )
    tc_sql, tc_rows = insert_tc
    assert "nguon_bang_chung" in tc_sql
    assert len(tc_rows) == 1
    assert len(tc_rows[0]) == tc_sql.count("%s")
    assert tc_rows[0][7] == "xet_nghiem"

    # Kiểm tra PgBhytStore đọc lại nguon_bang_chung.
    class _FakePgWithCriteria:
        def execute(self, sql_text: str, params: Any = None) -> Any:
            class _Cur:
                def __init__(self, rows: list[dict[str, Any]]) -> None:
                    self._rows = rows

                def fetchall(self) -> list[dict[str, Any]]:
                    return self._rows

                def fetchone(self) -> dict[str, Any] | None:
                    return self._rows[0] if self._rows else None

            if "FROM tri_thuc.bhyt_van_ban" in sql_text:
                return _Cur(
                    [
                        {
                            "van_ban_id": "TT-20-2022",
                            "so_hieu": "20/2022/TT-BYT",
                            "ngay_ky": date(2022, 12, 31),
                            "hieu_luc_tu": date(2023, 3, 1),
                            "hieu_luc_den": None,
                            "nguon_lay": "HTML",
                            "sha256": "abc",
                            "ngay_lay": date(2026, 12, 2),
                            "dang_dung": True,
                        }
                    ]
                )
            if "COUNT(*) AS n FROM tri_thuc.bhyt_danh_muc_dong WHERE" in sql_text:
                return _Cur([{"n": 1}])
            if "FROM tri_thuc.tra_cuu_hoat_chat" in sql_text:
                return _Cur(
                    [
                        {
                            "hoat_chat_id": "albumin",
                            "ten_inn": "Albumin",
                            "ten_viet": "Albumin",
                        }
                    ]
                )
            if "COUNT(*) AS n FROM tri_thuc.bhyt_danh_muc_dong d" in sql_text:
                return _Cur([{"n": 0}])
            if "AND hc.hoat_chat_id = %s" in sql_text:
                return _Cur(
                    [
                        {
                            "dong_id": "TT-20-2022:PL1:463:1",
                            "phu_luc": "I",
                            "stt": 463,
                            "thu_tu_dong": 1,
                            "nhom_tac_dung": None,
                            "ten_hoat_chat_van_ban": "Albumin",
                            "la_phoi_hop": False,
                            "dang_thay_the": False,
                            "thanh_phan_thieu": [],
                            "duong_dung_van_ban": "Tiêm",
                            "nhom_duong_dung": ["tiem"],
                            "noi_dung_cho_phep": {"hang": ["DB_I"]},
                            "can_hoi_chan": False,
                            "ty_le_thanh_toan": 70,
                            "co_ty_le_theo_nhanh": False,
                            "ty_le_cac_gia_tri": [70],
                            "ghi_chu_nguyen_van": "albumin máu ≤ 2,5 g/dl",
                            "ghi_chu_dung_chung": [],
                            "bieu_thuc_dieu_kien": {"tieu_chi": "TT-20-2022:PL1:463:1:TC1"},
                            "trang_pdf_vbhn15": 37,
                            "do_tin_cay_trich": "html_thu_cap_chua_doi_chieu",
                            "trang_thai": "cho_duoc_si_duyet",
                        }
                    ]
                )
            if "FROM tri_thuc.bhyt_danh_muc_hoat_chat" in sql_text:
                return _Cur(
                    [
                        {
                            "dong_id": "TT-20-2022:PL1:463:1",
                            "hoat_chat_id": "albumin",
                            "ten": "Albumin",
                            "cach_khop": "tu_dong",
                            "do_tin_cay_anh_xa": "tu_dong",
                        }
                    ]
                )
            if "FROM tri_thuc.bhyt_tieu_chi" in sql_text:
                assert "nguon_bang_chung" in sql_text
                return _Cur(
                    [
                        {
                            "tieu_chi_id": "TT-20-2022:PL1:463:1:TC1",
                            "dong_id": "TT-20-2022:PL1:463:1",
                            "loai": "xet_nghiem_nguong",
                            "mo_ta": "Albumin máu ≤ 2,5 g/dl",
                            "doan_nguyen_van": "albumin máu ≤ 2,5 g/dl",
                            "tham_so": {"ma_xet_nghiem": "albumin"},
                            "may_kiem_duoc": True,
                            "nguon_bang_chung": "xet_nghiem",
                            "trang_thai": "cho_duoc_si_duyet",
                        }
                    ]
                )
            if "FROM tri_thuc.bhyt_quy_dinh_chung" in sql_text:
                return _Cur([])
            raise AssertionError(sql_text)

    @contextmanager
    def _open_pg(_url: str) -> Iterator[_FakePgWithCriteria]:
        yield _FakePgWithCriteria()

    pg_store = PgBhytStore(lambda: "postgresql://fake", connection_factory=_open_pg)
    pg_res = pg_store.tra_cuu("albumin")
    assert pg_res.don_chat[0].tieu_chi[0].nguon_bang_chung == "xet_nghiem"


def test_bhyt_b4_sql_is_transactional_idempotent_and_covers_all_types() -> None:
    sql = SQL_B4_PATH.read_text(encoding="utf-8")
    assert "BEGIN;" in sql
    assert "COMMIT;" in sql
    assert "tri_thuc.bhyt_tieu_chi" in sql
    assert "DROP CONSTRAINT" in sql
    assert "ADD CONSTRAINT bhyt_tieu_chi_loai_check CHECK" in sql
    sql_without_comments = "\n".join(
        line for line in sql.splitlines() if not line.lstrip().startswith("--")
    )
    assert not re.search(r"\bGRANT\b", sql_without_comments, re.I)
    for expected in (
        "chan_doan",
        "muc_do_benh",
        "tinh_trang_lam_sang",
        "xet_nghiem_nguong",
        "dau_an_sinh_hoc",
        "chi_so_nguoi_benh",
        "bac_dieu_tri",
        "doi_tuong_nguoi_benh",
        "chi_dinh_theo_tai_lieu",
        "hoi_chan",
        "cap_cuu",
        "khong_may_kiem_duoc",
        "noi_ngoai_tru",
        "chi_dinh_nhieu_nguon",
        "noi_dung_hoac_chuyen_khoa",
        "ty_le",
        "khong_dieu_kien",
    ):
        assert f"'{expected}'" in sql


@pytest.mark.skipif(
    not REAL_TIEU_CHI_DIR.is_dir() or not REAL_DANH_MUC.is_file(),
    reason="Thiếu dữ liệu danh mục hoặc thư mục tiêu chí BHYT thật.",
)
def test_load_all_six_real_tieu_chi_files_and_merge_catalog() -> None:
    files = sorted(REAL_TIEU_CHI_DIR.glob("phan_*.yaml"))
    assert len(files) == 6
    entries = load_tieu_chi_dir(REAL_TIEU_CHI_DIR)
    assert len(entries) == 228
    assert sum(len(entry.tieu_chi) for entry in entries) == 476

    records = [
        BanGhiDanhMucBHYT.model_validate(json.loads(line))
        for line in REAL_DANH_MUC.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    merged = merge_tieu_chi(records, entries)
    assert len(merged) == len(records)

    store = FileBhytStore(
        REAL_DANH_MUC,
        QUY_DINH_PATH,
        tieu_chi_dir=REAL_TIEU_CHI_DIR,
        ingredient_lookup=lambda hid: IngredientInfo(hid, hid, None),
    )
    alb = store.tra_cuu("albumin_human_usp")
    assert alb.don_chat[0].bieu_thuc_dieu_kien is not None
    assert len(alb.don_chat[0].tieu_chi) == 3
