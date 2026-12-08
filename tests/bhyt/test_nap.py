"""Kiểm thử script nạp danh mục BHYT (`app.bhyt.nap`) cho đích tệp và đích DB."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest

from app.bhyt import nap
from app.bhyt.store import FileBhytStore, IngredientInfo
from tests.bhyt.test_store import FIXTURE_PATH, QUY_DINH_PATH, SAMPLE_CATALOG


def _create_sqlite_tra_cuu(path: Path, hoat_chat_ids: list[str]) -> None:
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE hoat_chat (hoat_chat_id TEXT PRIMARY KEY)")
        db.executemany(
            "INSERT INTO hoat_chat (hoat_chat_id) VALUES (?)",
            [(hid,) for hid in hoat_chat_ids],
        )


def test_nap_file_loads_fixture_and_skips_unknown_hoat_chat_ids(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    staging = tmp_path / "staging"
    staging.mkdir()
    extra_unknown = {
        "dong_id": "TT-20-2022:PL1:999:1",
        "van_ban_id": "TT-20-2022",
        "phu_luc": "I",
        "stt": 999,
        "thu_tu_dong": 1,
        "ten_hoat_chat_van_ban": "Hoạt chất lạ",
        "la_phoi_hop": False,
        "thanh_phan": [
            {
                "hoat_chat_id": "ma_khong_ton_tai_999",
                "ten": "Hoạt chất lạ",
                "cach_khop": "tu_dong",
            }
        ],
        "duong_dung_van_ban": "Uống",
        "nhom_duong_dung": ["uong"],
        "noi_dung_cho_phep": {"hang": ["DB_I"]},
        "ty_le_thanh_toan": 100,
    }
    combined = FIXTURE_PATH.read_text(encoding="utf-8") + json.dumps(extra_unknown) + "\n"
    (staging / "danh_muc_pl1.jsonl").write_text(combined, encoding="utf-8")

    tra_cuu_db = tmp_path / "tra_cuu.sqlite"
    _create_sqlite_tra_cuu(tra_cuu_db, list(SAMPLE_CATALOG))
    out_file = tmp_path / "curated/danh_muc.jsonl"

    exit_code = nap.main(
        [
            "--nguon",
            str(staging),
            "--dich",
            "file",
            "--tep-ra",
            str(out_file),
            "--tra-cuu",
            str(tra_cuu_db),
        ]
    )
    assert exit_code == 0
    stdout = capsys.readouterr().out
    assert "TT-20-2022:PL1:999:1" in stdout
    assert "ma_khong_ton_tai_999" in stdout
    assert "Đã nạp 11/12 dòng" in stdout

    loaded_lines = [
        json.loads(line) for line in out_file.read_text(encoding="utf-8").splitlines() if line
    ]
    assert len(loaded_lines) == 11
    assert all(row["dong_id"] != "TT-20-2022:PL1:999:1" for row in loaded_lines)
    # Dòng chưa ánh xạ (thanh_phan=[]) vẫn được giữ lại để đếm so_dong_chua_anh_xa.
    assert any(row["dong_id"] == "TT-20-2022:PL1:80:1" for row in loaded_lines)

    store = FileBhytStore(
        out_file,
        QUY_DINH_PATH,
        ingredient_lookup={
            "albumin": IngredientInfo("albumin", "Albumin", "Albumin"),
            "isosorbide": IngredientInfo("isosorbide", "isosorbide", "Isosorbid"),
            "sorbitol": IngredientInfo("sorbitol", "sorbitol", "Sorbitol"),
        }.get,
    )
    alb_row = store.tra_cuu("albumin").don_chat[0]
    assert alb_row.ty_le_thanh_toan == 70
    assert alb_row.dang_thay_the is False
    assert alb_row.thanh_phan_thieu == []

    iso_res = store.tra_cuu("isosorbide")
    assert len(iso_res.don_chat) == 2
    assert iso_res.phoi_hop == []
    assert iso_res.don_chat[0].dang_thay_the is True
    assert iso_res.don_chat[0].thanh_phan[0].do_tin_cay_anh_xa == "tu_dong"

    sorb_res = store.tra_cuu("sorbitol")
    assert sorb_res.don_chat == []
    assert len(sorb_res.phoi_hop) == 1
    assert sorb_res.phoi_hop[0].thanh_phan_thieu == ["than hoạt"]


def test_prepare_bhyt_batch_rejects_invalid_pydantic_row(tmp_path: Path) -> None:
    bad_file = tmp_path / "danh_muc_pl1.jsonl"
    bad_file.write_text(
        json.dumps(
            {
                "dong_id": "TT-20-2022:PL1:1:1",
                "phu_luc": "III",
                "stt": 1,
                "thu_tu_dong": 1,
                "ten_hoat_chat_van_ban": "Sai phụ lục",
            }
        )
        + "\n",
        encoding="utf-8",
    )
    with pytest.raises(nap.NapBhytError, match="phu_luc"):
        nap.prepare_bhyt_batch(bad_file, set(SAMPLE_CATALOG))


class _RecordingLoaderConnection:
    """Ghi lại câu SQL và giao dịch nạp DB để kiểm tra mà không cần PostgreSQL."""

    def __init__(self, fail_on_substring: str = "") -> None:
        self.fail_on_substring = fail_on_substring
        self.statements: list[tuple[str, Any]] = []
        self.committed: list[tuple[str, Any]] = []

    @contextmanager
    def transaction(self) -> Iterator[None]:
        start_idx = len(self.statements)
        try:
            yield
        except Exception:
            self.committed.clear()
            raise
        else:
            self.committed.extend(self.statements[start_idx:])

    @contextmanager
    def cursor(self) -> Iterator[_RecordingLoaderConnection]:
        yield self

    def execute(self, sql_text: str, params: Any = None) -> _RecordingLoaderConnection:
        self.statements.append((sql_text, params))
        if self.fail_on_substring and self.fail_on_substring in sql_text:
            raise RuntimeError("lỗi chèn giả lập")
        return self

    def executemany(self, sql_text: str, param_rows: Any) -> None:
        rows = list(param_rows)
        self.statements.append((sql_text, rows))
        if self.fail_on_substring and self.fail_on_substring in sql_text:
            raise RuntimeError("lỗi chèn giả lập")


def test_load_bhyt_to_db_deletes_by_van_ban_and_rolls_back_on_error() -> None:
    batch = nap.prepare_bhyt_batch(FIXTURE_PATH, set(SAMPLE_CATALOG))
    assert len(batch.hop_le) == 11
    assert batch.bi_bo == []

    conn = _RecordingLoaderConnection()
    loaded = nap.load_bhyt_to_db(conn, batch.hop_le, quy_dinh_chung_path=QUY_DINH_PATH)
    assert loaded == 11
    assert conn.committed
    sqls = [stmt for stmt, _ in conn.committed]
    assert any("DELETE FROM tri_thuc.bhyt_danh_muc_hoat_chat" in s for s in sqls)
    assert any("DELETE FROM tri_thuc.bhyt_tieu_chi" in s for s in sqls)
    assert any("DELETE FROM tri_thuc.bhyt_danh_muc_dong WHERE van_ban_id = %s" in s for s in sqls)
    assert not any("TRUNCATE" in s for s in sqls)
    insert_dong = next(
        (stmt, rows)
        for stmt, rows in conn.committed
        if "INSERT INTO tri_thuc.bhyt_danh_muc_dong" in stmt
    )
    insert_sql, insert_rows = insert_dong
    assert "dang_thay_the" in insert_sql
    assert "thanh_phan_thieu" in insert_sql
    placeholder_count = insert_sql.count("%s")
    assert all(len(row) == placeholder_count for row in insert_rows)
    rows_by_id = {row[0]: row for row in insert_rows}
    assert rows_by_id["TT-20-2022:PL1:490:1"][8] is True
    assert rows_by_id["TT-20-2022:PL1:490:1"][9] == []
    assert rows_by_id["TT-20-2022:PL1:146:1"][8] is False
    assert rows_by_id["TT-20-2022:PL1:146:1"][9] == ["than hoạt"]
    assert any("INSERT INTO tri_thuc.bhyt_danh_muc_hoat_chat" in s for s in sqls)
    assert any("INSERT INTO tri_thuc.bhyt_quy_dinh_chung" in s for s in sqls)

    failing_conn = _RecordingLoaderConnection(
        fail_on_substring="INSERT INTO tri_thuc.bhyt_danh_muc_hoat_chat"
    )
    with pytest.raises(RuntimeError, match="giả lập"):
        nap.load_bhyt_to_db(failing_conn, batch.hop_le, quy_dinh_chung_path=QUY_DINH_PATH)
    assert failing_conn.committed == []
