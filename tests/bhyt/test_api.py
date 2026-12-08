"""Kiểm thử API /api/bhyt/thuoc/{hoat_chat_id} và /api/bhyt/van-ban (hợp đồng v1.11)."""

from __future__ import annotations

import logging
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import psycopg
import pytest
from fastapi.testclient import TestClient

from app.api.main import create_app
from app.api.service import CaseService
from app.bhyt.store import FileBhytStore, IngredientInfo, clear_bhyt_cache
from app.db.read_pool import read_pool
from tests.auth.support import AuthHarness
from tests.bhyt.test_store import FIXTURE_PATH, QUY_DINH_PATH, SAMPLE_CATALOG

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(autouse=True)
def local_only(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Chặn mọi kết nối DB trong test API BHYT cục bộ."""
    monkeypatch.setenv("KB_SOURCE", "file")
    monkeypatch.setenv("BHYT_SOURCE", "file")
    monkeypatch.delenv("DATABASE_URL", raising=False)

    def forbidden(*args: Any, **kwargs: Any) -> None:
        raise AssertionError("Không được mở kết nối DB trong test API BHYT")

    monkeypatch.setattr(read_pool, "connection", forbidden)
    monkeypatch.setattr(psycopg, "connect", forbidden)
    clear_bhyt_cache()
    yield
    clear_bhyt_cache()


def _build_client(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    store: FileBhytStore,
) -> TestClient:
    monkeypatch.setenv("AUTH_MODE", "off")
    service = CaseService(
        ROOT / "data/mock/demo",
        ROOT / "data/kb/quy_tac_lieu_than.json",
        tmp_path / "phan_hoi.jsonl",
    )
    app = create_app(service)
    app.state.bhyt_store = store
    return TestClient(app, raise_server_exceptions=False)


def test_bhyt_drug_detail_success_and_headers(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    store = FileBhytStore(FIXTURE_PATH, QUY_DINH_PATH, ingredient_lookup=SAMPLE_CATALOG.get)
    with (
        caplog.at_level(logging.INFO, logger="app.bhyt"),
        _build_client(tmp_path, monkeypatch, store) as client,
    ):
        resp = client.get("/api/bhyt/thuoc/albumin")
        assert resp.status_code == 200
        assert resp.headers["cache-control"] == "private, no-store"
        body = resp.json()
        assert body["hoat_chat_id"] == "albumin"
        assert body["ten_hien_thi"] == "Albumin"
        assert body["thuoc_danh_muc"] is True
        assert body["so_dong_chua_anh_xa"] == 1
        assert len(body["don_chat"]) == 1
        assert body["phoi_hop"] == []
        row = body["don_chat"][0]
        assert row["dong_id"] == "TT-20-2022:PL1:463:1"
        assert row["ty_le_thanh_toan"] == 70
        assert row["khop_theo_ten"] is False
        assert row["dang_thay_the"] is False
        assert row["thanh_phan_thieu"] == []
        assert row["thanh_phan"][0]["do_tin_cay_anh_xa"] == "can_duyet"
        assert "≤ 2,5 g/dl" in row["ghi_chu_nguyen_van"]
        assert "chưa tính mức hưởng của thẻ" in body["ghi_chu_ty_le"]
        assert "BHXH" in body["mien_tru"]
        assert len(body["quy_dinh_chung"]) == 7

        docs_resp = client.get("/api/bhyt/van-ban")
        assert docs_resp.status_code == 200
        assert docs_resp.headers["cache-control"] == "private, no-store"
        docs = docs_resp.json()
        assert docs["dang_dung"]["van_ban_id"] == "TT-20-2022"
        assert docs["dang_dung"]["so_hieu"] == "20/2022/TT-BYT"

    assert "albumin" not in caplog.text


def test_bhyt_api_exposes_dang_thay_the_and_thanh_phan_thieu(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    store = FileBhytStore(FIXTURE_PATH, QUY_DINH_PATH, ingredient_lookup=SAMPLE_CATALOG.get)
    with _build_client(tmp_path, monkeypatch, store) as client:
        iso_resp = client.get("/api/bhyt/thuoc/isosorbide")
        assert iso_resp.status_code == 200
        iso_body = iso_resp.json()
        assert len(iso_body["don_chat"]) == 2
        assert iso_body["phoi_hop"] == []
        assert all(row["dang_thay_the"] is True for row in iso_body["don_chat"])
        assert all(row["thanh_phan_thieu"] == [] for row in iso_body["don_chat"])

        sorb_resp = client.get("/api/bhyt/thuoc/sorbitol")
        assert sorb_resp.status_code == 200
        sorb_body = sorb_resp.json()
        assert sorb_body["don_chat"] == []
        assert len(sorb_body["phoi_hop"]) == 1
        row = sorb_body["phoi_hop"][0]
        assert row["dong_id"] == "TT-20-2022:PL1:146:1"
        assert row["la_phoi_hop"] is True
        assert row["dang_thay_the"] is False
        assert row["thanh_phan_thieu"] == ["than hoạt"]


def test_bhyt_drug_detail_outside_catalog_returns_200_false(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    store = FileBhytStore(FIXTURE_PATH, QUY_DINH_PATH, ingredient_lookup=SAMPLE_CATALOG.get)
    with _build_client(tmp_path, monkeypatch, store) as client:
        resp = client.get("/api/bhyt/thuoc/thuoc_ngoai_dm")
        assert resp.status_code == 200
        assert resp.headers["cache-control"] == "private, no-store"
        body = resp.json()
        assert body["thuoc_danh_muc"] is False
        assert body["don_chat"] == []
        assert body["phoi_hop"] == []
        assert body["so_dong_chua_anh_xa"] == 1


def test_bhyt_not_loaded_returns_503_with_ma_loi_and_no_store(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    empty_store = FileBhytStore(
        tmp_path / "chua_nap.jsonl",
        QUY_DINH_PATH,
        ingredient_lookup=SAMPLE_CATALOG.get,
    )
    with _build_client(tmp_path, monkeypatch, empty_store) as client:
        for path in ("/api/bhyt/thuoc/albumin", "/api/bhyt/van-ban"):
            resp = client.get(path)
            assert resp.status_code == 503
            assert resp.headers["cache-control"] == "private, no-store"
            assert resp.json() == {"ma_loi": "bhyt_chua_nap"}


def test_bhyt_unknown_ingredient_returns_404(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    store = FileBhytStore(FIXTURE_PATH, QUY_DINH_PATH, ingredient_lookup=SAMPLE_CATALOG.get)
    with _build_client(tmp_path, monkeypatch, store) as client:
        resp = client.get("/api/bhyt/thuoc/khong_co_trong_danh_muc")
        assert resp.status_code == 404
        assert resp.headers["cache-control"] == "private, no-store"
        assert resp.json()["loi"]["ma"] == "khong_tim_thay"


@pytest.mark.parametrize(
    "bad_id",
    [
        "ALBUMIN",
        "amox-clav",
        "a" * 81,
        "albumin.1",
        "albumin$1",
    ],
)
def test_bhyt_invalid_hoat_chat_id_returns_422(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    bad_id: str,
) -> None:
    store = FileBhytStore(FIXTURE_PATH, QUY_DINH_PATH, ingredient_lookup=SAMPLE_CATALOG.get)
    with _build_client(tmp_path, monkeypatch, store) as client:
        resp = client.get(f"/api/bhyt/thuoc/{bad_id}")
        assert resp.status_code == 422
        assert resp.json()["loi"]["ma"] == "du_lieu_khong_hop_le"


@pytest.mark.parametrize(
    "path",
    [
        "/api/bhyt/thuoc/albumin",
        "/api/bhyt/van-ban",
    ],
)
def test_bhyt_endpoints_require_login_and_role(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    path: str,
) -> None:
    harness = AuthHarness(tmp_path, monkeypatch)
    harness.app.state.bhyt_store = FileBhytStore(
        FIXTURE_PATH,
        QUY_DINH_PATH,
        ingredient_lookup={"albumin": IngredientInfo("albumin", "Albumin", "Albumin")}.get,
    )
    unauth = harness.client.get(path)
    assert unauth.status_code == 401

    forbidden = harness.client.get(
        path,
        headers=harness.headers(app_metadata={"role": "khach"}),
    )
    assert forbidden.status_code == 403

    for role in ("duoc_si_ls", "admin"):
        ok = harness.client.get(
            path,
            headers=harness.headers(app_metadata={"role": role}),
        )
        assert ok.status_code == 200
        assert ok.headers["cache-control"] == "private, no-store"
