"""Hợp đồng API BHYT AI: chỉ đọc GET, quyền ghi POST, hàng đợi và giới hạn riêng."""

from __future__ import annotations

import threading
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app import container as container_mod
from app.api.main import create_app
from app.api.rate_limit import DailyBudget, LlmRateLimits, SlidingWindowLimiter
from app.api.service import CaseService
from app.bhyt.ai_evidence import BhytEvidenceFinder
from app.bhyt.store import FileBhytStore, load_co_so_bhyt
from app.config.settings import BhytAiSettings
from app.core.types import ChatMessage
from app.rules.registry import RuleContext
from app.rules.renal_dose import load_renal_rules
from tests.auth.support import AuthHarness
from tests.bhyt.test_ai_evidence import FakeLLM, _reply
from tests.bhyt.test_ai_evidence import offline as offline
from tests.bhyt.test_case_api import ROOT, _FakeResolverObj
from tests.bhyt.test_evaluator import CO_SO_PATH, FIXTURE_CA_DIR, _synthetic_catalog_store
from tests.bhyt.test_store import QUY_DINH_PATH, SAMPLE_CATALOG

PATH = "/api/cases/BHYT-06/bhyt/ai"


@pytest.fixture
def client_factory(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[Any]:
    clients: list[TestClient] = []

    def build(
        llm: FakeLLM | None = None,
        *,
        limits: LlmRateLimits | None = None,
        settings: BhytAiSettings | None = None,
    ) -> TestClient:
        monkeypatch.setenv("AUTH_MODE", "off")
        context = RuleContext(
            load_renal_rules(ROOT / "data/kb/quy_tac_lieu_than.json"),
            _FakeResolverObj(),
            None,
        )
        monkeypatch.setattr(container_mod, "get_rule_context", lambda: context)
        finder = BhytEvidenceFinder(llm, settings=settings, model_name="LLM-gia")
        service = CaseService(
            FIXTURE_CA_DIR,
            ROOT / "data/kb/quy_tac_lieu_than.json",
            tmp_path / "phan_hoi.jsonl",
            ai_runner=None,
            limits=limits,
            tracer=None,
            bhyt_ai_runner=finder,
        )
        app = create_app(service)
        app.state.bhyt_store = _synthetic_catalog_store()
        app.state.bhyt_co_so = load_co_so_bhyt(CO_SO_PATH)
        client = TestClient(app, raise_server_exceptions=False)
        clients.append(client)
        client.__enter__()
        return client

    yield build
    for client in clients:
        client.__exit__(None, None, None)


def _wait(client: TestClient) -> dict:
    deadline = time.monotonic() + 3
    while time.monotonic() < deadline:
        response = client.get(PATH)
        assert response.status_code == 200, response.text
        body = response.json()
        if body["trang_thai"] != "dang_chay":
            return body
        time.sleep(0.005)
    pytest.fail("Việc BHYT AI giả không kết thúc")


def test_api_case06_get_never_starts_and_rules_identical(client_factory: Any) -> None:
    llm = FakeLLM()
    client = client_factory(llm)
    baseline = client.get("/api/cases/BHYT-06/bhyt").json()
    response = client.get(PATH)
    assert response.status_code == 200
    assert response.json()["trang_thai"] == "chua_chay"
    assert not llm.prompts
    assert response.headers["cache-control"] == "private, no-store"
    assert client.app.state.service._bhyt_jobs.get("BHYT-06") is None
    post = client.post(PATH)
    assert post.status_code == 200
    assert post.headers["cache-control"] == "private, no-store"
    result = _wait(client)
    assert result["trang_thai"] == "xong"
    assert result["dong"][0]["bang_chung_ai"][0]["ban_ghi_id"] == "DB-BHYT-06-02"
    assert client.get("/api/cases/BHYT-06/bhyt").json() == baseline
    assert client.app.state.service._jobs.get("BHYT-06") is None
    assert client.get("/api/cases/BHYT-06/ai").json()["trang_thai"] == "tat"


def test_duplicate_start_restart_and_no_double_budget(client_factory: Any) -> None:
    entered = threading.Event()
    release = threading.Event()

    def reply(messages: list[ChatMessage]) -> dict:
        entered.set()
        release.wait(timeout=3)
        return _reply(messages)

    llm = FakeLLM(reply)
    budget = DailyBudget(10)
    client = client_factory(llm, limits=LlmRateLimits(daily_budget=budget))
    try:
        assert client.post(PATH).status_code == 200
        assert entered.wait(timeout=1)
        for body in ({}, {"chay_lai": True}):
            result = client.post(PATH, json=body)
            assert result.status_code == 200 and result.json()["trang_thai"] == "dang_chay"
        assert len(llm.prompts) == budget._used == 1
    finally:
        release.set()
    assert _wait(client)["trang_thai"] == "xong"
    assert client.post(PATH).status_code == 200
    assert len(llm.prompts) == budget._used == 1
    assert client.post(PATH, json={"chay_lai": True}).status_code == 200
    assert _wait(client)["trang_thai"] == "xong"
    assert len(llm.prompts) == budget._used == 2


def test_missing_case_precedes_missing_catalog_and_disabled(
    client_factory: Any, tmp_path: Path
) -> None:
    client = client_factory(None)
    client.app.state.bhyt_co_so = None
    client.app.state.bhyt_co_so_path = tmp_path / "khong_co.yaml"
    for method in (client.get, client.post):
        assert method("/api/cases/KHONG-CO/bhyt/ai").status_code == 404
        unavailable = method(PATH)
        assert unavailable.status_code == 503
        assert unavailable.json() == {"ma_loi": "bhyt_chua_nap"}
    assert client.app.state.service._bhyt_jobs.get("BHYT-06") is None


def test_missing_catalog_get_is_503_even_without_job(client_factory: Any, tmp_path: Path) -> None:
    client = client_factory(FakeLLM())
    client.app.state.bhyt_store = FileBhytStore(
        tmp_path / "thieu.jsonl",
        QUY_DINH_PATH,
        ingredient_lookup=SAMPLE_CATALOG.get,
    )
    for method in (client.get, client.post):
        response = method(PATH)
        assert response.status_code == 503 and response.json() == {"ma_loi": "bhyt_chua_nap"}


@pytest.mark.parametrize("with_llm", [False, True])
def test_disabled_never_spends_budget(client_factory: Any, with_llm: bool) -> None:
    budget = DailyBudget(2)
    llm = FakeLLM() if with_llm else None
    client = client_factory(
        llm, settings=BhytAiSettings(bat=False), limits=LlmRateLimits(daily_budget=budget)
    )
    for method in (client.get, client.post):
        response = method(PATH)
        assert response.status_code == 200
        assert response.json()["trang_thai"] == "tat"
    assert budget._used == 0


def test_shared_rate_limiter_only_on_new_submission(client_factory: Any) -> None:
    limits = LlmRateLimits(ai_limiter=SlidingWindowLimiter(1, 3600))
    client = client_factory(FakeLLM(), limits=limits)
    assert client.post(PATH).status_code == 200
    _wait(client)
    assert client.post(PATH).status_code == 200
    blocked = client.post(PATH, json={"chay_lai": True})
    assert blocked.status_code == 429
    assert blocked.json()["loi"]["ma"] == "vuot_gioi_han"
    assert int(blocked.headers["retry-after"]) > 0
    assert limits.daily_budget._used == 1


def test_empty_budget_no_llm_and_queue_is_bounded(client_factory: Any) -> None:
    budget = DailyBudget(1)
    assert budget.take()
    llm = FakeLLM()
    client = client_factory(llm, limits=LlmRateLimits(daily_budget=budget))
    assert client.post(PATH).status_code == 200
    result = _wait(client)
    assert result["so_lan_goi_llm"] == 0 and result["canh_bao"]
    assert not llm.prompts and budget._used == 1
    service = client.app.state.service
    monkeypatch = pytest.MonkeyPatch()
    with monkeypatch.context() as patch:
        patch.setattr(service._bhyt_jobs, "pending_count", lambda: service._bhyt_jobs.max_pending)
        response = client.post(PATH, json={"chay_lai": True})
        assert response.status_code == 429
        assert response.json()["loi"]["ma"] == "hang_doi_day"
        assert response.headers["retry-after"] == "30"


def test_api_invalid_case_id_and_body(client_factory: Any) -> None:
    client = client_factory(FakeLLM())
    for method in (client.post, client.get):
        for code in ("a" * 81, "BHYT.06", "BHYT$06"):
            assert method(f"/api/cases/{code}/bhyt/ai").status_code == 422
    assert client.post(PATH, json={"truong_la": True}).status_code == 422


def test_api_auth_matches_ai_writer_and_reader(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    harness = AuthHarness(tmp_path, monkeypatch)
    harness.app.state.bhyt_store = _synthetic_catalog_store()
    harness.app.state.bhyt_co_so = load_co_so_bhyt(CO_SO_PATH)
    path = "/api/cases/DEMO-01/bhyt/ai"
    with harness.client:
        for method in (harness.client.get, harness.client.post):
            assert method(path).status_code == 401
            assert (
                method(path, headers=harness.headers(app_metadata={"role": "khach"})).status_code
                == 403
            )
            for role in ("duoc_si_ls", "admin"):
                response = method(path, headers=harness.headers(app_metadata={"role": role}))
                assert response.status_code == 200
            assert (
                method("/api/cases/KHONG-CO/bhyt/ai", headers=harness.headers()).status_code == 404
            )
        harness.online_status = 503
        assert harness.client.get(path, headers=harness.headers()).status_code == 200
        assert harness.client.post(path, headers=harness.headers()).status_code == 503


@pytest.mark.parametrize(("daily", "expected"), [(100, 10), (3, 3)])
def test_api_twelve_lines_spend_exactly_per_call(
    client_factory: Any, daily: int, expected: int
) -> None:
    llm = FakeLLM()
    budget = DailyBudget(daily)
    client = client_factory(llm, limits=LlmRateLimits(daily_budget=budget))
    service = client.app.state.service
    service.require_case("BHYT-06")
    case = service._cases["BHYT-06"]
    line = case.y_lenh_cho_duyet.chi_tiet[0]
    case.y_lenh_cho_duyet.chi_tiet = [
        line.model_copy(update={"chi_tiet_y_lenh_id": f"CT-GIA-{i}"}) for i in range(12)
    ]
    assert client.post(PATH).status_code == 200
    result = _wait(client)
    assert result["trang_thai"] == "xong"
    assert result["so_lan_goi_llm"] == budget._used == len(llm.prompts) == expected
    assert result["canh_bao"]
