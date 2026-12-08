"""Kiểm thử chuẩn hoá đường dùng sang nhóm của danh mục BHYT."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from app.bhyt.duong_dung import nhom_duong_dung

ROOT = Path(__file__).resolve().parents[2]
DEMO_DIR = ROOT / "data/mock/demo"
HOSO_DIR = ROOT / "data/mock/hoso_gia_lap"


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("uống", "uong"),
        ("Uong", "uong"),
        ("Ngậm dưới lưỡi", "uong"),
        ("Nhai", "uong"),
        ("Đặt dưới lưỡi", "uong"),
        ("PO", "uong"),
        ("oral", "uong"),
        ("tiêm", "tiem"),
        ("truyền", "tiem"),
        ("truyền tĩnh mạch", "tiem"),
        ("tiêm truyền tĩnh mạch", "tiem"),
        ("tiêm tĩnh mạch", "tiem"),
        ("tiêm bắp", "tiem"),
        ("bắp", "tiem"),
        ("tiêm dưới da", "tiem"),
        ("dưới da", "tiem"),
        ("IV", "tiem"),
        ("IM", "tiem"),
        ("SC", "tiem"),
        ("SQ", "tiem"),
        ("bôi", "dung_ngoai"),
        ("bôi ngoài da", "dung_ngoai"),
        ("dán", "dung_ngoai"),
        ("dán ngoài da", "dung_ngoai"),
        ("miếng dán", "dung_ngoai"),
        ("dùng ngoài", "dung_ngoai"),
        ("đặt", "dat"),
        ("đặt trực tràng", "dat"),
        ("đặt hậu môn", "dat"),
        ("đặt âm đạo", "dat"),
        ("trực tràng", "dat"),
        ("âm đạo", "dat"),
        ("hít", "ho_hap"),
        ("khí dung", "ho_hap"),
        ("phun mù", "ho_hap"),
        ("xịt mũi họng", "ho_hap"),
        ("xịt họng", "ho_hap"),
        ("đường thở", "ho_hap"),
        ("nhỏ mắt", "nho_mat_tai_mui"),
        ("tra mắt", "nho_mat_tai_mui"),
        ("nhỏ tai", "nho_mat_tai_mui"),
        ("nhỏ mũi", "nho_mat_tai_mui"),
        ("xịt mũi", "nho_mat_tai_mui"),
        ("cấy dưới da", "khac"),
        (None, None),
        ("", None),
        ("   ", None),
        ("không rõ đường dùng", None),
        ("không áp dụng", None),
        ("hướng dẫn sử dụng", None),
    ],
)
def test_nhom_duong_dung_table(raw: str | None, expected: str | None) -> None:
    assert nhom_duong_dung(raw) == expected


def _collect_duong_dung_values(obj: Any, found: set[str]) -> None:
    if isinstance(obj, dict):
        for key, value in obj.items():
            if key == "duong_dung" and isinstance(value, str) and value.strip():
                found.add(value.strip())
            else:
                _collect_duong_dung_values(value, found)
    elif isinstance(obj, list):
        for item in obj:
            _collect_duong_dung_values(item, found)


# Đường dùng cố ý trả None (dòng không phải thuốc, ví dụ oxy, xét nghiệm).
_EXCLUDED_NON_DRUG_ROUTES: frozenset[str] = frozenset({"không áp dụng"})


@pytest.mark.skipif(
    not DEMO_DIR.is_dir(),
    reason="Thiếu thư mục data/mock/demo.",
)
def test_nhom_duong_dung_covers_all_mock_cases() -> None:
    routes: set[str] = set()
    folders = [DEMO_DIR]
    if HOSO_DIR.is_dir():
        folders.append(HOSO_DIR)
    for folder in folders:
        for path in sorted(folder.glob("*.json")):
            data = json.loads(path.read_text(encoding="utf-8"))
            _collect_duong_dung_values(data, routes)
    assert routes, "Không tìm thấy giá trị duong_dung nào trong bộ ca mẫu"
    unmapped = sorted(
        route
        for route in routes
        if route.casefold() not in _EXCLUDED_NON_DRUG_ROUTES and nhom_duong_dung(route) is None
    )
    assert unmapped == [], f"Có đường dùng trong ca mẫu chưa chuẩn hoá được: {unmapped}"
