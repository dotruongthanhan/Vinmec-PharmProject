"""Kiểm thử dấu câu khi ghép các đoạn tóm tắt BHYT."""

import pytest

from app.bhyt.evaluator import _build_tom_tat
from app.bhyt.models import NutKetQua


@pytest.mark.parametrize(
    ("explanations", "expected"),
    [
        (
            ("Chưa ghi nhận căn cứ theo mức ưu tiên y lệnh.", "Chưa có phiếu hội chẩn."),
            "Chưa ghi nhận căn cứ theo mức ưu tiên y lệnh; Chưa có phiếu hội chẩn.",
        ),
        (
            ("  Chưa ghi nhận căn cứ.  ", "Chưa có phiếu hội chẩn"),
            "Chưa ghi nhận căn cứ; Chưa có phiếu hội chẩn.",
        ),
        (("Chưa có phiếu hội chẩn",), "Chưa có phiếu hội chẩn."),
        (("Chưa có phiếu hội chẩn..",), "Chưa có phiếu hội chẩn."),
    ],
)
def test_summary_joins_snippets_with_one_final_period(
    explanations: tuple[str, ...], expected: str
) -> None:
    root = NutKetQua(
        phep="tat_ca",
        trang_thai="khong_du_du_lieu",
        con=[
            NutKetQua(phep="tieu_chi", trang_thai="khong_du_du_lieu", giai_thich=text)
            for text in explanations
        ],
    )

    summary = _build_tom_tat(
        "khong_du_du_lieu",
        root,
        failed_only_noi_dung=False,
        rate_conflict=False,
        conflict_rates=[],
    )

    assert summary == expected
    assert ".;" not in summary
