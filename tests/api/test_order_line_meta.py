"""Meta dòng y lệnh khớp bảng ở chế độ tệp và DB, không lộ trường ngoài hợp đồng."""

from datetime import datetime
from pathlib import Path
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.api import schemas as s
from app.api.main import create_app
from app.db import medical_record
from app.db.reader import Rows
from app.ui.view_model import order_table_rows
from tests.api.test_medical_record import make_service


@pytest.mark.parametrize("model_name", ["BangYLenh", "MedicalOrder"])
def test_order_meta_defaults_and_rejects_extra_fields(model_name: str) -> None:
    model = getattr(s, model_name)
    data = {"cot": [], "dong": []}
    if model_name == "MedicalOrder":
        data.update(y_lenh_id="YL-GIA-LAP", dot_dieu_tri_id="DOT-GIA-LAP", la_trong_tam=True)
    assert model.model_validate(data).model_dump()["dong_meta"] == []
    with pytest.raises(ValidationError, match="extra_forbidden"):
        model.model_validate({**data, "truong_la": "khong_xuat"})
    with pytest.raises(ValidationError, match="extra_forbidden"):
        model.model_validate(
            {**data, "dong_meta": [{"chi_tiet_y_lenh_id": "CT-GIA-LAP", "ten_nguoi_benh": "cấm"}]}
        )


@pytest.mark.parametrize("instructions", [None, "", "x" * 500, "x" * 501])
def test_order_meta_limits_instructions_and_preserves_missing(instructions: str | None) -> None:
    meta = s.OrderLineMeta(chi_tiet_y_lenh_id="CT-GIA-LAP", cach_dung=instructions)
    assert meta.model_dump() == {
        "chi_tiet_y_lenh_id": "CT-GIA-LAP",
        "trang_thai_dong": None,
        "bat_dau": None,
        "ket_thuc": None,
        "cach_dung": None if instructions is None else instructions[:500],
    }


def test_file_detail_meta_matches_pending_and_background_lines(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CASE_SOURCE", "file")
    monkeypatch.setenv("CDSS_AI", "off")
    monkeypatch.setattr(
        medical_record.psycopg, "connect", Mock(side_effect=AssertionError("Không kết nối DB"))
    )
    service = make_service(tmp_path)
    service._ensure_cases()
    case = service._get_case("DEMO-01").model_copy(deep=True)
    template = case.y_lenh_cho_duyet.chi_tiet[0]
    case.thuoc_dang_dung = [
        template.model_copy(
            update={
                "chi_tiet_y_lenh_id": line_id,
                "trang_thai_dong": status,
                "cach_dung": "x" * 501 if status == "active" else None,
            }
        )
        for line_id, status in [
            ("CT-NEN-03", "completed"),
            ("CT-NEN-01", "active"),
            ("CT-NEN-02", "discontinued"),
        ]
    ]
    monkeypatch.setattr(service, "_get_case", lambda cid: case)
    with TestClient(create_app(service)) as client:
        response = client.get("/api/cases/DEMO-01")
    assert response.status_code == 200
    detail = response.json()
    attention_ids = {
        line_id
        for finding in detail["nhan_dinh"]["can_chu_y"]
        for line_id in finding["chi_tiet_y_lenh_id"]
    }
    for key, lines, include_status in [
        ("cho_duyet", case.y_lenh_cho_duyet.chi_tiet, False),
        ("dang_dung", case.thuoc_dang_dung, True),
    ]:
        table = detail["chi_tiet"]["y_lenh"][key]
        assert len(table["dong_meta"]) == len(table["dong"]) == len(lines)
        assert table["dong"] == order_table_rows(
            case, lines, include_status=include_status, finding_line_ids=attention_ids
        )
        assert table["cot"] == list(table["dong"][0])
        for meta, line in zip(table["dong_meta"], lines, strict=True):
            assert meta == {
                "chi_tiet_y_lenh_id": line.chi_tiet_y_lenh_id,
                "trang_thai_dong": line.trang_thai_dong,
                "bat_dau": line.bat_dau.isoformat(),
                "ket_thuc": line.ket_thuc.isoformat() if line.ket_thuc else None,
                "cach_dung": line.cach_dung[:500] if line.cach_dung is not None else None,
            }
        order = next(
            item
            for item in detail["danh_sach_y_lenh"]
            if item["la_trong_tam"] == (key == "cho_duyet")
        )
        assert {field: order[field] for field in ("cot", "dong", "dong_meta")} == table
    assert [
        item["trang_thai_dong"]
        for item in detail["chi_tiet"]["y_lenh"]["cho_duyet"]["dong_meta"]
    ] == ["active"]
    assert case.thuoc_dang_dung[1].cach_dung == "x" * 501


def test_db_meta_follows_start_time_and_id_with_empty_orders() -> None:
    early = "2026-12-01T08:00:00+07:00"
    late = "2026-12-02T08:00:00+07:00"
    rows: Rows = {
        "nghiep_vu.dot_dieu_tri": [{"dot_dieu_tri_id": "DOT-TEST", "nguoi_benh_id": "NB-TEST"}],
        "nghiep_vu.y_lenh": [
            {"y_lenh_id": order_id, "dot_dieu_tri_id": "DOT-TEST", "ca_id": "DEMO-TEST"}
            for order_id in ["YL-02", "YL-01", "YL-03"]
        ],
        "nghiep_vu.chi_tiet_y_lenh": [
            {
                "chi_tiet_y_lenh_id": line_id,
                "y_lenh_id": order_id,
                "ten_tu_do": line_id,
                "bat_dau": start,
                "ket_thuc": late if status == "completed" else None,
                "trang_thai_dong": status,
                "cach_dung": "x" * 501 if status == "active" else None,
            }
            for line_id, order_id, start, status in [
                ("CT-03", "YL-01", late, "discontinued"),
                ("CT-02", "YL-01", early, "active"),
                ("CT-04", "YL-02", late, "pending"),
                ("CT-01", "YL-01", early, "completed"),
            ]
        ],
    }
    record = medical_record.build_medical_record(rows, "NB-TEST", "DEMO-TEST")
    assert [order.y_lenh_id for order in record.danh_sach_y_lenh] == ["YL-01", "YL-02", "YL-03"]
    for order, expected_ids, statuses in zip(
        record.danh_sach_y_lenh,
        [["CT-01", "CT-02", "CT-03"], ["CT-04"], []],
        [["completed", "active", "discontinued"], ["pending"], []],
        strict=True,
    ):
        assert len(order.dong_meta) == len(order.dong) == len(expected_ids)
        assert [meta.chi_tiet_y_lenh_id for meta in order.dong_meta] == expected_ids
        assert [row["Thuốc"] for row in order.dong] == expected_ids
        assert [meta.trang_thai_dong for meta in order.dong_meta] == statuses
        assert order.cot == (list(order.dong[0]) if order.dong else [])
    first = record.danh_sach_y_lenh[0]
    assert first.dong_meta[0].bat_dau == datetime.fromisoformat(early)
    assert first.dong_meta[0].ket_thuc == datetime.fromisoformat(late)
    assert first.dong_meta[0].cach_dung is None
    assert first.dong_meta[1].cach_dung == "x" * 500
    shuffled = {key: list(reversed(items)) for key, items in rows.items()}
    assert medical_record.build_medical_record(shuffled, "NB-TEST", "DEMO-TEST") == record
