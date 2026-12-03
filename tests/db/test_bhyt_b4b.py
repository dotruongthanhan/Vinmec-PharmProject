"""Kiểm ca BHYT, phiếu hội chẩn và nạp riêng thư mục, hoàn toàn ngoại tuyến."""

import re
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import Mock

import psycopg
import pytest

from app.db import cli, reader, sources
from app.domain.loader import load_case

ROOT = Path(__file__).resolve().parents[2]
CASE_IDS = [f"BHYT-{i:02}" for i in range(1, 17)] + ["BHYT-16b"]


def test_bhyt_cases_validate_and_round_trip(monkeypatch: pytest.MonkeyPatch) -> None:
    paths = sorted((ROOT / "data/mock/bhyt").glob("*.json"))
    assert [path.stem for path in paths] == CASE_IDS
    originals = {path.stem: load_case(path) for path in paths}
    with monkeypatch.context() as patch:
        patch.setattr(
            sources, "read_cases", lambda _root: [(path, sources.read_json(path)) for path in paths]
        )
        expected = reader.expected_source_dumps(ROOT)
    batch = sources.prepare_cases(ROOT, thu_muc=("bhyt",))
    assert not batch.rejected
    assert not batch.orphans()
    cases, errors = reader.build_cases(batch.rows)
    assert not errors
    assert [case.ca_id for case in cases] == CASE_IDS
    for case in cases:
        assert reader.comparison_dump(case) == expected[case.ca_id]
        assert case.phieu_hoi_chan == originals[case.ca_id].phieu_hoi_chan
        assert case.y_lenh_cho_duyet == originals[case.ca_id].y_lenh_cho_duyet
        assert {item.loai for item in case.sinh_hieu} >= {"can_nang", "chieu_cao"}
        assert case.chan_doan and case.dien_bien and case.dot_dieu_tri.khoa_dieu_tri
    assert len(cases[7].phieu_hoi_chan) == 1
    assert cases[11].y_lenh_cho_duyet.chi_tiet[0].doi_tuong_thanh_toan == "tu_tuc"


@pytest.mark.parametrize("directory, cases, consultations", [(None, 66, 0), ("bhyt", 17, 1)])
def test_cases_dry_run_never_reads_secret_or_connects(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    directory: str | None,
    cases: int,
    consultations: int,
) -> None:
    def forbidden(*args: object, **kwargs: object) -> None:
        pytest.fail("Không được đọc bí mật hoặc kết nối DB")

    monkeypatch.setattr(cli, "get_secret", forbidden)
    monkeypatch.setattr(psycopg, "connect", forbidden)
    args = ["load", "cases", "--dry-run"]
    if directory is not None:
        args.extend(["--chi-thu-muc", directory])
    assert cli.main(args) == 0
    output = capsys.readouterr().out
    assert f"nghiep_vu.nguoi_benh: {cases}\n" in output
    assert f"nghiep_vu.phieu_hoi_chan: {consultations}\n" in output
    assert "Tổng dòng bị loại: 0" in output


@pytest.mark.parametrize("extra", [["--replace"], ["--chi-thu-muc", "../demo"]])
def test_reject_unsafe_directory_load(extra: list[str]) -> None:
    args = ["load", "cases", "--chi-thu-muc", "bhyt", "--dry-run", *extra]
    with pytest.raises(SystemExit):
        cli.main(args)


def test_optional_bhyt_directory_missing(tmp_path: Path) -> None:
    for name in ("demo", "hoso_gia_lap"):
        folder = tmp_path / "data/mock" / name
        folder.mkdir(parents=True)
        (folder / "case.json").write_text("{}", encoding="utf-8")
    assert len(sources.read_cases(tmp_path)) == 2
    assert sources.read_cases(tmp_path, thu_muc=("bhyt",)) == []


@pytest.mark.parametrize(
    "directories, count, parents",
    [
        (None, 66, {"demo", "hoso_gia_lap"}),
        (("bhyt",), 17, {"bhyt"}),
        (("demo", "bhyt"), 23, {"demo", "bhyt"}),
        ((), 0, set()),
    ],
)
def test_read_cases_selects_only_requested_directories(
    directories: tuple[str, ...] | None, count: int, parents: set[str]
) -> None:
    cases = sources.read_cases(ROOT, thu_muc=directories)
    assert len(cases) == count
    assert {path.parent.name for path, _ in cases} == parents


@pytest.mark.parametrize("directory", ["../demo", "unknown"])
def test_read_cases_rejects_invalid_directories(directory: str) -> None:
    with pytest.raises(sources.SourceError):
        sources.read_cases(ROOT, thu_muc=(directory,))


def test_old_database_missing_consultation_table_uses_savepoint(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    batch = sources.prepare_cases(ROOT, thu_muc=("bhyt",))
    attempts = 0
    aborted = False
    savepoints = 0

    @contextmanager
    def transaction() -> Iterator[None]:
        nonlocal aborted, savepoints
        savepoints += 1
        try:
            yield
        except psycopg.errors.UndefinedTable:
            aborted = False
            raise

    def execute(query: object, params: tuple | None = None) -> Mock:
        nonlocal attempts, aborted
        assert not aborted, "Giao dịch chưa được phục hồi sau UndefinedTable"
        statement = query if isinstance(query, str) else query.as_string()
        table = re.search(r'FROM ([a-z_]+\.[a-z_]+|"[a-z_]+"\."[a-z_]+")', statement)[1]
        table = table.replace('"', "")
        if table == "nghiep_vu.phieu_hoi_chan":
            attempts += 1
            assert savepoints == 1
            aborted = True
            raise psycopg.errors.UndefinedTable("Bảng chưa tồn tại")
        rows = batch.rows[table]
        if params is not None:
            column = re.search(r'WHERE "([a-z_]+)"', statement)[1]
            rows = [row for row in rows if row[column] in params[0]]
        return Mock(fetchall=Mock(return_value=rows))

    connection = Mock(execute=Mock(side_effect=execute), transaction=transaction)

    @contextmanager
    def open_connection(url: str) -> Iterator[Mock]:
        assert url == "fake-offline"
        yield connection

    monkeypatch.setattr(reader, "get_secret", lambda _: "fake-offline")
    monkeypatch.setattr(reader.read_pool, "connection", open_connection)
    rows = reader.read_case_rows()
    cases, errors = reader.build_cases(rows)
    assert attempts == 1 and not errors
    assert len(cases) == 17
    assert all(not case.phieu_hoi_chan for case in cases)


def test_b4b_sql_transaction_permissions_and_constraints() -> None:
    text = (ROOT / "db/bhyt_b4b.sql").read_text(encoding="utf-8")
    sql = re.sub(r"--[^\n]*", "", text).strip()
    assert sql.startswith("BEGIN;") and sql.endswith("COMMIT;")
    assert "ADD COLUMN IF NOT EXISTS doi_tuong_thanh_toan" in sql
    assert "pg_constraint" in sql
    assert "CREATE TABLE IF NOT EXISTS nghiep_vu.phieu_hoi_chan" in sql
    assert "length(ly_do) <= 500" in sql and "length(ket_luan) <= 1000" in sql
    assert "ENABLE ROW LEVEL SECURITY" in sql
    assert "FOR SELECT TO bvienx_app" in sql
    assert "FOR ALL TO bvienx_loader USING (true) WITH CHECK (true)" in sql
    assert "GRANT SELECT ON TABLE nghiep_vu.phieu_hoi_chan TO bvienx_app" in sql
