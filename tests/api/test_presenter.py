"""Kiểm thử hàm trình bày không làm đổi dữ liệu đầu vào."""

from datetime import UTC, datetime
from pathlib import Path

import pytest

from app.domain.loader import load_case
from app.feedback import PhanHoi
from app.pipeline import run_case
from app.rules import load_renal_rules

ROOT = Path(__file__).resolve().parents[2]


def test_presenter_is_pure_and_uses_latest_feedback() -> None:
    from app.api.presenter import present_case, present_queue, present_record

    case = load_case(ROOT / "data/mock/demo/DEMO-02.json")
    result = run_case(case, load_renal_rules(ROOT / "data/kb/quy_tac_lieu_than.json"))
    finding = result.phat_hien[0]
    feedback = PhanHoi(
        thoi_diem=datetime(2026, 11, 16, tzinfo=UTC),
        ca_id=case.ca_id,
        ma_luat=finding.ma_luat,
        yeu_to=finding.yeu_to,
        chi_tiet_y_lenh_id=finding.chi_tiet_y_lenh_id,
        phan_hoi="bac_bo",
        nhom_ly_do="khac",
        ly_do="Đã xem",
    )
    newer = feedback.model_copy(
        update={"thoi_diem": datetime(2026, 11, 17, tzinfo=UTC), "phan_hoi": "dong_y"}
    )
    before = (case.model_dump_json(), result.model_dump_json())
    body = present_case(case, result, [newer, feedback])
    assert body.nhan_dinh.can_chu_y[0].phan_hoi.phan_hoi == "dong_y"
    assert body.nhan_dinh.can_chu_y[0].phan_hoi.thoi_diem_text == "17/11/2026 07:00"
    assert newer.thoi_diem.tzinfo is UTC
    assert body.nhan_dinh.can_chu_y[0].dien_giai_ai is None
    assert body.nhan_dinh.can_chu_y[0].de_xuat_ai is None
    assert body.nhan_dinh.can_chu_y[0].trich_dan == []
    assert present_queue([case], {case.ca_id: result}, [newer, feedback])[0].da_phan_hoi_het
    assert present_record(case, "XN-DEMO02-01").loai == "Xét nghiệm"
    assert present_record(case, "LA") is None
    assert before == (case.model_dump_json(), result.model_dump_json())


def test_unknown_calculation_evidence_cannot_open() -> None:
    from app.api.presenter import present_case
    from app.rules.types import CanCu

    case = load_case(ROOT / "data/mock/demo/DEMO-02.json")
    result = run_case(case, load_renal_rules(ROOT / "data/kb/quy_tac_lieu_than.json"))
    finding = result.phat_hien[0].model_copy(
        update={"ma_luat": "LA", "can_cu": [CanCu(loai="tinh_toan", mo_ta="Chưa xác định")]}
    )
    result = result.model_copy(update={"phat_hien": [finding]})
    evidence = present_case(case, result, []).nhan_dinh.can_chu_y[0].can_cu[0]
    assert evidence.cong_thuc is None
    assert evidence.mo_duoc is False


def test_finding_ids_preserves_legacy_id_and_disambiguates_stably() -> None:
    from app.api.presenter import finding_id, finding_ids

    case = load_case(ROOT / "data/mock/demo/DEMO-02.json")
    result = run_case(case, load_renal_rules(ROOT / "data/kb/quy_tac_lieu_than.json"))
    template = result.phat_hien[0]
    line_id = template.chi_tiet_y_lenh_id[0]
    first = template.model_copy(
        update={
            "ma_luat": "lieu_toi_da_khong_co_nguon",
            "chi_tiet_y_lenh_id": [line_id],
            "mo_ta": "Không thấy liều tối đa cho sulfamethoxazole.",
        }
    )
    second = template.model_copy(
        update={
            "ma_luat": "lieu_toi_da_khong_co_nguon",
            "chi_tiet_y_lenh_id": [line_id],
            "mo_ta": "Không thấy liều tối đa cho trimethoprim.",
        }
    )
    unique = template.model_copy(update={"ma_luat": "khac", "chi_tiet_y_lenh_id": [line_id]})

    forward = finding_ids([first, second, unique])
    reversed_ids = finding_ids([second, first, unique])
    assert len(set(forward)) == 3
    assert forward[2] == finding_id(unique) == f"khac|{line_id}"
    assert forward[0].startswith(f"lieu_toi_da_khong_co_nguon|{line_id}|")
    assert forward[1].startswith(f"lieu_toi_da_khong_co_nguon|{line_id}|")
    assert forward[0] == reversed_ids[1]
    assert forward[1] == reversed_ids[0]


def test_present_case_preserves_can_cu_and_ai_on_duplicate_findings() -> None:
    from app.api.presenter import present_ai_result, present_case
    from app.llm.schema import KetQuaLLM, NhanDinhCuoi, NhanDinhDeXuat
    from app.rules.types import CanCu

    case = load_case(ROOT / "data/mock/demo/DEMO-02.json")
    result = run_case(case, load_renal_rules(ROOT / "data/kb/quy_tac_lieu_than.json"))
    template = result.phat_hien[0]
    line_id = template.chi_tiet_y_lenh_id[0]
    f1 = template.model_copy(
        update={
            "ma_luat": "lieu_toi_da_khong_co_nguon",
            "chi_tiet_y_lenh_id": [line_id],
            "mo_ta": "Hoạt chất A thiếu ngưỡng liều tối đa.",
            "can_cu": [CanCu(loai="tai_lieu", mo_ta="Căn cứ A")],
        }
    )
    f2 = template.model_copy(
        update={
            "ma_luat": "lieu_toi_da_khong_co_nguon",
            "chi_tiet_y_lenh_id": [line_id],
            "mo_ta": "Hoạt chất B thiếu ngưỡng liều tối đa.",
            "can_cu": [CanCu(loai="tai_lieu", mo_ta="Căn cứ B")],
        }
    )
    dup_result = result.model_copy(update={"phat_hien": [f1, f2]})
    body = present_case(case, dup_result, [])
    case_rows = body.nhan_dinh.can_chu_y
    assert len(case_rows) == 2
    assert case_rows[0].nhan_dinh_id != case_rows[1].nhan_dinh_id
    assert case_rows[0].can_cu[0].mo_ta == "Căn cứ A"
    assert case_rows[1].can_cu[0].mo_ta == "Căn cứ B"

    llm = KetQuaLLM(
        trang_thai="ok",
        so_lan_goi=1,
        phien_ban_prompt="v1",
        nhan_dinh=[
            NhanDinhCuoi(
                nguon_goc="luat",
                phat_hien=f1,
                dien_giai=NhanDinhDeXuat(
                    chi_tiet_y_lenh_id=[line_id],
                    yeu_to=f1.yeu_to,
                    ket_luan=f1.ket_luan,
                    muc_do=f1.muc_do,
                    nhan_xet="Diễn giải AI cho A",
                    ban_ghi_ids=[],
                    trich_dan=[],
                    de_xuat="Đề xuất A",
                ),
            ),
            NhanDinhCuoi(
                nguon_goc="luat",
                phat_hien=f2,
                dien_giai=NhanDinhDeXuat(
                    chi_tiet_y_lenh_id=[line_id],
                    yeu_to=f2.yeu_to,
                    ket_luan=f2.ket_luan,
                    muc_do=f2.muc_do,
                    nhan_xet="Diễn giải AI cho B",
                    ban_ghi_ids=[],
                    trich_dan=[],
                    de_xuat="Đề xuất B",
                ),
            ),
        ],
    )
    ai_body = present_ai_result(case, dup_result, llm, [])
    assert ai_body.trang_thai == "xong"
    assert ai_body.nhan_dinh is not None
    ai_rows = ai_body.nhan_dinh.can_chu_y
    assert len(ai_rows) == 2
    assert ai_rows[0].nhan_dinh_id == case_rows[0].nhan_dinh_id
    assert ai_rows[1].nhan_dinh_id == case_rows[1].nhan_dinh_id
    assert ai_rows[0].dien_giai_ai == "Diễn giải AI cho A"
    assert ai_rows[1].dien_giai_ai == "Diễn giải AI cho B"
    assert ai_rows[0].can_cu[0].mo_ta == "Căn cứ A"
    assert ai_rows[1].can_cu[0].mo_ta == "Căn cứ B"


def test_duplicate_finding_feedback_is_tracked_independently(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fastapi.testclient import TestClient

    from app.api.main import create_app
    from app.api.presenter import present_case
    from app.api.service import CaseService
    from app.ui.labels import NHOM_LY_DO

    monkeypatch.setenv("AUTH_MODE", "off")
    monkeypatch.setenv("CASE_SOURCE", "file")
    monkeypatch.setenv("CDSS_AI", "off")

    case = load_case(ROOT / "data/mock/demo/DEMO-02.json")
    (tmp_path / "DEMO-02.json").write_text(case.model_dump_json(), encoding="utf-8")
    service = CaseService(
        tmp_path,
        ROOT / "data/kb/quy_tac_lieu_than.json",
        tmp_path / "phan_hoi.jsonl",
        ai_runner=None,
        asker=None,
    )
    base_result = run_case(case, load_renal_rules(ROOT / "data/kb/quy_tac_lieu_than.json"))
    template = base_result.phat_hien[0]
    line_id = template.chi_tiet_y_lenh_id[0]
    f1 = template.model_copy(
        update={
            "ma_luat": "lieu_toi_da_khong_co_nguon",
            "chi_tiet_y_lenh_id": [line_id],
            "mo_ta": "Hoạt chất A thiếu ngưỡng liều tối đa.",
        }
    )
    f2 = template.model_copy(
        update={
            "ma_luat": "lieu_toi_da_khong_co_nguon",
            "chi_tiet_y_lenh_id": [line_id],
            "mo_ta": "Hoạt chất B thiếu ngưỡng liều tối đa.",
        }
    )
    dup_result = base_result.model_copy(update={"phat_hien": [f1, f2]})
    service._ensure_cases()
    service._results = {case.ca_id: dup_result}

    detail_before = present_case(case, dup_result, [])
    nid1 = detail_before.nhan_dinh.can_chu_y[0].nhan_dinh_id
    nid2 = detail_before.nhan_dinh.can_chu_y[1].nhan_dinh_id
    assert nid1 != nid2

    with TestClient(create_app(service)) as client:
        r1 = client.post(
            "/api/cases/DEMO-02/feedback",
            json={"nhan_dinh_id": nid1, "phan_hoi": "dong_y", "ly_do": "OK 1"},
        )
        assert r1.status_code == 200
        mid = client.get("/api/cases/DEMO-02").json()
        assert mid["nhan_dinh"]["can_chu_y"][0]["phan_hoi"]["phan_hoi"] == "dong_y"
        assert mid["nhan_dinh"]["can_chu_y"][1]["phan_hoi"] is None
        assert client.get("/api/cases").json()["cases"][0]["da_phan_hoi_het"] is False

        r2 = client.post(
            "/api/cases/DEMO-02/feedback",
            json={
                "nhan_dinh_id": nid2,
                "phan_hoi": "bac_bo",
                "nhom_ly_do": NHOM_LY_DO["khac"],
                "ly_do": "OK 2",
            },
        )
        assert r2.status_code == 200
        done = client.get("/api/cases/DEMO-02").json()
        assert done["nhan_dinh"]["can_chu_y"][0]["phan_hoi"]["phan_hoi"] == "dong_y"
        assert done["nhan_dinh"]["can_chu_y"][1]["phan_hoi"]["phan_hoi"] == "bac_bo"
        assert client.get("/api/cases").json()["cases"][0]["da_phan_hoi_het"] is True


def test_present_finding_forwards_and_filters_document_url_metadata() -> None:
    from app.api.presenter import _present_finding
    from app.rules.types import CanCu
    from app.ui import view_model as vm

    case = load_case(ROOT / "data/mock/demo/DEMO-02.json")
    result = run_case(case, load_renal_rules(ROOT / "data/kb/quy_tac_lieu_than.json"))
    finding = result.phat_hien[0].model_copy(
        update={
            "can_cu": [
                CanCu(
                    loai="tai_lieu",
                    ban_ghi_id="TL-HTTPS",
                    mo_ta="Nguồn HTTPS hợp lệ",
                    url_goc="https://dailymed.nlm.nih.gov/drug.html",
                    nhan_nguon="Nhãn FDA",
                    duong_dan_muc="Dosage > Renal",
                    trich_nguyen_van="Reduce dose by 50%.",
                    trang_pdf=4,
                ),
                CanCu(
                    loai="tai_lieu",
                    ban_ghi_id="TL-HTTP",
                    mo_ta="Nguồn HTTP không an toàn",
                    url_goc="http://insecure.example.com/doc.pdf",
                    nhan_nguon="Nguồn HTTP",
                ),
                CanCu(
                    loai="tai_lieu",
                    ban_ghi_id="TL-JS",
                    mo_ta="Nguồn javascript",
                    url_goc="javascript:alert(1)",
                    nhan_nguon="Nguồn JS",
                ),
                CanCu(
                    loai="tai_lieu",
                    ban_ghi_id="TL-NONE",
                    mo_ta="Nguồn chưa có URL",
                    url_goc=None,
                    nhan_nguon="Không có URL",
                ),
            ]
        }
    )
    row = vm.finding_rows(case, [finding])[0]
    presented = _present_finding(case, finding, row, [])

    docs = presented.can_cu
    assert len(docs) == 4
    assert docs[0].url_goc == "https://dailymed.nlm.nih.gov/drug.html"
    assert docs[0].nhan_nguon == "Nhãn FDA"
    assert docs[0].duong_dan_muc == "Dosage > Renal"
    assert docs[0].trich_nguyen_van == "Reduce dose by 50%."
    assert docs[0].trang_pdf == 4
    assert docs[0].ghi_chu is None

    for unsafe_doc in docs[1:]:
        assert unsafe_doc.url_goc is None
        assert unsafe_doc.ghi_chu == "Nguyên văn đoạn nguồn sẽ có khi nối kho tri thức."


def test_present_ai_result_populates_ai_tong_hop_and_keeps_unverified_out_of_rules() -> None:
    from app.api.presenter import ai_finding_id, present_ai_result, present_case
    from app.core.types import Chunk
    from app.llm.schema import KetQuaLLM, NhanDinhCuoi, NhanDinhDeXuat, TrichDanNguon

    case = load_case(ROOT / "data/mock/demo/DEMO-02.json")
    rule_result = run_case(case, load_renal_rules(ROOT / "data/kb/quy_tac_lieu_than.json"))
    base_case = present_case(case, rule_result, [])
    first_rule = rule_result.phat_hien[0]
    line_id = first_rule.chi_tiet_y_lenh_id[0]

    chunk = Chunk(
        doan_trich_id="DT-MERO-01",
        tai_lieu_id="TL-MERO",
        muc_cha_id=None,
        nhom_nguon="nhan_thuoc",
        nguon="openfda",
        tang_tin_cay=3,
        hoat_chat_ids=["meropenem"],
        muc="lieu_than",
        duong_dan_muc="Dosage > Renal",
        loai_noi_dung="van_ban",
        ngon_ngu="en",
        phien_ban_nguon="20261102",
        url_goc="https://dailymed.nlm.nih.gov/dailymed/drugInfo.cfm?setid=mero",
        noi_dung_goc="administer one-half the recommended dose every 12 hours.",
        noi_dung_nhung="administer one-half the recommended dose every 12 hours.",
    )

    verified_dat = NhanDinhDeXuat(
        chi_tiet_y_lenh_id=[line_id],
        yeu_to=4,
        ket_luan="dat",
        muc_do=None,
        nhan_xet="Đường dùng tĩnh mạch phù hợp hồ sơ.",
        ban_ghi_ids=["XN-DEMO02-01"],
        trich_dan=[
            TrichDanNguon(
                doan_trich_id="DT-MERO-01",
                trich_nguyen_van="administer one-half the recommended dose every 12 hours.",
            )
        ],
    )
    unverified_dx = NhanDinhDeXuat(
        chi_tiet_y_lenh_id=[line_id],
        yeu_to=5,
        ket_luan="can_xem",
        muc_do="can_luu_y",
        nhan_xet="Cần kiểm tra lại liều 750 mg khi dùng kéo dài.",
        ban_ghi_ids=[],
        trich_dan=[],
        de_xuat="Đối chiếu lại y lệnh.",
    )

    llm = KetQuaLLM(
        trang_thai="ok",
        so_lan_goi=1,
        phien_ban_prompt="v1",
        nhan_dinh=[
            NhanDinhCuoi(
                nguon_goc="luat",
                phat_hien=first_rule,
                dien_giai=NhanDinhDeXuat(
                    chi_tiet_y_lenh_id=list(first_rule.chi_tiet_y_lenh_id),
                    yeu_to=first_rule.yeu_to,
                    ket_luan=first_rule.ket_luan,
                    muc_do=first_rule.muc_do,
                    nhan_xet="CrCl thấp nên cần giảm nửa liều theo nhãn FDA.",
                    ban_ghi_ids=["XN-DEMO02-01"],
                    trich_dan=[
                        TrichDanNguon(
                            doan_trich_id="DT-MERO-01",
                            trich_nguyen_van=(
                                "administer one-half the recommended dose every 12 hours."
                            ),
                        )
                    ],
                    de_xuat="Giảm nửa liều mỗi 12 giờ.",
                ),
            ),
            *[NhanDinhCuoi(nguon_goc="luat", phat_hien=ph) for ph in rule_result.phat_hien[1:]],
            NhanDinhCuoi(nguon_goc="ai_da_kiem_chung", de_xuat=verified_dat),
            NhanDinhCuoi(
                nguon_goc="ai_chua_kiem_chung",
                de_xuat=unverified_dx,
                loi_kiem_chung=["khong_co_can_cu", "so_khong_co_nguon:750"],
            ),
        ],
    )

    ai_body = present_ai_result(case, rule_result, llm, [], chunks=[chunk])
    assert ai_body.trang_thai == "xong"
    assert ai_body.nhan_dinh is not None

    rule_attention_ids = {row.nhan_dinh_id for row in base_case.nhan_dinh.can_chu_y}
    rule_passed_ids = {row.nhan_dinh_id for row in base_case.nhan_dinh.dat}
    ai_attention_ids = {row.nhan_dinh_id for row in ai_body.nhan_dinh.can_chu_y}
    ai_passed_ids = {row.nhan_dinh_id for row in ai_body.nhan_dinh.dat}

    assert rule_attention_ids.issubset(ai_attention_ids)
    assert rule_passed_ids.issubset(ai_passed_ids)

    verified_dat_id = ai_finding_id(verified_dat)
    unverified_id = ai_finding_id(unverified_dx)

    assert verified_dat_id in ai_passed_ids
    assert unverified_id not in ai_attention_ids
    assert unverified_id not in ai_passed_ids

    tong_hop = ai_body.nhan_dinh.ai_tong_hop
    assert len(tong_hop) == 3

    exp_row = next(row for row in tong_hop if row.ma_luat == first_rule.ma_luat)
    assert exp_row.nguon_goc_ma == "ai_da_kiem_chung"
    assert exp_row.nguon_goc_nhan == "AI · đã kiểm chứng"
    assert exp_row.loi_kiem_chung == []

    verified_row = next(row for row in tong_hop if row.nhan_dinh_id == verified_dat_id)
    assert verified_row.ket_luan_ma == "dat"
    assert verified_row.nguon_goc_ma == "ai_da_kiem_chung"
    assert verified_row.nguon_goc_nhan == "AI · đã kiểm chứng"
    assert verified_row.loi_kiem_chung == []

    unverified_row = next(row for row in tong_hop if row.nhan_dinh_id == unverified_id)
    assert unverified_row.nguon_goc_ma == "ai_chua_kiem_chung"
    assert unverified_row.nguon_goc_nhan == "AI · chưa có trích nguồn"
    assert unverified_row.loi_kiem_chung == [
        "Chưa gắn căn cứ hoặc trích nguồn tài liệu",
        "Có con số cần đối chiếu lại trong hồ sơ",
    ]
