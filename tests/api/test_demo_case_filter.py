"""Kiểm thử chế độ lọc 15 ca demo (Hướng A tệp đa đợt + bộ lọc DB không phá hủy)."""

from pathlib import Path
from unittest.mock import MagicMock, Mock

import pytest

from app.api.service import CaseService
from app.config.settings import load_case_allowlist, load_case_dirs
from app.core.errors import ConfigError
from app.db import administrative, medical_record, reader
from app.deid.known import known_identifiers

ROOT = Path(__file__).resolve().parents[2]
DEMO_15_IDS = {
    *(f"PILOT-{i:02}" for i in range(1, 11)),
    "HS-001",
    "HS-002",
    "HS-003",
    "HS-006",
    "HS-012",
}


def test_load_case_allowlist_and_dirs_validation(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.delenv("CASE_ALLOWLIST", raising=False)
    monkeypatch.delenv("CASE_DIRS", raising=False)
    assert load_case_allowlist() is None
    assert load_case_dirs(tmp_path) == (tmp_path,)

    monkeypatch.setenv("CASE_ALLOWLIST", " PILOT-01 , HS-001, ")
    assert load_case_allowlist() == frozenset({"PILOT-01", "HS-001"})

    monkeypatch.setenv("CASE_ALLOWLIST", "../evil")
    with pytest.raises(ConfigError):
        load_case_allowlist()

    monkeypatch.setenv("CASE_ALLOWLIST", ",".join(f"CA-{i}" for i in range(201)))
    with pytest.raises(ConfigError):
        load_case_allowlist()

    monkeypatch.setenv("CASE_DIRS", "data/mock/pilot_10_ca_nang, data/mock/hoso_gia_lap")
    dirs = load_case_dirs(tmp_path)
    assert dirs == (
        ROOT / "data/mock/pilot_10_ca_nang",
        ROOT / "data/mock/hoso_gia_lap",
    )


def test_file_mode_demo_15_cases_hydrates_multi_encounter_without_db_queries(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CDSS_AI", "off")
    monkeypatch.setenv("ACCESS_LOG", "off")
    monkeypatch.setenv("CASE_SOURCE", "file")
    monkeypatch.setenv("CASE_DIRS", "data/mock/pilot_10_ca_nang,data/mock/hoso_gia_lap")
    monkeypatch.setenv("CASE_ALLOWLIST", ",".join(sorted(DEMO_15_IDS)))

    monkeypatch.setattr(
        administrative,
        "read_administrative",
        Mock(side_effect=AssertionError("Hướng A không được truy vấn bảng hành chính DB")),
    )
    monkeypatch.setattr(
        medical_record,
        "read_medical_record",
        Mock(side_effect=AssertionError("Hướng A không được truy vấn bảng y lệnh DB")),
    )

    service = CaseService(
        ROOT / "data/mock/demo",
        ROOT / "data/kb/quy_tac_lieu_than.json",
        tmp_path / "feedback.jsonl",
        ai_runner=None,
    )
    try:
        listing = service.list_cases()
        assert listing.loi_nap == []
        returned_ids = {row.ca_id for row in listing.cases}
        assert returned_ids == DEMO_15_IDS

        pilot_05 = service.get_case("PILOT-05")
        assert pilot_05.dinh_danh_day_du is not None
        assert len(pilot_05.lich_su_vao_vien) == 1
        assert len(pilot_05.phieu_dieu_tri) >= 1
        assert pilot_05.danh_sach_y_lenh

        hs_012 = service.get_case("HS-012")
        assert hs_012.dinh_danh_day_du is not None
        assert len(hs_012.lich_su_vao_vien) == 3

        pilot_02 = service.get_case("PILOT-02")
        drugs_p02 = [row["Thuốc"] for row in pilot_02.chi_tiet.y_lenh.dang_dung.dong]
        assert any("Coumadin" in name for name in drugs_p02)
        assert not any("Sintrom" in name for name in drugs_p02)

        pilot_10 = service.get_case("PILOT-10")
        lines_p10 = pilot_10.chi_tiet.y_lenh.dang_dung.dong
        nitro = next(row for row in lines_p10 if "Nitroglycerin" in row["Thuốc"])
        assert "Nitrostat 0,4 mg" in nitro["Thuốc"]
        assert "0,4 mg" in nitro["Liều"]

        # Đảm bảo che PII ở chế độ file tìm được thông tin hành chính cho ca pilot và HS
        service._ensure_cases()
        p05_domain = service._get_case("PILOT-05")
        ids = known_identifiers(p05_domain, source="file")
        assert any(item.loai == "TEN" for item in ids)
    finally:
        service.shutdown()


def test_read_case_rows_uses_allowlist_filter_when_provided(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: list[tuple[str, object]] = []
    connection = MagicMock()
    connection.__enter__.return_value = connection

    def execute(query: object, params: tuple | None = None) -> MagicMock:
        stmt = query if isinstance(query, str) else query.as_string()
        captured.append((stmt, params))
        cur = MagicMock()
        cur.fetchall.return_value = []
        return cur

    connection.execute.side_effect = execute
    monkeypatch.setattr(reader, "get_secret", lambda key: "postgresql://u:p@localhost/db")
    monkeypatch.setattr(reader.read_pool, "connection", lambda url: connection)

    rows = reader.read_case_rows(allowlist=["PILOT-01", "HS-001"])
    assert rows["nghiep_vu.y_lenh"] == []
    first_stmt, first_params = captured[0]
    assert "ca_id = ANY(%s)" in first_stmt
    assert first_params == (["HS-001", "PILOT-01"],)
