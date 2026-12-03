"""Kiểm phụ thuộc chỉ mục dùng chung cả khi nhiều luồng thẩm định."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from app import container as container_mod
from app.config.settings import load_settings
from app.container import Container
from app.kb.interactions import InteractionStore
from app.kb.interactions.build import INDEX_PATH
from app.kb.resolver import DrugResolver
from app.pipeline import run_case
from tests.rules.test_interaction import create_dependencies, make_case


def test_shared_context_loads_indices_once_across_threads(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    create_dependencies(tmp_path)
    settings = load_settings("test")
    settings = settings.model_copy(
        update={
            "app": settings.app.model_copy(
                update={
                    "tra_cuu": str(tmp_path / "resolver.sqlite"),
                    "tuong_tac": str(tmp_path / INDEX_PATH),
                }
            )
        }
    )
    container = Container(settings)
    monkeypatch.setattr(container_mod, "_SHARED_RULE_CONTEXT", None)
    monkeypatch.setattr(container_mod, "build_container", lambda: container)
    loads: list[str] = []
    resolver_load = DrugResolver.from_index
    store_load = InteractionStore.from_path

    def load_resolver(path: Path) -> DrugResolver:
        loads.append("resolver")
        return resolver_load(path)

    def load_store(path: Path) -> InteractionStore:
        loads.append("store")
        return store_load(path)

    monkeypatch.setattr(DrugResolver, "from_index", load_resolver)
    monkeypatch.setattr(InteractionStore, "from_path", load_store)
    with ThreadPoolExecutor(max_workers=4) as pool:
        contexts = list(pool.map(lambda _: container_mod.get_rule_context(), range(8)))
    assert loads == ["resolver", "store"]
    assert all(context is contexts[0] for context in contexts)
    for context in contexts:
        result = run_case(
            make_case(["alpha", "beta"]),
            context.renal_rules,
            resolver=context.resolver,
            interactions=context.interactions,
        )
        assert result.ma_tran_tuong_tac is not None
        assert result.ma_tran_tuong_tac.cap[0].muc == "nghiem_trong"
    assert loads == ["resolver", "store"]


def test_shared_context_retries_after_degraded_load_and_recovers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    create_dependencies(tmp_path)
    missing_settings = load_settings("test")
    missing_settings = missing_settings.model_copy(
        update={
            "app": missing_settings.app.model_copy(
                update={
                    "kb_source": "file",
                    "tra_cuu": str(tmp_path / "missing_resolver.sqlite"),
                    "tuong_tac": str(tmp_path / "missing_ddinter.sqlite"),
                }
            )
        }
    )
    ready_settings = missing_settings.model_copy(
        update={
            "app": missing_settings.app.model_copy(
                update={
                    "kb_source": "file",
                    "tra_cuu": str(tmp_path / "resolver.sqlite"),
                    "tuong_tac": str(tmp_path / INDEX_PATH),
                }
            )
        }
    )
    state = {"ready": False, "builds": 0, "now": 100.0}

    def fake_build() -> Container:
        state["builds"] += 1
        return Container(ready_settings if state["ready"] else missing_settings)

    monkeypatch.setattr(container_mod, "_SHARED_RULE_CONTEXT", None)
    monkeypatch.setattr(container_mod, "_RULE_CONTEXT_RETRY_AT", 0.0)
    monkeypatch.setattr(container_mod, "build_container", fake_build)
    monkeypatch.setattr(container_mod.time, "monotonic", lambda: state["now"])

    first = container_mod.get_rule_context()
    assert first.resolver is None and first.interactions is None
    assert state["builds"] == 1

    # Trong thời gian chờ không thử nạp lại liên tục
    state["now"] = 105.0
    second = container_mod.get_rule_context()
    assert second is first
    assert state["builds"] == 1

    # Sau thời gian chờ, khi chỉ mục sẵn sàng thì tự phục hồi
    state["ready"] = True
    state["now"] = 120.0
    recovered = container_mod.get_rule_context()
    assert recovered.resolver is not None and recovered.interactions is not None
    assert state["builds"] == 2

    # Khi đã đầy đủ thì giữ dùng chung, không nạp lại nữa
    state["now"] = 200.0
    assert container_mod.get_rule_context() is recovered
    assert state["builds"] == 2


def test_case_service_refreshes_cached_review_when_interactions_recover(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.api.service import CaseService
    from app.rules.registry import RuleContext
    from app.rules.renal_dose import load_renal_rules

    resolver, store = create_dependencies(tmp_path)
    case = make_case(["alpha", "beta"])
    renal = load_renal_rules()
    degraded = RuleContext(renal, None, None)
    ready = RuleContext(renal, resolver, store)
    current = {"ctx": degraded}

    monkeypatch.setenv("CASE_SOURCE", "file")
    monkeypatch.setenv("CDSS_AI", "off")
    monkeypatch.setattr(container_mod, "get_rule_context", lambda: current["ctx"])

    service = CaseService(
        tmp_path,
        None,
        tmp_path / "feedback.jsonl",
        ai_runner=None,
    )
    first = service._review(case)
    assert first.ma_tran_tuong_tac is None
    assert not any(item.yeu_to == 4 for item in first.phat_hien)

    current["ctx"] = ready
    second = service._review(case)
    assert second.ma_tran_tuong_tac is not None
    assert second.ma_tran_tuong_tac.cap[0].muc == "nghiem_trong"
