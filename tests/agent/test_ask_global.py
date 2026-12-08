"""Kiểm thử chế độ chung qua đồ thị với LLM giả và dữ liệu cục bộ."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from app.agent.asker import AgenticAsker
from app.agent.tools.lay_du_lieu_ca import LayDuLieuCa
from app.agent.tools.policy import ChinhSachCongCu
from app.agent.tools.registry import DanhMucCongCu
from app.agent.tools.tim_doan_nguon import TimDoanNguon
from app.agent.tools.tinh_chi_so import TinhChiSo
from app.agent.tools.tra_thuoc import TraThuoc
from app.agent.tools.ve_bieu_do import VeBieuDo
from app.config.settings import AgentSettings
from app.container import build_container
from app.deid.known import GiaTriDinhDanh
from app.domain.loader import load_case
from app.orchestration.ask import ERROR_MESSAGE, AskResult
from app.pipeline import run_case
from app.providers.fakes import FakeLLM
from tests.agent.test_asker import _SpyAsker
from tests.agent.test_tool_tim_doan_nguon import FakeNguon
from tests.agent.test_tool_tra_thuoc import _stub_bhyt_drugs
from tests.orchestration.test_ask import _sample_chunk

ROOT = Path(__file__).resolve().parents[2]
MA_BHYT = "bang:bhyt_danh_muc_dong:tt-20-2022:pl1:463:1"


@pytest.fixture(autouse=True)
def local_only(monkeypatch: pytest.MonkeyPatch) -> None:
    """Chặn DB và dùng nguồn ca tệp trong mọi kiểm thử."""
    from app.db.read_pool import read_pool

    monkeypatch.setenv("CASE_SOURCE", "file")
    monkeypatch.setenv("KB_SOURCE", "file")
    monkeypatch.setenv("PYTHON_DOTENV_DISABLED", "1")

    def forbidden(*args: Any, **kwargs: Any) -> None:
        raise AssertionError("Không được kết nối DB thật")

    monkeypatch.setattr(read_pool, "connection", forbidden)


def _asker(llm: FakeLLM, tools: list[Any] | None = None, **kwargs: Any) -> AgenticAsker:
    container = build_container("test")
    registry = DanhMucCongCu()
    for tool in tools or []:
        registry.dang_ky(tool)
    return AgenticAsker(
        llm=llm,
        danh_muc=registry,
        chinh_sach=ChinhSachCongCu.tu_tep(ROOT / "config/tool_policy.yaml"),
        global_asker=kwargs.pop("global_asker", None),
        prompt_path=ROOT / "config/prompts/tac_tu.v1.md",
        case_settings=kwargs.pop("case_settings", container.settings.case_context),
        renal_rules=container.renal_rules,
        **kwargs,
    )


def _reply(
    text: str, kind: str | None = None, code: str = "", quote: str | None = None
) -> dict[str, Any]:
    return {
        "hanh_dong": "tra_loi",
        "tra_loi": {
            "pham_vi": "trong",
            "tra_loi": text,
            "trich_dan": (
                [{"so": 1, "loai": kind, "ma": code, "trich_nguyen_van": quote}] if kind else []
            ),
        },
    }


def _call(tool: str, params: dict[str, Any]) -> dict[str, Any]:
    return {"hanh_dong": "goi_cong_cu", "goi": [{"cong_cu": tool, "tham_so": params}]}


@pytest.mark.parametrize("case_id", [None, "BHYT-01"])
def test_global_albumin_bhyt_runs_tool_and_verifies_table(
    case_id: str | None, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = _stub_bhyt_drugs(monkeypatch)
    answer = _reply(
        "Albumin: tỷ lệ 70%, chưa tính mức hưởng của thẻ; nồng độ albumin máu ≤ 2,5 g/dl; "
        "dữ liệu chưa được dược sĩ duyệt [1].",
        "bang",
        MA_BHYT,
    )
    llm = FakeLLM(
        [
            _call("tra_thuoc", {"ten": "albumin", "phan": ["quy_tac"], "nhom_quy_tac": ["bhyt"]}),
            answer,
        ]
    )
    spy = _SpyAsker(AskResult(trang_thai="loi", noi_dung="Bộ cũ"))
    cases = [load_case(ROOT / f"data/mock/bhyt/{case_id}.json")] if case_id else []
    result = _asker(llm, [TraThuoc(bhyt_store=store)], global_asker=spy).ask_global(
        cases, {}, "Điều kiện BHYT albumin STT 463?"
    )
    assert result.trang_thai == "ok"
    assert result.cong_cu_da_goi == ["tra_thuoc"]
    assert len(result.trich_dan) == 1
    assert "70%" in result.noi_dung
    assert spy.global_calls == []
    assert len(llm.calls) == 2


@pytest.mark.parametrize("tool", [LayDuLieuCa(), TinhChiSo(), VeBieuDo()])
def test_global_gateway_rejects_case_tools(tool: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    def forbidden(*args: Any, **kwargs: Any) -> None:
        raise AssertionError("Công cụ ca không được chạy")

    monkeypatch.setattr(tool, "chay", forbidden)
    llm = FakeLLM([_call(tool.ten, {}), _reply("Không có ca đang mở.")])
    result = _asker(llm, [tool]).ask_global([], {}, "Tổng quan?")
    assert result.trang_thai == "ok"
    assert result.cong_cu_da_goi == []
    assert "khong_co_quyen" in llm.calls[1]["messages"][1].content
    assert '"ten":' not in llm.calls[0]["messages"][1].content


def test_global_masks_all_case_identities_in_summary_question_and_history() -> None:
    container = build_container("test")
    cases = [load_case(ROOT / f"data/mock/demo/DEMO-0{i}.json") for i in (1, 2)]
    identities = [
        json.loads((ROOT / f"data/mock/demo/DEMO-0{i}.json").read_text(encoding="utf-8"))[
            "hanh_chinh"
        ]
        for i in (1, 2)
    ]
    secrets = [
        value
        for identity in identities
        for value in (
            identity["ho_ten"],
            identity["ngay_sinh"],
            identity["bhyt"]["so_the"],
            identity["nguoi_bao_tin"]["dien_thoai"],
        )
        if value
    ]
    for ca in cases:
        ca.chan_doan[0].noi_dung += " " + " ".join(secrets)
    results = {ca.ca_id: run_case(ca, container.renal_rules) for ca in cases}
    llm = FakeLLM([_reply("Đã xem danh sách.")])
    result = _asker(llm).ask_global(
        cases,
        results,
        "Tổng quan " + secrets[0] + "?",
        [("nguoi_dung", " ".join(secrets))],
    )
    assert result.trang_thai == "ok"
    prompt = "\n".join(m.content for call in llm.calls for m in call["messages"])
    assert all(secret not in prompt for secret in secrets)
    assert "DEMO-01" in prompt and "DEMO-02" in prompt


def test_global_verifies_document_citation() -> None:
    chunk = _sample_chunk("DT-GLOBAL", "Albumin has a source statement.")
    chunk = chunk.model_copy(update={"hoat_chat_ids": ["albumin"]})
    tool = TimDoanNguon(FakeNguon([chunk]), lambda _: ["albumin"])
    llm = FakeLLM(
        [
            _call("tim_doan_nguon", {"cau_hoi": "albumin", "hoat_chat": ["albumin"]}),
            _reply("Thông tin albumin [1].", "tai_lieu", "DT-GLOBAL", chunk.noi_dung_goc),
        ]
    )
    result = _asker(llm, [tool]).ask_global([], {}, "Tra cứu thuốc albumin?")
    assert result.trang_thai == "ok"
    assert result.cong_cu_da_goi == ["tim_doan_nguon"]
    assert result.trich_dan[0].doan_trich_id == "DT-GLOBAL"


def test_global_co_dinh_flag_routes_to_legacy() -> None:
    llm = FakeLLM([])
    spy = _SpyAsker(AskResult(trang_thai="ok", noi_dung="Bộ cũ"))
    result = _asker(llm, global_asker=spy, che_do_chung="co_dinh").ask_global([], {}, "Tổng quan?")
    assert result.noi_dung == "Bộ cũ"
    assert len(spy.global_calls) == 1
    assert llm.calls == []


def test_global_graph_error_does_not_route_to_legacy(monkeypatch: pytest.MonkeyPatch) -> None:
    spy = _SpyAsker(AskResult(trang_thai="ok", noi_dung="Bộ cũ"))
    asker = _asker(FakeLLM([]), global_asker=spy)

    def fail(*args: Any, **kwargs: Any) -> None:
        raise RuntimeError("Lỗi đồ thị giả")

    monkeypatch.setattr(asker._graph, "invoke", fail)
    result = asker.ask_global([], {}, "Tổng quan?")
    assert result.trang_thai == "loi"
    assert result.noi_dung == ERROR_MESSAGE
    assert spy.global_calls == []


def test_global_tool_rounds_are_bounded(monkeypatch: pytest.MonkeyPatch) -> None:
    store = _stub_bhyt_drugs(monkeypatch)
    plan = _call("tra_thuoc", {"ten": "albumin", "nhom_quy_tac": ["bhyt"]})
    llm = FakeLLM([plan] * 8)
    result = _asker(llm, [TraThuoc(bhyt_store=store)], max_turns=2).ask_global(
        [], {}, "Tra cứu thuốc albumin?"
    )
    assert len(llm.calls) == 3
    assert result.trang_thai == "khong_co_nguon"
    assert result.cong_cu_da_goi == ["tra_thuoc"]


def test_global_forbidden_drawing_uses_regular_round_budget() -> None:
    llm = FakeLLM([_call("ve_bieu_do", {})] * 8)
    result = _asker(llm, [VeBieuDo()], max_turns=1).ask_global([], {}, "Tổng quan?")
    assert len(llm.calls) == 2
    assert result.trang_thai == "khong_co_nguon"
    assert result.cong_cu_da_goi == []


def test_global_config_default_and_invalid_value() -> None:
    config = {"max_turns": 5, "max_attempts": 3, "max_synthesis_attempts": 2}
    assert AgentSettings.model_validate(config).che_do_chung == "tac_tu"
    with pytest.raises(ValueError):
        AgentSettings.model_validate({**config, "che_do_chung": "khac"})


def test_global_followup_can_reference_number_from_tool(monkeypatch: pytest.MonkeyPatch) -> None:
    store = _stub_bhyt_drugs(monkeypatch)
    llm = FakeLLM(
        [
            _call("tra_thuoc", {"ten": "albumin", "nhom_quy_tac": ["bhyt"]}),
            {"hanh_dong": "hoi_lai", "cau_hoi_lai": "Dược sĩ muốn xem STT 463?"},
        ]
    )
    result = _asker(llm, [TraThuoc(bhyt_store=store)]).ask_global([], {}, "Tra cứu albumin?")
    assert result.trang_thai == "ok"
    assert result.noi_dung == "Dược sĩ muốn xem STT 463?"
    assert result.cong_cu_da_goi == ["tra_thuoc"]


def test_global_summary_masks_pattern_identities_and_keeps_public_case_code() -> None:
    ca = load_case(ROOT / "data/mock/demo/DEMO-02.json")
    ca.chan_doan[0].noi_dung += " BS Giả Lập Sao, điện thoại 0900000000"
    llm = FakeLLM([_reply("Đã xem danh sách.")])
    result = _asker(llm).ask_global([ca], {}, "Tổng quan?")
    assert result.trang_thai == "ok"
    prompt = llm.calls[0]["messages"][1].content
    assert "Giả Lập Sao" not in prompt
    assert "0900000000" not in prompt
    assert "DEMO-02" in prompt


def test_global_masks_patient_code_even_when_used_as_case_id() -> None:
    ca = load_case(ROOT / "data/mock/demo/DEMO-02.json")
    ca.ca_id = ca.nguoi_benh.nguoi_benh_id
    llm = FakeLLM([_reply("Đã xem danh sách.")])
    result = _asker(llm).ask_global([ca], {}, "Tổng quan?")
    assert result.trang_thai == "ok"
    assert ca.nguoi_benh.nguoi_benh_id not in llm.calls[0]["messages"][1].content


def test_global_summary_reports_truncation_within_context_limit() -> None:
    ca = load_case(ROOT / "data/mock/demo/DEMO-02.json")
    llm = FakeLLM([_reply("Đã xem danh sách.")])
    settings = build_container("test").settings.case_context.model_copy(update={"max_chars": 250})
    asker = _asker(llm, case_settings=settings)
    result = asker.ask_global([ca], {}, "Tổng quan?")
    assert result.trang_thai == "ok"
    prompt = llm.calls[0]["messages"][1].content
    summary = prompt.split("<<<DU_LIEU_BENH_AN\n", 1)[1].split("\nDU_LIEU_BENH_AN>>>", 1)[0]
    assert len(summary) <= 250
    assert "chưa hiển thị đầy đủ mọi ca" in summary


def test_global_bhyt_identities_are_masked_from_additional_case_directory() -> None:
    path = ROOT / "data/mock/bhyt/BHYT-01.json"
    ca = load_case(path)
    identity = json.loads(path.read_text(encoding="utf-8"))["hanh_chinh"]
    secrets = [identity["ho_ten"]]
    ca.chan_doan[0].noi_dung += " " + " ".join(secrets)
    llm = FakeLLM([_reply("Đã xem danh sách.")])
    result = _asker(llm).ask_global([ca], {}, "Tổng quan " + secrets[0] + "?")
    assert result.trang_thai == "ok"
    prompt = llm.calls[0]["messages"][1].content
    assert all(secret not in prompt for secret in secrets)
    assert "BHYT-01" in prompt


def test_global_uses_known_identities_supplied_by_evaluation() -> None:
    path = ROOT / "data/mock/demo/DEMO-02.json"
    ca = load_case(path)
    name = json.loads(path.read_text(encoding="utf-8"))["hanh_chinh"]["ho_ten"]
    ca.ca_id = "HS-CUSTOM"
    ca.chan_doan[0].noi_dung += " " + name
    llm = FakeLLM([_reply("Đã xem danh sách.")])
    result = _asker(llm).ask_global(
        [ca],
        {},
        f"Tổng quan {name}?",
        dinh_danh_chung=[GiaTriDinhDanh(loai="TEN", gia_tri=name)],
    )
    assert result.trang_thai == "ok"
    assert name not in llm.calls[0]["messages"][1].content
