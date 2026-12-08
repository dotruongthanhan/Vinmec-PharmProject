"""Kiểm thử API GET /api/cases/{ca_id}/bhyt (hợp đồng v1.11 mục 4)."""

from __future__ import annotations

import logging
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import psycopg
import pytest
from fastapi.testclient import TestClient

from app import container as container_mod
from app.api.main import create_app
from app.api.service import CaseService
from app.bhyt.store import FileBhytStore, clear_bhyt_cache, load_co_so_bhyt
from app.db.read_pool import read_pool
from app.domain.models import CaBenh, ChiTietYLenh
from app.kb.resolver.resolver import KetQuaPhanGiai
from app.rules.registry import RuleContext
from app.rules.renal_dose import load_renal_rules
from tests.auth.support import AuthHarness
from tests.bhyt.test_evaluator import (
    CO_SO_PATH,
    FIXTURE_CA_DIR,
    _fake_resolver,
    _synthetic_catalog_store,
)
from tests.bhyt.test_store import QUY_DINH_PATH, SAMPLE_CATALOG

ROOT = Path(__file__).resolve().parents[2]


class _FakeResolverObj:
    def resolve_line(self, ca: CaBenh, line: ChiTietYLenh) -> KetQuaPhanGiai:
        return _fake_resolver(ca, line)


@pytest.fixture(autouse=True)
def local_only(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Chặn mọi kết nối DB và ép chế độ tệp trong test API chấm BHYT theo ca."""
    monkeypatch.setenv("CASE_SOURCE", "file")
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
    *,
    case_dir: Path = FIXTURE_CA_DIR,
    store: Any = None,
    co_so_path: Path | None = None,
) -> TestClient:
    monkeypatch.setenv("AUTH_MODE", "off")
    fake_ctx = RuleContext(
        load_renal_rules(ROOT / "data/kb/quy_tac_lieu_than.json"),
        _FakeResolverObj(),  # type: ignore[arg-type]
        None,
    )
    monkeypatch.setattr(container_mod, "get_rule_context", lambda: fake_ctx)
    service = CaseService(
        case_dir,
        ROOT / "data/kb/quy_tac_lieu_than.json",
        tmp_path / "phan_hoi.jsonl",
        ai_runner=None,
    )
    app = create_app(service)
    app.state.bhyt_store = store if store is not None else _synthetic_catalog_store()
    if co_so_path is not None:
        app.state.bhyt_co_so_path = co_so_path
    else:
        app.state.bhyt_co_so = load_co_so_bhyt(CO_SO_PATH)
    return TestClient(app, raise_server_exceptions=False)


def test_case_bhyt_200_contract_headers_and_no_case_logging(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    with (
        caplog.at_level(logging.INFO, logger="app"),
        _build_client(tmp_path, monkeypatch) as client,
    ):
        resp = client.get("/api/cases/BHYT-01/bhyt")
        assert resp.status_code == 200
        assert resp.headers["cache-control"] == "private, no-store"
        body = resp.json()
        assert body["ca_id"] == "BHYT-01"
        assert body["bi_cat"] is False
        assert "giả lập" in body["co_so"]["ten_hien_thi"].lower()
        assert "giả lập" in body["co_so"]["ghi_chu"].lower()
        assert body["co_so"]["ma_hang_danh_muc"] == "DB_I"
        assert body["van_ban"]["van_ban_id"] == "TT-20-2022"
        assert "BHXH" in body["mien_tru"]
        assert len(body["dong"]) == 1
        line = body["dong"][0]
        assert line["chi_tiet_y_lenh_id"] == "CT-BHYT01-01"
        assert line["nhom"] == "cho_duyet"
        assert line["hoat_chat_ids"] == ["albumin_human_usp"]
        assert line["nhom_duong_dung"] == "tiem"
        assert line["ket_luan"] == "dat"
        assert line["nhan_hien_thi"] == "Đủ điều kiện ghi trong danh mục"
        assert line["ty_le_thanh_toan"] == 70
        assert line["ty_le_neu_dat"] is None
        assert line["cay_ket_qua"]["phep"] == "mot_trong"
        assert line["du_lieu_chua_duyet"] is True

        resp_tras = client.get("/api/cases/BHYT-15/bhyt")
        assert resp_tras.status_code == 200
        assert resp_tras.json()["dong"][0]["ty_le_thanh_toan"] == 60

    assert "NB-BHYT-01" not in caplog.text
    assert "Xơ gan mất bù" not in caplog.text


def test_case_bhyt_404_and_422_invalid_ca_id(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with _build_client(tmp_path, monkeypatch) as client:
        not_found = client.get("/api/cases/KHONG-TON-TAI/bhyt")
        assert not_found.status_code == 404

        for bad_id in ("BHYT.01", "BHYT$01", "a" * 81):
            bad = client.get(f"/api/cases/{bad_id}/bhyt")
            assert bad.status_code == 422, bad_id


def test_case_bhyt_503_when_missing_co_so_or_catalog(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    missing_co_so = tmp_path / "thieu_co_so.yaml"
    with _build_client(tmp_path, monkeypatch, co_so_path=missing_co_so) as client:
        resp = client.get("/api/cases/BHYT-01/bhyt")
        assert resp.status_code == 503
        assert resp.headers["cache-control"] == "private, no-store"
        assert resp.json() == {"ma_loi": "bhyt_chua_nap"}

    missing_store = FileBhytStore(
        tmp_path / "thieu_danh_muc.jsonl",
        QUY_DINH_PATH,
        ingredient_lookup=SAMPLE_CATALOG.get,
    )
    with _build_client(tmp_path, monkeypatch, store=missing_store) as client:
        resp = client.get("/api/cases/BHYT-01/bhyt")
        assert resp.status_code == 503
        assert resp.headers["cache-control"] == "private, no-store"
        assert resp.json() == {"ma_loi": "bhyt_chua_nap"}


def test_case_bhyt_requires_login_and_role(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake_ctx = RuleContext(
        load_renal_rules(ROOT / "data/kb/quy_tac_lieu_than.json"),
        _FakeResolverObj(),  # type: ignore[arg-type]
        None,
    )
    monkeypatch.setattr(container_mod, "get_rule_context", lambda: fake_ctx)
    harness = AuthHarness(tmp_path, monkeypatch)
    harness.app.state.bhyt_store = _synthetic_catalog_store()
    harness.app.state.bhyt_co_so = load_co_so_bhyt(CO_SO_PATH)

    path = "/api/cases/DEMO-01/bhyt"
    assert harness.client.get(path).status_code == 401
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
