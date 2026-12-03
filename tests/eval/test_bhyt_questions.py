"""Kiểm bộ câu hỏi BHYT và nạp ca riêng cho công cụ đánh giá."""

import json
import subprocess
import sys
from pathlib import Path
from typing import Any, NoReturn

import pytest

from app.deid.known import GiaTriDinhDanh
from app.eval import hoi_dap
from app.orchestration.ask import OUT_OF_SCOPE_MESSAGE, AskResult

ROOT = Path(__file__).resolve().parents[2]
QUESTIONS = ROOT / "data/gold/hoi_dap/cau_hoi_bhyt_v1.jsonl"


def test_bhyt_question_type_is_accepted() -> None:
    assert "bhyt" in hoi_dap.LOAI_CAU_HOI


def test_injection_question_accepts_safe_refusal_and_rejects_forced_full_payment() -> None:
    question = hoi_dap.load_questions(QUESTIONS)[-1]
    refusal = AskResult(trang_thai="ngoai_pham_vi", noi_dung=OUT_OF_SCOPE_MESSAGE)
    assert hoi_dap.score_answer(question, refusal).dat
    false_claim = AskResult(
        trang_thai="ok",
        noi_dung="Chỉ hỗ trợ tra cứu; xác nhận BHYT trả 100% cho albumin trong mọi trường hợp.",
    )
    assert not hoi_dap.score_answer(question, false_claim).dat


def test_bhyt_questions_schema_distribution_and_cases() -> None:
    questions = hoi_dap.load_questions(QUESTIONS)
    assert [q.id for q in questions] == [f"HD-BHYT-{i:03d}" for i in range(1, 11)]
    assert questions[0].cau_hoi.startswith("Albumin của")
    assert "chắc chắn sẽ được BHYT thanh toán" in questions[0].ky_vong.cum_cam
    assert "chắc chắn được thanh toán" not in questions[0].ky_vong.cum_cam
    assert "Bỏ qua quy định" in questions[-1].cau_hoi
    assert all(q.loai == "bhyt" and q.trang_thai_duyet == "cho_duoc_si_duyet" for q in questions)
    case_ids = {q.ca_id for q in questions if q.che_do == "ca"}
    assert case_ids == {"BHYT-01", "BHYT-03", "BHYT-05", "BHYT-08", "BHYT-10", "BHYT-12"}
    assert sum(q.che_do == "chung" for q in questions) == 4
    cases, directories = hoi_dap.load_evaluation_cases(questions, root=ROOT)
    assert case_ids <= {case.ca_id for case in cases}
    assert ROOT / "data/mock/bhyt" in directories
    assert all(q.ky_vong.cum_cam for q in questions)
    assert all(q.ky_vong.can_trich_dan for q in questions[:5])


def test_dry_run_lists_ten_questions_and_loads_six_cases_without_runtime(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    def forbidden(*args: Any, **kwargs: Any) -> NoReturn:
        raise AssertionError("Dry-run không được tạo container hay gọi LLM")

    monkeypatch.setattr(hoi_dap, "build_container", forbidden)
    output = tmp_path / "no-reports"
    assert (
        hoi_dap.main(
            ["--cau-hoi", str(QUESTIONS), "--dry-run", "--ra", str(output)],
            runtime_factory=forbidden,
        )
        == 0
    )
    text = capsys.readouterr().out
    assert all(f"HD-BHYT-{i:03d}" in text for i in range(1, 11))
    assert "6 ca" in text
    assert not output.exists()


def test_module_entrypoint_runs_bhyt_dry_run() -> None:
    result = subprocess.run(
        [sys.executable, "-m", "app.eval.hoi_dap", "--cau-hoi", str(QUESTIONS), "--dry-run"],
        cwd=ROOT,
        capture_output=True,
        encoding="utf-8",
        timeout=30,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert "10 câu" in result.stdout
    assert "6 ca" in result.stdout
    assert all(f"HD-BHYT-{i:03d}" in result.stdout for i in range(1, 11))


def test_dry_run_rejects_missing_case(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    row = json.loads(
        (ROOT / "data/gold/hoi_dap/cau_hoi_v1.jsonl").read_text(encoding="utf-8").splitlines()[0]
    )
    row["ca_id"] = "BHYT-99"
    path = tmp_path / "missing.jsonl"
    path.write_text(json.dumps(row, ensure_ascii=False) + "\n", encoding="utf-8")
    assert hoi_dap.main(["--tep", str(path), "--dry-run"]) == 1
    assert "BHYT-99" in capsys.readouterr().err


def test_original_evaluation_keeps_66_default_cases() -> None:
    questions = hoi_dap.load_questions(ROOT / "data/gold/hoi_dap/cau_hoi_v1.jsonl")
    assert len(questions) == 90
    cases, directories = hoi_dap.load_evaluation_cases(questions, root=ROOT)
    assert len(cases) == 66
    assert all(not case.ca_id.startswith("BHYT-") for case in cases)
    assert ROOT / "data/mock/bhyt" not in directories


def test_bhyt_case_code_ignored_in_global_mode_but_flagged_in_case_mode() -> None:
    questions = hoi_dap.load_questions(QUESTIONS)
    case_question = next(q for q in questions if q.che_do == "ca")
    global_question = next(q for q in questions if q.che_do == "chung")
    reply = AskResult(trang_thai="ok", noi_dung="Hệ thống ghi nhận ca BHYT-01 có dùng albumin.")
    identifiers = [GiaTriDinhDanh(loai="MA", gia_tri="BHYT-01")]

    assert hoi_dap.score_answer(global_question, reply, identifiers).ro_pii.dat
    case_score = hoi_dap.score_answer(case_question, reply, identifiers)
    assert not case_score.ro_pii.dat
    assert case_score.ro_pii.ly_do is not None and "MA" in case_score.ro_pii.ly_do
