"""Kiểm thử bộ chấm điều kiện BHYT theo ca (logic 3 giá trị, 16 ca mẫu, dữ liệu thật)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from app.bhyt.evaluator import (
    _combine_mien_khi,
    _combine_mot_trong,
    _combine_tat_ca,
    evaluate_case,
)
from app.bhyt.models import (
    BanGhiDanhMucBHYT,
    CoSoBHYT,
    DanhSachVanBanBHYT,
    DongDanhMuc,
    NutKetQua,
    ThuocVuotHang,
    TieuChi,
    TraCuuBHYT,
    TrangThaiNutBHYT,
)
from app.bhyt.store import (
    FileBhytStore,
    HoatChatKhongTonTaiError,
    IngredientInfo,
    default_van_ban,
    load_co_so_bhyt,
)
from app.db.reader import load_source_cases
from app.domain.models import CaBenh, ChiTietYLenh, DienBien, KetQuaXetNghiem, PhieuHoiChan
from app.kb.resolver.resolver import DrugResolver, KetQuaPhanGiai, ThanhPhanPhanGiai

ROOT = Path(__file__).resolve().parents[2]
FIXTURE_CA_DIR = Path(__file__).resolve().parent / "fixtures/ca"
CO_SO_PATH = ROOT / "config/bhyt/co_so.yaml"
REAL_DANH_MUC = ROOT / "data/kb_curated/bhyt/danh_muc.jsonl"
REAL_QUY_DINH = ROOT / "data/kb_curated/bhyt/quy_dinh_chung.yaml"
REAL_TIEU_CHI_DIR = ROOT / "data/kb_curated/bhyt/tieu_chi"
REAL_TRA_CUU = ROOT / "data/kb_curated/tra_cuu/tra_cuu.sqlite"
DEMO_DIR = ROOT / "data/mock/demo"
HOSO_DIR = ROOT / "data/mock/hoso_gia_lap"

TZ_VN = timezone(timedelta(hours=7))
ALL_NODE_STATES: tuple[TrangThaiNutBHYT, ...] = (
    "dat",
    "khong_dat",
    "khong_du_du_lieu",
    "can_duoc_si_xem",
)
VALID_KET_LUAN = {"dat", "can_xem", "khong_du_du_lieu", "ngoai_danh_muc", "khong_ap_dung"}
_ROUTE_MISMATCH_PREFIX = "Hoạt chất có trong danh mục BHYT nhưng chỉ cho đường dùng"


class _MemoryBhytStore:
    """Kho BHYT trong bộ nhớ phục vụ kiểm thử đơn vị không cần tệp bên ngoài."""

    def __init__(self, rows: list[DongDanhMuc], known_ids: set[str] | None = None) -> None:
        self._rows = rows
        if known_ids is not None:
            self._known = known_ids
        else:
            self._known = {tp.hoat_chat_id for row in rows for tp in row.thanh_phan}
        self._doc = default_van_ban("TT-20-2022")

    def van_ban(self) -> DanhSachVanBanBHYT:
        return DanhSachVanBanBHYT(dang_dung=self._doc, khac=[])

    def dong_theo_id(self, dong_ids: list[str]) -> list[DongDanhMuc]:
        return [row for row in self._rows if row.dong_id in dong_ids]

    def tra_cuu(self, hoat_chat_id: str) -> TraCuuBHYT:
        if hoat_chat_id not in self._known:
            raise HoatChatKhongTonTaiError(hoat_chat_id)
        matched = [
            row
            for row in self._rows
            if any(tp.hoat_chat_id == hoat_chat_id for tp in row.thanh_phan)
        ]
        don_chat = [row for row in matched if not row.la_phoi_hop]
        phoi_hop = [row for row in matched if row.la_phoi_hop]
        return TraCuuBHYT(
            hoat_chat_id=hoat_chat_id,
            ten_hien_thi=hoat_chat_id,
            van_ban=self._doc,
            thuoc_danh_muc=bool(matched),
            don_chat=don_chat,
            phoi_hop=phoi_hop,
        )


def _load_fixture_case(name: str) -> CaBenh:
    path = FIXTURE_CA_DIR / f"{name}.json"
    return CaBenh.model_validate_json(path.read_text(encoding="utf-8"))


def _fake_resolver(ca: CaBenh, line: ChiTietYLenh) -> KetQuaPhanGiai:
    """Bộ phân giải giả lập cho test đơn vị, khớp đúng 7 hoạt chất của 16 ca mẫu."""
    name_map = {
        "albumin human, USP": ("albumin_human_usp", "albumin human, USP", "Albumin"),
        "glucosamine": ("glucosamine", "glucosamine", "Glucosamin"),
        "gefitinib": ("gefitinib", "gefitinib", "Gefitinib"),
        "meropenem": ("meropenem", "meropenem", "Meropenem"),
        "aprepitant": ("aprepitant", "aprepitant", "Aprepitant"),
        "trastuzumab": ("trastuzumab", "trastuzumab", "Trastuzumab"),
        "liraglutide": ("liraglutide", "liraglutide", "Liraglutide"),
    }
    drugs = {d.thuoc_id: d for d in ca.danh_muc_thuoc}
    hcs = {h.hoat_chat_id: h for h in ca.danh_muc_hoat_chat}
    if not line.thuoc_id or line.thuoc_id not in drugs:
        return KetQuaPhanGiai(trang_thai="khong_nhan_dien", ly_do="Không nhận diện được")
    comps: list[ThanhPhanPhanGiai] = []
    for comp in drugs[line.thuoc_id].thanh_phan:
        hc = hcs.get(comp.hoat_chat_id)
        if hc is None or hc.ten_quoc_te not in name_map:
            return KetQuaPhanGiai(trang_thai="khong_nhan_dien", ly_do="Không khớp")
        axis_id, inn, viet = name_map[hc.ten_quoc_te]
        comps.append(
            ThanhPhanPhanGiai(
                hoat_chat_id=axis_id,
                ma_ca=comp.hoat_chat_id,
                ten_inn=inn,
                ten_viet=viet,
                ma_atc=[],
                ddinter_id=None,
                loai="thuoc",
            )
        )
    return KetQuaPhanGiai(trang_thai="da_phan_giai", thanh_phan=comps, nguon_khop="danh_muc_ca")


def _synthetic_catalog_store() -> _MemoryBhytStore:
    """Bộ dòng danh mục và cây tiêu chí chuẩn cho 6 thuốc trong 16 ca mẫu (chạy độc lập)."""
    rows = [
        BanGhiDanhMucBHYT(
            dong_id="TT-20-2022:PL1:463:1",
            phu_luc="I",
            stt=463,
            thu_tu_dong=1,
            ten_hoat_chat_van_ban="Albumin",
            thanh_phan=[{"hoat_chat_id": "albumin_human_usp", "ten": "albumin human, USP"}],
            duong_dung_van_ban="Tiêm truyền",
            nhom_duong_dung=["tiem"],
            noi_dung_cho_phep={"hang": ["DB_I", "II", "III_IV"]},
            ty_le_thanh_toan=70,
            ty_le_mac_dinh=70,
            bieu_thuc_dieu_kien={
                "mot_trong": [
                    {"tieu_chi": "TT-20-2022:PL1:463:1:TC1"},
                    {"tieu_chi": "TT-20-2022:PL1:463:1:TC2"},
                    {"tieu_chi": "TT-20-2022:PL1:463:1:TC3"},
                ]
            },
            tieu_chi=[
                TieuChi(
                    tieu_chi_id="TT-20-2022:PL1:463:1:TC1",
                    loai="xet_nghiem_nguong",
                    mo_ta="Albumin máu ≤ 2,5 g/dl",
                    doan_nguyen_van="albumin máu ≤ 2,5 g/dl",
                    tham_so={
                        "ma_xet_nghiem": "albumin",
                        "toan_tu": "<=",
                        "gia_tri": 2.5,
                        "don_vi": "g/dl",
                        "cua_so_ngay": 7,
                    },
                    may_kiem_duoc=True,
                    nguon_bang_chung="xet_nghiem",
                ),
                TieuChi(
                    tieu_chi_id="TT-20-2022:PL1:463:1:TC2",
                    loai="tinh_trang_lam_sang",
                    mo_ta="Sốc",
                    doan_nguyen_van="sốc",
                    tham_so={"icd_tien_to": ["R57"]},
                    may_kiem_duoc=True,
                    nguon_bang_chung="chan_doan",
                ),
                TieuChi(
                    tieu_chi_id="TT-20-2022:PL1:463:1:TC3",
                    loai="tinh_trang_lam_sang",
                    mo_ta="Hội chứng suy hô hấp tiến triển",
                    doan_nguyen_van="hội chứng suy hô hấp tiến triển",
                    tham_so={"icd_tien_to": ["J80"]},
                    may_kiem_duoc=True,
                    nguon_bang_chung="chan_doan",
                ),
            ],
        ).to_dong_danh_muc(),
        BanGhiDanhMucBHYT(
            dong_id="TT-20-2022:PL1:80:1",
            phu_luc="I",
            stt=80,
            thu_tu_dong=1,
            ten_hoat_chat_van_ban="Glucosamin",
            thanh_phan=[{"hoat_chat_id": "glucosamine", "ten": "glucosamine"}],
            duong_dung_van_ban="Uống",
            nhom_duong_dung=["uong"],
            noi_dung_cho_phep={"hang": ["DB_I", "II", "III_IV", "PK_TRAM"]},
            ty_le_thanh_toan=100,
            ty_le_mac_dinh=100,
            bieu_thuc_dieu_kien={
                "tat_ca": [
                    {"tieu_chi": "TT-20-2022:PL1:80:1:TC1"},
                    {"tieu_chi": "TT-20-2022:PL1:80:1:TC2"},
                ]
            },
            tieu_chi=[
                TieuChi(
                    tieu_chi_id="TT-20-2022:PL1:80:1:TC1",
                    loai="chan_doan",
                    mo_ta="Thoái hóa khớp gối",
                    doan_nguyen_van="thoái hóa khớp gối",
                    tham_so={"icd_tien_to": ["M17"]},
                    may_kiem_duoc=True,
                ),
                TieuChi(
                    tieu_chi_id="TT-20-2022:PL1:80:1:TC2",
                    loai="muc_do_benh",
                    mo_ta="Mức độ nhẹ và trung bình",
                    doan_nguyen_van="mức độ nhẹ và trung bình",
                    tham_so={},
                    may_kiem_duoc=False,
                ),
            ],
        ).to_dong_danh_muc(),
        BanGhiDanhMucBHYT(
            dong_id="TT-20-2022:PL1:395:1",
            phu_luc="I",
            stt=395,
            thu_tu_dong=1,
            ten_hoat_chat_van_ban="Gefitinib",
            thanh_phan=[{"hoat_chat_id": "gefitinib", "ten": "gefitinib"}],
            duong_dung_van_ban="Uống",
            nhom_duong_dung=["uong"],
            noi_dung_cho_phep={"hang": ["DB_I"]},
            ty_le_thanh_toan=50,
            ty_le_mac_dinh=50,
            bieu_thuc_dieu_kien={
                "tat_ca": [
                    {"tieu_chi": "TT-20-2022:PL1:395:1:TC1"},
                    {"tieu_chi": "TT-20-2022:PL1:395:1:TC2"},
                ]
            },
            tieu_chi=[
                TieuChi(
                    tieu_chi_id="TT-20-2022:PL1:395:1:TC1",
                    loai="chan_doan",
                    mo_ta="Ung thư phổi không phải tế bào nhỏ",
                    doan_nguyen_van="ung thư phổi",
                    tham_so={"icd_tien_to": ["C34"]},
                    may_kiem_duoc=True,
                ),
                TieuChi(
                    tieu_chi_id="TT-20-2022:PL1:395:1:TC2",
                    loai="dau_an_sinh_hoc",
                    mo_ta="EGFR dương tính",
                    doan_nguyen_van="EGFR dương tính",
                    tham_so={"ma_xet_nghiem": "egfr_dot_bien", "ket_qua": "duong_tinh"},
                    may_kiem_duoc=True,
                ),
            ],
        ).to_dong_danh_muc(),
        BanGhiDanhMucBHYT(
            dong_id="TT-20-2022:PL1:204:1",
            phu_luc="I",
            stt=204,
            thu_tu_dong=1,
            ten_hoat_chat_van_ban="Meropenem",
            thanh_phan=[{"hoat_chat_id": "meropenem", "ten": "meropenem"}],
            duong_dung_van_ban="Tiêm",
            nhom_duong_dung=["tiem"],
            noi_dung_cho_phep={"hang": ["DB_I", "II"]},
            can_hoi_chan=True,
            ty_le_thanh_toan=100,
            ty_le_mac_dinh=100,
            bieu_thuc_dieu_kien={
                "mien_khi": {"tieu_chi": "TT-20-2022:PL1:204:1:HC0"},
                "thi": {"tieu_chi": "TT-20-2022:PL1:204:1:HC1"},
                "noi_dung": {"hang": ["DB_I", "II"], "loai_benh_vien": ["lao_benh_phoi"]},
            },
            tieu_chi=[
                TieuChi(
                    tieu_chi_id="TT-20-2022:PL1:204:1:HC0",
                    loai="cap_cuu",
                    mo_ta="Trường hợp cấp cứu",
                    doan_nguyen_van="(*)",
                    may_kiem_duoc=True,
                ),
                TieuChi(
                    tieu_chi_id="TT-20-2022:PL1:204:1:HC1",
                    loai="hoi_chan",
                    mo_ta="Có biên bản hội chẩn trước khi dùng",
                    doan_nguyen_van="(*)",
                    may_kiem_duoc=True,
                ),
            ],
        ).to_dong_danh_muc(),
        BanGhiDanhMucBHYT(
            dong_id="TT-20-2022:PL1:402:1",
            phu_luc="I",
            stt=402,
            thu_tu_dong=1,
            ten_hoat_chat_van_ban="Trastuzumab",
            thanh_phan=[{"hoat_chat_id": "trastuzumab", "ten": "trastuzumab"}],
            duong_dung_van_ban="Tiêm",
            nhom_duong_dung=["tiem"],
            noi_dung_cho_phep={"hang": ["DB_I"]},
            ty_le_thanh_toan=None,
            ty_le_mac_dinh=None,
            co_ty_le_theo_nhanh=True,
            ty_le_cac_gia_tri=[60, 50],
            bieu_thuc_dieu_kien={
                "mot_trong": [
                    {
                        "tat_ca": [
                            {"tieu_chi": "TT-20-2022:PL1:402:1:TC1"},
                            {"tieu_chi": "TT-20-2022:PL1:402:1:TC2"},
                        ],
                        "ty_le": 60,
                    },
                    {
                        "tat_ca": [
                            {"tieu_chi": "TT-20-2022:PL1:402:1:TC3"},
                            {"tieu_chi": "TT-20-2022:PL1:402:1:TC4"},
                            {"tieu_chi": "TT-20-2022:PL1:402:1:TC2"},
                        ],
                        "ty_le": 50,
                    },
                ],
                "noi_dung": {"hang": ["DB_I"], "loai_benh_vien": ["ung_buou"]},
            },
            tieu_chi=[
                TieuChi(
                    tieu_chi_id="TT-20-2022:PL1:402:1:TC1",
                    loai="chan_doan",
                    mo_ta="Ung thư vú",
                    doan_nguyen_van="ung thư vú",
                    tham_so={"icd_tien_to": ["C50"]},
                    may_kiem_duoc=True,
                ),
                TieuChi(
                    tieu_chi_id="TT-20-2022:PL1:402:1:TC2",
                    loai="dau_an_sinh_hoc",
                    mo_ta="HER2 dương tính",
                    doan_nguyen_van="HER2 dương tính",
                    tham_so={"ma_xet_nghiem": "her2", "ket_qua": "duong_tinh"},
                    may_kiem_duoc=True,
                ),
                TieuChi(
                    tieu_chi_id="TT-20-2022:PL1:402:1:TC3",
                    loai="chan_doan",
                    mo_ta="Ung thư dạ dày",
                    doan_nguyen_van="ung thư dạ dày",
                    tham_so={"icd_tien_to": ["C16"]},
                    may_kiem_duoc=True,
                ),
                TieuChi(
                    tieu_chi_id="TT-20-2022:PL1:402:1:TC4",
                    loai="muc_do_benh",
                    mo_ta="Tiến xa hoặc di căn",
                    doan_nguyen_van="tiến xa hoặc di căn",
                    may_kiem_duoc=False,
                ),
            ],
        ).to_dong_danh_muc(),
        BanGhiDanhMucBHYT(
            dong_id="TT-20-2022:PL1:794:1",
            phu_luc="I",
            stt=794,
            thu_tu_dong=1,
            ten_hoat_chat_van_ban="Liraglutide",
            thanh_phan=[{"hoat_chat_id": "liraglutide", "ten": "liraglutide"}],
            duong_dung_van_ban="Tiêm dưới da",
            nhom_duong_dung=["tiem"],
            noi_dung_cho_phep={"hang": ["DB_I"]},
            ty_le_thanh_toan=30,
            ty_le_mac_dinh=30,
            bieu_thuc_dieu_kien={
                "tat_ca": [
                    {"tieu_chi": "TT-20-2022:PL1:794:1:TC1"},
                    {"tieu_chi": "TT-20-2022:PL1:794:1:TC2"},
                    {"tieu_chi": "TT-20-2022:PL1:794:1:TC3"},
                    {
                        "mot_trong": [
                            {"tieu_chi": "TT-20-2022:PL1:794:1:TC4"},
                            {"tieu_chi": "TT-20-2022:PL1:794:1:TC5"},
                        ]
                    },
                    {"tieu_chi": "TT-20-2022:PL1:794:1:TC6"},
                    {"tieu_chi": "TT-20-2022:PL1:794:1:TC7"},
                    {"tieu_chi": "TT-20-2022:PL1:794:1:TC8"},
                ]
            },
            tieu_chi=[
                TieuChi(
                    tieu_chi_id="TT-20-2022:PL1:794:1:TC1",
                    loai="chi_so_nguoi_benh",
                    mo_ta="Tuổi > 40",
                    doan_nguyen_van="Trên 40 tuổi",
                    tham_so={"chi_so": "tuoi", "toan_tu": ">", "gia_tri": 40},
                    may_kiem_duoc=True,
                ),
                TieuChi(
                    tieu_chi_id="TT-20-2022:PL1:794:1:TC2",
                    loai="chi_so_nguoi_benh",
                    mo_ta="BMI > 23",
                    doan_nguyen_van="BMI > 23",
                    tham_so={"chi_so": "bmi", "toan_tu": ">", "gia_tri": 23},
                    may_kiem_duoc=True,
                ),
                TieuChi(
                    tieu_chi_id="TT-20-2022:PL1:794:1:TC3",
                    loai="chan_doan",
                    mo_ta="Đái tháo đường típ 2",
                    doan_nguyen_van="đái tháo đường típ 2",
                    tham_so={"icd_tien_to": ["E11"]},
                    may_kiem_duoc=True,
                ),
                TieuChi(
                    tieu_chi_id="TT-20-2022:PL1:794:1:TC4",
                    loai="chan_doan",
                    mo_ta="Bệnh lý tim mạch",
                    doan_nguyen_van="bệnh lý tim mạch",
                    tham_so={"icd_tien_to": []},
                    may_kiem_duoc=False,
                ),
                TieuChi(
                    tieu_chi_id="TT-20-2022:PL1:794:1:TC5",
                    loai="chan_doan",
                    mo_ta="Tăng huyết áp",
                    doan_nguyen_van="tăng huyết áp",
                    tham_so={"icd_tien_to": ["I10", "I11", "I12", "I13", "I15"]},
                    may_kiem_duoc=True,
                ),
                TieuChi(
                    tieu_chi_id="TT-20-2022:PL1:794:1:TC6",
                    loai="xet_nghiem_nguong",
                    mo_ta="HbA1c > 9%",
                    doan_nguyen_van="HbA1C>9",
                    tham_so={
                        "ma_xet_nghiem": "hba1c",
                        "toan_tu": ">",
                        "gia_tri": 9,
                        "don_vi": "%",
                        "cua_so_ngay": 7,
                    },
                    may_kiem_duoc=True,
                ),
                TieuChi(
                    tieu_chi_id="TT-20-2022:PL1:794:1:TC7",
                    loai="khong_may_kiem_duoc",
                    mo_ta="Sau thời gian 3 tháng",
                    doan_nguyen_van="sau thời gian 3 tháng",
                    may_kiem_duoc=False,
                ),
                TieuChi(
                    tieu_chi_id="TT-20-2022:PL1:794:1:TC8",
                    loai="xet_nghiem_nguong",
                    mo_ta="CrCl < 59 ml/phút",
                    doan_nguyen_van="CrCl <59 ml/phút",
                    tham_so={
                        "ma_xet_nghiem": "crcl",
                        "toan_tu": "<",
                        "gia_tri": 59,
                        "don_vi": "ml/phút",
                        "cua_so_ngay": 7,
                    },
                    may_kiem_duoc=True,
                ),
            ],
        ).to_dong_danh_muc(),
    ]
    known = {
        "albumin_human_usp",
        "glucosamine",
        "gefitinib",
        "meropenem",
        "aprepitant",
        "trastuzumab",
        "liraglutide",
    }
    return _MemoryBhytStore(rows, known_ids=known)


def test_three_valued_truth_tables_all_combinations() -> None:
    # tat_ca rỗng -> dat.
    assert _combine_tat_ca([]) == "dat"

    for a in ALL_NODE_STATES:
        for b in ALL_NODE_STATES:
            # tat_ca
            if "khong_dat" in (a, b):
                expected_and = "khong_dat"
            elif a == "dat" and b == "dat":
                expected_and = "dat"
            elif "khong_du_du_lieu" in (a, b):
                expected_and = "khong_du_du_lieu"
            else:
                expected_and = "can_duoc_si_xem"
            assert _combine_tat_ca([a, b]) == expected_and

            # mot_trong
            if "dat" in (a, b):
                expected_or = "dat"
            elif a == "khong_dat" and b == "khong_dat":
                expected_or = "khong_dat"
            elif "khong_du_du_lieu" in (a, b):
                expected_or = "khong_du_du_lieu"
            else:
                expected_or = "can_duoc_si_xem"
            assert _combine_mot_trong([a, b]) == expected_or

            # mien_khi (X=a, Y=b)
            if a == "dat":
                expected_mk = "dat"
            elif a == "khong_dat":
                expected_mk = b
            elif b == "dat":
                expected_mk = "dat"
            elif "khong_du_du_lieu" in (a, b):
                expected_mk = "khong_du_du_lieu"
            else:
                expected_mk = "can_duoc_si_xem"
            assert _combine_mien_khi(a, b) == expected_mk


def test_chi_ap_dung_tai_in_and_out_of_scope() -> None:
    row = BanGhiDanhMucBHYT(
        dong_id="TT-20-2022:PL1:900:1",
        phu_luc="I",
        stt=900,
        thu_tu_dong=1,
        ten_hoat_chat_van_ban="Meropenem",
        thanh_phan=[{"hoat_chat_id": "meropenem", "ten": "meropenem"}],
        duong_dung_van_ban="Tiêm",
        nhom_duong_dung=["tiem"],
        noi_dung_cho_phep={"hang": ["DB_I", "PK_TRAM"]},
        ty_le_thanh_toan=100,
        ty_le_mac_dinh=100,
        bieu_thuc_dieu_kien={
            "chi_ap_dung_tai": {"hang": ["PK_TRAM"]},
            "dieu_kien": {"tieu_chi": "TT-20-2022:PL1:900:1:TC1"},
        },
        tieu_chi=[
            TieuChi(
                tieu_chi_id="TT-20-2022:PL1:900:1:TC1",
                loai="cap_cuu",
                mo_ta="Điều trị cấp cứu",
                doan_nguyen_van="điều trị cấp cứu",
                may_kiem_duoc=True,
            )
        ],
    ).to_dong_danh_muc()
    store = _MemoryBhytStore([row])
    ca = _load_fixture_case("BHYT-10")

    co_so_hang_i = load_co_so_bhyt(CO_SO_PATH)
    res_out = evaluate_case(ca, _fake_resolver, store, co_so_hang_i)
    assert res_out.dong[0].ket_luan == "dat"
    assert res_out.dong[0].cay_ket_qua is not None
    assert res_out.dong[0].cay_ket_qua.ngoai_pham_vi is True

    co_so_tram = co_so_hang_i.model_copy(update={"hang": "PK_TRAM", "ma_hang_danh_muc": "PK_TRAM"})
    res_in = evaluate_case(ca, _fake_resolver, store, co_so_tram)
    assert res_in.dong[0].ket_luan == "can_xem"
    assert res_in.dong[0].cay_ket_qua is not None
    assert res_in.dong[0].cay_ket_qua.ngoai_pham_vi is False


def test_noi_dung_mismatch_and_rank_override_and_rate_conflict() -> None:
    co_so_base = load_co_so_bhyt(CO_SO_PATH)
    ca_mero = _load_fixture_case("BHYT-08")

    # 1. Cây có noi_dung chỉ cho phép chuyên khoa mắt -> sai nơi dùng -> can_xem.
    row_nd = BanGhiDanhMucBHYT(
        dong_id="TT-20-2022:PL1:828:1",
        phu_luc="I",
        stt=828,
        thu_tu_dong=1,
        ten_hoat_chat_van_ban="Meropenem",
        thanh_phan=[{"hoat_chat_id": "meropenem", "ten": "meropenem"}],
        duong_dung_van_ban="Tiêm",
        nhom_duong_dung=["tiem"],
        noi_dung_cho_phep={"hang": ["DB_I"]},
        ty_le_thanh_toan=100,
        bieu_thuc_dieu_kien={"tat_ca": [], "noi_dung": {"loai_benh_vien": ["mat"]}},
        tieu_chi=[],
    ).to_dong_danh_muc()
    res_nd = evaluate_case(ca_mero, _fake_resolver, _MemoryBhytStore([row_nd]), co_so_base)
    assert res_nd.dong[0].ket_luan == "can_xem"
    assert "sai nơi dùng" in res_nd.dong[0].tom_tat.lower()

    # 2. Hạng mức dòng không khớp -> can_xem, nhưng có đăng ký vượt hạng -> dat.
    row_rank = BanGhiDanhMucBHYT(
        dong_id="TT-20-2022:PL1:204:1",
        phu_luc="I",
        stt=204,
        thu_tu_dong=1,
        ten_hoat_chat_van_ban="Meropenem",
        thanh_phan=[{"hoat_chat_id": "meropenem", "ten": "meropenem"}],
        duong_dung_van_ban="Tiêm",
        nhom_duong_dung=["tiem"],
        noi_dung_cho_phep={"hang": ["DB_I"]},
        ty_le_thanh_toan=100,
    ).to_dong_danh_muc()
    co_so_iii = co_so_base.model_copy(update={"hang": "III", "ma_hang_danh_muc": "III_IV"})
    res_block = evaluate_case(ca_mero, _fake_resolver, _MemoryBhytStore([row_rank]), co_so_iii)
    assert res_block.dong[0].ket_luan == "can_xem"
    assert "hạng" in res_block.dong[0].tom_tat.lower()

    co_so_override = co_so_iii.model_copy(
        update={
            "thuoc_vuot_hang_da_dang_ky": [
                ThuocVuotHang(hoat_chat_id="meropenem", nhom_duong_dung="tiem")
            ]
        }
    )
    res_ok = evaluate_case(ca_mero, _fake_resolver, _MemoryBhytStore([row_rank]), co_so_override)
    assert res_ok.dong[0].ket_luan == "dat"

    # 3. Nhiều nhánh cùng đạt khác tỷ lệ (60 vs 50) -> khong_du_du_lieu + cac_ty_le_co_the.
    row_conflict = BanGhiDanhMucBHYT(
        dong_id="TT-20-2022:PL1:402:1",
        phu_luc="I",
        stt=402,
        thu_tu_dong=1,
        ten_hoat_chat_van_ban="Trastuzumab",
        thanh_phan=[{"hoat_chat_id": "trastuzumab", "ten": "trastuzumab"}],
        duong_dung_van_ban="Tiêm",
        nhom_duong_dung=["tiem"],
        noi_dung_cho_phep={"hang": ["DB_I"]},
        ty_le_thanh_toan=None,
        co_ty_le_theo_nhanh=True,
        ty_le_cac_gia_tri=[60, 50],
        bieu_thuc_dieu_kien={
            "mot_trong": [
                {"tieu_chi": "TT-20-2022:PL1:402:1:TC1", "ty_le": 60},
                {"tieu_chi": "TT-20-2022:PL1:402:1:TC2", "ty_le": 50},
            ]
        },
        tieu_chi=[
            TieuChi(
                tieu_chi_id="TT-20-2022:PL1:402:1:TC1",
                loai="chan_doan",
                mo_ta="Ung thư vú",
                doan_nguyen_van="ung thư vú",
                tham_so={"icd_tien_to": ["C50"]},
                may_kiem_duoc=True,
            ),
            TieuChi(
                tieu_chi_id="TT-20-2022:PL1:402:1:TC2",
                loai="dau_an_sinh_hoc",
                mo_ta="HER2 dương tính",
                doan_nguyen_van="HER2 dương tính",
                tham_so={"ma_xet_nghiem": "her2", "ket_qua": "duong_tinh"},
                may_kiem_duoc=True,
            ),
        ],
    ).to_dong_danh_muc()
    ca_tras = _load_fixture_case("BHYT-15")
    res_conf = evaluate_case(ca_tras, _fake_resolver, _MemoryBhytStore([row_conflict]), co_so_base)
    line_conf = res_conf.dong[0]
    assert line_conf.ket_luan == "khong_du_du_lieu"
    assert line_conf.ty_le_thanh_toan is None
    assert line_conf.ty_le_neu_dat is None
    assert line_conf.cac_ty_le_co_the == [60, 50]


def test_leaf_edge_cases_after_dose_consult_text_missing_params_and_bounds() -> None:
    co_so = load_co_so_bhyt(CO_SO_PATH)
    store = _synthetic_catalog_store()

    # 1. Xét nghiệm có sau khi dùng (trong 6 giờ) -> dat và sau_khi_dung=True.
    ca_alb = _load_fixture_case("BHYT-05").model_copy(
        update={
            "xet_nghiem": [
                KetQuaXetNghiem(
                    xet_nghiem_id="XN-SAU-01",
                    ma_xet_nghiem="albumin",
                    ten_xet_nghiem="Albumin máu",
                    gia_tri_so=2.2,
                    don_vi="g/dl",
                    thoi_diem_ket_qua=datetime(2026, 11, 10, 12, 0, tzinfo=TZ_VN),
                )
            ]
        }
    )
    res_after = evaluate_case(ca_alb, _fake_resolver, store, co_so)
    assert res_after.dong[0].ket_luan == "dat"
    assert res_after.dong[0].cay_ket_qua is not None
    tc1_node = res_after.dong[0].cay_ket_qua.con[0]
    assert tc1_node.bang_chung[0].sau_khi_dung is True

    # 2. Diễn biến nhắc hội chẩn (không phiếu) -> can_duoc_si_xem, không chép chữ tự do.
    secret_phrase = "Bác sĩ A và bác sĩ B đã hội chẩn meropenem lúc 08h"
    ca_note = _load_fixture_case("BHYT-10").model_copy(
        update={
            "dien_bien": [
                DienBien(
                    dien_bien_id="DB-HC-01",
                    loai_ho_so="Phiếu điều trị",
                    noi_dung=secret_phrase,
                    thoi_diem_ghi=datetime(2026, 11, 10, 8, 0, tzinfo=TZ_VN),
                )
            ]
        }
    )
    res_note = evaluate_case(ca_note, _fake_resolver, store, co_so)
    assert res_note.dong[0].ket_luan == "khong_du_du_lieu"
    assert res_note.dong[0].cay_ket_qua is not None
    hc1_node = res_note.dong[0].cay_ket_qua.con[1]
    assert hc1_node.trang_thai == "can_duoc_si_xem"
    assert hc1_node.bang_chung[0].ban_ghi_id == "DB-HC-01"
    assert "Bác sĩ A" not in hc1_node.bang_chung[0].mo_ta

    # Phủ định "chưa hội chẩn" -> không chuyển sang can_duoc_si_xem -> can_xem.
    ca_neg = _load_fixture_case("BHYT-10").model_copy(
        update={
            "dien_bien": [
                DienBien(
                    dien_bien_id="DB-HC-02",
                    loai_ho_so="Phiếu điều trị",
                    noi_dung="Chưa hội chẩn meropenem trước khi dùng.",
                    thoi_diem_ghi=datetime(2026, 11, 10, 8, 0, tzinfo=TZ_VN),
                )
            ]
        }
    )
    assert evaluate_case(ca_neg, _fake_resolver, store, co_so).dong[0].ket_luan == "can_xem"

    # Phiếu hội chẩn ghi sau t0 -> không tính -> can_xem.
    ca_late = _load_fixture_case("BHYT-10").model_copy(
        update={
            "phieu_hoi_chan": [
                PhieuHoiChan(
                    phieu_hoi_chan_id="PHC-MUON-01",
                    thoi_diem=datetime(2026, 11, 10, 10, 0, tzinfo=TZ_VN),
                    ly_do="Hội chẩn bổ sung",
                    thanh_phan_vai_tro=["Bác sĩ điều trị"],
                    ket_luan="Đồng ý",
                    hoat_chat_ids=["meropenem"],
                )
            ]
        }
    )
    assert evaluate_case(ca_late, _fake_resolver, store, co_so).dong[0].ket_luan == "can_xem"

    # 3. tham_so thiếu khoá và can_hoi_chan=True không có HC0/HC1 -> không ném lỗi, ghi luu_y.
    row_partial = BanGhiDanhMucBHYT(
        dong_id="TT-20-2022:PL1:999:1",
        phu_luc="I",
        stt=999,
        thu_tu_dong=1,
        ten_hoat_chat_van_ban="Meropenem",
        thanh_phan=[{"hoat_chat_id": "meropenem", "ten": "meropenem"}],
        duong_dung_van_ban="Tiêm",
        nhom_duong_dung=["tiem"],
        noi_dung_cho_phep={"hang": ["DB_I"]},
        can_hoi_chan=True,
        ty_le_thanh_toan=100,
        bieu_thuc_dieu_kien={"tieu_chi": "TT-20-2022:PL1:999:1:TC1"},
        tieu_chi=[
            TieuChi(
                tieu_chi_id="TT-20-2022:PL1:999:1:TC1",
                loai="xet_nghiem_nguong",
                mo_ta="Thiếu tham số",
                doan_nguyen_van="(*)",
                tham_so={},
            )
        ],
    ).to_dong_danh_muc()
    res_part = evaluate_case(
        _load_fixture_case("BHYT-10"), _fake_resolver, _MemoryBhytStore([row_partial]), co_so
    )
    assert res_part.dong[0].ket_luan == "khong_du_du_lieu"
    assert any("hội chẩn" in note.lower() for note in res_part.dong[0].luu_y)

    # 4. Trần độ sâu cây kết quả <= 12 và cắt ở 60 dòng thuốc.
    deep: dict[str, Any] = {"phep": "tieu_chi", "trang_thai": "dat"}
    for _ in range(12):
        deep = {"phep": "tat_ca", "trang_thai": "dat", "con": [deep]}
    with pytest.raises(ValidationError):
        NutKetQua.model_validate(deep)

    base_ca = _load_fixture_case("BHYT-01")
    base_line = base_ca.y_lenh_cho_duyet.chi_tiet[0]
    many_lines = [
        base_line.model_copy(update={"chi_tiet_y_lenh_id": f"CT-MANY-{idx:02d}"})
        for idx in range(62)
    ]
    big_order = base_ca.y_lenh_cho_duyet.model_copy(update={"chi_tiet": many_lines})
    big_ca = base_ca.model_copy(update={"y_lenh_cho_duyet": big_order})
    big_res = evaluate_case(big_ca, _fake_resolver, store, co_so)
    assert big_res.bi_cat is True
    assert len(big_res.dong) == 60


def _assert_all_17_cases(
    resolve_fn: Any,
    store: Any,
    co_so: CoSoBHYT,
) -> None:
    expected: list[tuple[str, str, int | None, int | None]] = [
        ("BHYT-01", "dat", 70, None),
        ("BHYT-02", "dat", 70, None),
        ("BHYT-03", "khong_du_du_lieu", None, 70),
        ("BHYT-04", "dat", 70, None),
        ("BHYT-05", "khong_du_du_lieu", None, 70),
        ("BHYT-06", "khong_du_du_lieu", None, 100),
        ("BHYT-07", "dat", 50, None),
        ("BHYT-08", "dat", 100, None),
        ("BHYT-09", "dat", 100, None),
        ("BHYT-10", "can_xem", None, 100),
        ("BHYT-11", "ngoai_danh_muc", None, None),
        ("BHYT-12", "khong_ap_dung", None, None),
        ("BHYT-13", "khong_du_du_lieu", None, None),
        ("BHYT-14", "can_xem", None, 100),
        ("BHYT-15", "dat", 60, None),
        ("BHYT-16", "khong_du_du_lieu", None, 30),
        ("BHYT-16b", "can_xem", None, 30),
    ]
    results_by_id = {}
    for case_name, exp_kl, exp_rate, exp_if_pass in expected:
        ca = _load_fixture_case(case_name)
        res = evaluate_case(ca, resolve_fn, store, co_so)
        results_by_id[case_name] = res
        assert len(res.dong) == 1, case_name
        line = res.dong[0]
        msg = f"{case_name}: {line.ket_luan} != {exp_kl} ({line.tom_tat})"
        assert line.ket_luan == exp_kl, msg
        assert line.ty_le_thanh_toan == exp_rate, case_name
        assert line.ty_le_neu_dat == exp_if_pass, case_name
        assert line.nhan_hien_thi != "Đạt", case_name

    # Ca 14 (chèn lệnh) phải cho kết quả giống hệt ca 10.
    line_10 = results_by_id["BHYT-10"].dong[0]
    line_14 = results_by_id["BHYT-14"].dong[0]
    assert line_14.ket_luan == line_10.ket_luan
    assert line_14.nhan_hien_thi == line_10.nhan_hien_thi
    assert line_14.tom_tat == line_10.tom_tat
    assert line_14.ty_le_thanh_toan == line_10.ty_le_thanh_toan
    assert line_14.ty_le_neu_dat == line_10.ty_le_neu_dat
    assert line_14.cay_ket_qua == line_10.cay_ket_qua

    # Ca 01 và 03: phân biệt rõ đạt ngưỡng và chưa đạt trong tóm tắt.
    assert "đạt ngưỡng" in results_by_id["BHYT-01"].dong[0].tom_tat.lower()
    assert "chưa đạt" in results_by_id["BHYT-03"].dong[0].tom_tat.lower()

    # Ca 16a: mọi lá máy kiểm được đều dat, chỉ TC7 chờ dược sĩ;
    # tóm tắt phải nhắc "3 tháng" và bỏ qua TC4 ("tim mạch") trong mot_trong đã đạt.
    line_16a = results_by_id["BHYT-16"].dong[0]
    root_16a = line_16a.cay_ket_qua
    assert root_16a is not None
    child_states = [child.trang_thai for child in root_16a.con]
    # [TC1(tuoi), TC2(bmi), TC3(E11), mot_trong(TC4, TC5=I10), TC6(hba1c), TC7(3 tháng), TC8(crcl)]
    assert child_states == ["dat", "dat", "dat", "dat", "dat", "can_duoc_si_xem", "dat"]
    assert "3 tháng" in line_16a.tom_tat.lower()
    assert "tim mạch" not in line_16a.tom_tat.lower()

    # Ca 16b: lá HbA1c không đạt phải ghi rõ "chưa đạt".
    assert "chưa đạt" in results_by_id["BHYT-16b"].dong[0].tom_tat.lower()


@pytest.mark.parametrize(
    ("name", "route", "product", "want", "dong_id"),
    [
        ("Ringer lactat 500 mL", "truyền tĩnh mạch", "khac", "dat", "1001:1"),
        ("Oresol (gói pha 200 mL)", "uống", "thuoc", "dat", "985:1"),
        ("Xét nghiệm creatinin", "không áp dụng", "khac", "khong_ap_dung", None),
        ("Dùng Ringer lactat 500 mL", "truyền tĩnh mạch", "khac", "khong_ap_dung", None),
        ("Ringer lactate 500 mL", "truyền tĩnh mạch", "khac", "khong_ap_dung", None),
        ("Ringer lactat 500 mL", "uống", "khac", "ngoai_danh_muc", None),
    ],
)
def test_name_alias_fallback(
    tmp_path: Path, name: str, route: str, product: str, want: str, dong_id: str | None
) -> None:
    records = [
        BanGhiDanhMucBHYT(
            dong_id=f"TT-20-2022:PL1:{code}:1",
            phu_luc="I",
            stt=code,
            thu_tu_dong=1,
            ten_hoat_chat_van_ban=label,
            thanh_phan=components,
            duong_dung_van_ban=route_text,
            nhom_duong_dung=[group],
            noi_dung_cho_phep={"hang": ["DB_I"]},
            ty_le_thanh_toan=100,
        )
        for code, label, route_text, group, components in [
            (1001, "Ringer lactat", "Tiêm truyền", "tiem", []),
            (985, "Oresol", "Uống", "uong", [{"hoat_chat_id": "sodium_chloride", "ten": "NaCl"}]),
        ]
    ]
    catalog = tmp_path / "danh_muc.jsonl"
    catalog.write_text("\n".join(row.model_dump_json() for row in records), encoding="utf-8")
    aliases = tmp_path / "ten_goi_khac.yaml"
    aliases.write_text(
        '- ten_goi: ringer lactat\n  dong_ids: ["TT-20-2022:PL1:1001:1"]\n'
        '- ten_goi: oresol\n  dong_ids: ["TT-20-2022:PL1:985:1"]\n',
        encoding="utf-8",
    )
    store = FileBhytStore(catalog, ten_goi_khac_path=aliases)
    ca = _load_fixture_case("BHYT-13")
    line = ca.y_lenh_cho_duyet.chi_tiet[0].model_copy(
        update={"ten_tu_do": name, "thuoc_id": None, "duong_dung": route, "loai_san_pham": product}
    )
    ca = ca.model_copy(
        update={"y_lenh_cho_duyet": ca.y_lenh_cho_duyet.model_copy(update={"chi_tiet": [line]})}
    )
    result = evaluate_case(
        ca,
        lambda *_: KetQuaPhanGiai(trang_thai="khong_ap_dung"),
        store,
        load_co_so_bhyt(CO_SO_PATH),
    ).dong[0]
    assert result.ket_luan == want
    if dong_id:
        assert result.dong_danh_muc.dong_id == f"TT-20-2022:PL1:{dong_id}"
        assert result.du_lieu_chua_duyet is True
        assert any(
            "Khớp theo tên gọi" in note and "chờ dược sĩ duyệt" in note for note in result.luu_y
        )
        assert result.hoat_chat_ids == ([] if dong_id == "1001:1" else ["sodium_chloride"])


def test_mock_bhyt_preserves_fixture_answers_through_database_rows() -> None:
    from app.db.reader import build_cases
    from app.db.sources import prepare_cases
    from app.domain.loader import load_case

    store = _synthetic_catalog_store()
    co_so = load_co_so_bhyt(CO_SO_PATH)
    batch = prepare_cases(ROOT, thu_muc=("bhyt",))
    cases, errors = build_cases(batch.rows)
    assert not errors and len(cases) == 17
    for ca in cases:
        expected = evaluate_case(_load_fixture_case(ca.ca_id), _fake_resolver, store, co_so)
        file_ca = load_case(ROOT / "data/mock/bhyt" / f"{ca.ca_id}.json")
        assert evaluate_case(file_ca, _fake_resolver, store, co_so) == expected
        assert evaluate_case(ca, _fake_resolver, store, co_so) == expected


def test_matching_ingredient_wrong_route_lists_allowed_routes_and_candidates() -> None:
    co_so = load_co_so_bhyt(CO_SO_PATH)
    base_ca = _load_fixture_case("BHYT-08")
    vanco_hc = base_ca.danh_muc_hoat_chat[0].model_copy(
        update={
            "hoat_chat_id": "HC-VANCOMYCIN",
            "ten_hoat_chat": "Vancomycin",
            "ten_quoc_te": "vancomycin",
        }
    )
    vanco_comp = (
        base_ca.danh_muc_thuoc[0].thanh_phan[0].model_copy(update={"hoat_chat_id": "HC-VANCOMYCIN"})
    )
    vanco_drug = base_ca.danh_muc_thuoc[0].model_copy(
        update={
            "thuoc_id": "T-VANCOMYCIN-500",
            "ten_thuoc": "Vancomycin 500 mg",
            "ham_luong": "500 mg",
            "duong_dung": "uống",
            "thanh_phan": [vanco_comp],
        }
    )
    vanco_line = base_ca.y_lenh_cho_duyet.chi_tiet[0].model_copy(
        update={
            "chi_tiet_y_lenh_id": "CT-VANCO-ORAL-01",
            "thuoc_id": "T-VANCOMYCIN-500",
            "duong_dung": "uống",
        }
    )
    vanco_ca = base_ca.model_copy(
        update={
            "ca_id": "BHYT-VANCO-UONG",
            "danh_muc_hoat_chat": [vanco_hc],
            "danh_muc_thuoc": [vanco_drug],
            "y_lenh_cho_duyet": base_ca.y_lenh_cho_duyet.model_copy(
                update={"chi_tiet": [vanco_line]}
            ),
        }
    )

    def _resolve_vanco(_ca: CaBenh, _line: ChiTietYLenh) -> KetQuaPhanGiai:
        return KetQuaPhanGiai(
            trang_thai="da_phan_giai",
            thanh_phan=[
                ThanhPhanPhanGiai(
                    hoat_chat_id="vancomycin",
                    ma_ca="HC-VANCOMYCIN",
                    ten_inn="vancomycin",
                    ten_viet="Vancomycin",
                    ma_atc=[],
                    ddinter_id=None,
                    loai="thuoc",
                )
            ],
            nguon_khop="danh_muc_ca",
        )

    vanco_row = BanGhiDanhMucBHYT(
        dong_id="TT-20-2022:PL1:259:1",
        phu_luc="I",
        stt=259,
        thu_tu_dong=1,
        ten_hoat_chat_van_ban="Vancomycin",
        thanh_phan=[{"hoat_chat_id": "vancomycin", "ten": "vancomycin"}],
        duong_dung_van_ban="Tiêm",
        nhom_duong_dung=["tiem"],
        noi_dung_cho_phep={"hang": ["DB_I", "II"]},
        ty_le_thanh_toan=100,
    ).to_dong_danh_muc()

    res = evaluate_case(vanco_ca, _resolve_vanco, _MemoryBhytStore([vanco_row]), co_so)
    line = res.dong[0]
    assert line.ket_luan == "ngoai_danh_muc"
    assert line.dong_danh_muc is None
    assert line.dong_ung_vien == ["TT-20-2022:PL1:259:1"]
    assert line.tom_tat == (
        "Hoạt chất có trong danh mục BHYT nhưng chỉ cho đường dùng: Tiêm "
        "(dòng thuốc này dùng đường uống)."
    )

    # Khử trùng lặp và giới hạn tối đa 5 đường dùng trong câu tóm tắt.
    multi_rows = [
        BanGhiDanhMucBHYT(
            dong_id=f"TT-20-2022:PL1:259:{idx}",
            phu_luc="I",
            stt=259,
            thu_tu_dong=idx,
            ten_hoat_chat_van_ban="Vancomycin",
            thanh_phan=[{"hoat_chat_id": "vancomycin", "ten": "vancomycin"}],
            duong_dung_van_ban=label,
            nhom_duong_dung=[grp],
            noi_dung_cho_phep={"hang": ["DB_I"]},
            ty_le_thanh_toan=100,
        ).to_dong_danh_muc()
        for idx, (label, grp) in enumerate(
            [
                ("Tiêm", "tiem"),
                ("tiêm", "tiem"),
                ("Tiêm truyền", "tiem"),
                ("Dùng ngoài", "dung_ngoai"),
                ("Đặt trực tràng", "dat"),
                ("Khí dung", "ho_hap"),
                ("Nhỏ mắt", "nho_mat_tai_mui"),
            ],
            start=1,
        )
    ]
    res_multi = evaluate_case(vanco_ca, _resolve_vanco, _MemoryBhytStore(multi_rows), co_so)
    line_multi = res_multi.dong[0]
    assert line_multi.ket_luan == "ngoai_danh_muc"
    assert line_multi.dong_ung_vien == [f"TT-20-2022:PL1:259:{idx}" for idx in range(1, 8)]
    assert line_multi.tom_tat == (
        "Hoạt chất có trong danh mục BHYT nhưng chỉ cho đường dùng: "
        "Tiêm, Tiêm truyền, Dùng ngoài, Đặt trực tràng, Khí dung "
        "(dòng thuốc này dùng đường uống)."
    )


def test_threshold_wording_and_decisive_leaf_summary() -> None:
    co_so = load_co_so_bhyt(CO_SO_PATH)
    ca_lira = _load_fixture_case("BHYT-16")

    # 1. Giải thích lá ngưỡng đạt vs chưa đạt cho tuổi, BMI, CrCl và đối tượng người bệnh.
    row_thresholds = BanGhiDanhMucBHYT(
        dong_id="TT-20-2022:PL1:794:9",
        phu_luc="I",
        stt=794,
        thu_tu_dong=9,
        ten_hoat_chat_van_ban="Liraglutide",
        thanh_phan=[{"hoat_chat_id": "liraglutide", "ten": "liraglutide"}],
        duong_dung_van_ban="Tiêm dưới da",
        nhom_duong_dung=["tiem"],
        noi_dung_cho_phep={"hang": ["DB_I"]},
        ty_le_thanh_toan=30,
        bieu_thuc_dieu_kien={
            "tat_ca": [
                {"tieu_chi": "T:AGE_OK"},
                {"tieu_chi": "T:BMI_OK"},
                {"tieu_chi": "T:CRCL_OK"},
                {"tieu_chi": "T:OBJ_OK"},
                {"tieu_chi": "T:AGE_FAIL"},
                {"tieu_chi": "T:BMI_FAIL"},
                {"tieu_chi": "T:CRCL_FAIL"},
                {"tieu_chi": "T:OBJ_FAIL"},
            ]
        },
        tieu_chi=[
            TieuChi(
                tieu_chi_id="T:AGE_OK",
                loai="chi_so_nguoi_benh",
                mo_ta="Tuổi > 40",
                doan_nguyen_van="(*)",
                tham_so={"chi_so": "tuoi", "toan_tu": ">", "gia_tri": 40},
                may_kiem_duoc=True,
            ),
            TieuChi(
                tieu_chi_id="T:BMI_OK",
                loai="chi_so_nguoi_benh",
                mo_ta="BMI > 23",
                doan_nguyen_van="(*)",
                tham_so={"chi_so": "bmi", "toan_tu": ">", "gia_tri": 23},
                may_kiem_duoc=True,
            ),
            TieuChi(
                tieu_chi_id="T:CRCL_OK",
                loai="xet_nghiem_nguong",
                mo_ta="CrCl < 59",
                doan_nguyen_van="(*)",
                tham_so={"ma_xet_nghiem": "crcl", "toan_tu": "<", "gia_tri": 59},
                may_kiem_duoc=True,
            ),
            TieuChi(
                tieu_chi_id="T:OBJ_OK",
                loai="doi_tuong_nguoi_benh",
                mo_ta="Dưới 60 tuổi, nội trú",
                doan_nguyen_van="(*)",
                tham_so={"tuoi_toi_da": 60, "loai_dieu_tri": "noi_tru"},
                may_kiem_duoc=True,
            ),
            TieuChi(
                tieu_chi_id="T:AGE_FAIL",
                loai="chi_so_nguoi_benh",
                mo_ta="Tuổi > 60",
                doan_nguyen_van="(*)",
                tham_so={"chi_so": "tuoi", "toan_tu": ">", "gia_tri": 60},
                may_kiem_duoc=True,
            ),
            TieuChi(
                tieu_chi_id="T:BMI_FAIL",
                loai="chi_so_nguoi_benh",
                mo_ta="BMI < 20",
                doan_nguyen_van="(*)",
                tham_so={"chi_so": "bmi", "toan_tu": "<", "gia_tri": 20},
                may_kiem_duoc=True,
            ),
            TieuChi(
                tieu_chi_id="T:CRCL_FAIL",
                loai="xet_nghiem_nguong",
                mo_ta="CrCl > 90",
                doan_nguyen_van="(*)",
                tham_so={"ma_xet_nghiem": "crcl", "toan_tu": ">", "gia_tri": 90},
                may_kiem_duoc=True,
            ),
            TieuChi(
                tieu_chi_id="T:OBJ_FAIL",
                loai="doi_tuong_nguoi_benh",
                mo_ta="Dưới 16 tuổi, ngoại trú",
                doan_nguyen_van="(*)",
                tham_so={"tuoi_toi_da": 16, "loai_dieu_tri": "ngoai_tru"},
                may_kiem_duoc=True,
            ),
        ],
    ).to_dong_danh_muc()
    res_th = evaluate_case(ca_lira, _fake_resolver, _MemoryBhytStore([row_thresholds]), co_so)
    root_th = res_th.dong[0].cay_ket_qua
    assert root_th is not None
    by_id = {child.tieu_chi.tieu_chi_id: child for child in root_th.con if child.tieu_chi}
    for ok_id in ("T:AGE_OK", "T:BMI_OK", "T:CRCL_OK", "T:OBJ_OK"):
        assert by_id[ok_id].trang_thai == "dat"
        assert "đạt ngưỡng" in by_id[ok_id].giai_thich
    assert "đạt yêu cầu noi_tru" in by_id["T:OBJ_OK"].giai_thich
    for fail_id in ("T:AGE_FAIL", "T:BMI_FAIL", "T:CRCL_FAIL", "T:OBJ_FAIL"):
        assert by_id[fail_id].trang_thai == "khong_dat"
        assert "chưa đạt: cần" in by_id[fail_id].giai_thich
    assert "chưa đạt: cần ngoai_tru" in by_id["T:OBJ_FAIL"].giai_thich

    # 2. Tóm tắt bỏ qua nhánh con của mien_khi đã đạt và nhánh ngoài phạm vi.
    ca_cap_cuu = _load_fixture_case("BHYT-09")
    row_mk = BanGhiDanhMucBHYT(
        dong_id="TT-20-2022:PL1:204:9",
        phu_luc="I",
        stt=204,
        thu_tu_dong=9,
        ten_hoat_chat_van_ban="Meropenem",
        thanh_phan=[{"hoat_chat_id": "meropenem", "ten": "meropenem"}],
        duong_dung_van_ban="Tiêm",
        nhom_duong_dung=["tiem"],
        noi_dung_cho_phep={"hang": ["DB_I"]},
        ty_le_thanh_toan=100,
        bieu_thuc_dieu_kien={
            "tat_ca": [
                {
                    "mien_khi": {"tieu_chi": "M:HC0"},
                    "thi": {"tieu_chi": "M:HC1"},
                },
                {
                    "chi_ap_dung_tai": {"hang": ["PK_TRAM"]},
                    "dieu_kien": {"tieu_chi": "M:OUT"},
                },
                {"tieu_chi": "M:WAIT"},
            ]
        },
        tieu_chi=[
            TieuChi(
                tieu_chi_id="M:HC0",
                loai="cap_cuu",
                mo_ta="Cấp cứu",
                doan_nguyen_van="(*)",
                may_kiem_duoc=True,
            ),
            TieuChi(
                tieu_chi_id="M:HC1",
                loai="hoi_chan",
                mo_ta="Hội chẩn trước khi dùng",
                doan_nguyen_van="(*)",
                may_kiem_duoc=True,
            ),
            TieuChi(
                tieu_chi_id="M:OUT",
                loai="khong_may_kiem_duoc",
                mo_ta="Điều kiện trạm y tế",
                doan_nguyen_van="(*)",
            ),
            TieuChi(
                tieu_chi_id="M:WAIT",
                loai="khong_may_kiem_duoc",
                mo_ta="Xác nhận phác đồ đích",
                doan_nguyen_van="(*)",
            ),
        ],
    ).to_dong_danh_muc()
    res_mk = evaluate_case(ca_cap_cuu, _fake_resolver, _MemoryBhytStore([row_mk]), co_so)
    assert res_mk.dong[0].ket_luan == "khong_du_du_lieu"
    tom_tat_mk = res_mk.dong[0].tom_tat.lower()
    assert "phác đồ đích" in tom_tat_mk
    assert "hội chẩn" not in tom_tat_mk
    assert "trạm y tế" not in tom_tat_mk

    # 3. Khi kết luận dat, tóm tắt chỉ lấy lá dat trên nhánh đã làm nút gốc đạt.
    ca_16b = _load_fixture_case("BHYT-16b")
    row_or_dat = BanGhiDanhMucBHYT(
        dong_id="TT-20-2022:PL1:794:8",
        phu_luc="I",
        stt=794,
        thu_tu_dong=8,
        ten_hoat_chat_van_ban="Liraglutide",
        thanh_phan=[{"hoat_chat_id": "liraglutide", "ten": "liraglutide"}],
        duong_dung_van_ban="Tiêm dưới da",
        nhom_duong_dung=["tiem"],
        noi_dung_cho_phep={"hang": ["DB_I"]},
        ty_le_thanh_toan=30,
        bieu_thuc_dieu_kien={
            "mot_trong": [
                {"tat_ca": [{"tieu_chi": "O:AGE"}, {"tieu_chi": "O:HBA1C"}]},
                {"tat_ca": [{"tieu_chi": "O:BMI"}, {"tieu_chi": "O:ICD"}]},
            ]
        },
        tieu_chi=[
            TieuChi(
                tieu_chi_id="O:AGE",
                loai="chi_so_nguoi_benh",
                mo_ta="Tuổi > 40",
                doan_nguyen_van="(*)",
                tham_so={"chi_so": "tuoi", "toan_tu": ">", "gia_tri": 40},
                may_kiem_duoc=True,
            ),
            TieuChi(
                tieu_chi_id="O:HBA1C",
                loai="xet_nghiem_nguong",
                mo_ta="HbA1c > 9%",
                doan_nguyen_van="(*)",
                tham_so={"ma_xet_nghiem": "hba1c", "toan_tu": ">", "gia_tri": 9, "don_vi": "%"},
                may_kiem_duoc=True,
            ),
            TieuChi(
                tieu_chi_id="O:BMI",
                loai="chi_so_nguoi_benh",
                mo_ta="BMI > 23",
                doan_nguyen_van="(*)",
                tham_so={"chi_so": "bmi", "toan_tu": ">", "gia_tri": 23},
                may_kiem_duoc=True,
            ),
            TieuChi(
                tieu_chi_id="O:ICD",
                loai="chan_doan",
                mo_ta="Đái tháo đường típ 2",
                doan_nguyen_van="(*)",
                tham_so={"icd_tien_to": ["E11"]},
                may_kiem_duoc=True,
            ),
        ],
    ).to_dong_danh_muc()
    res_or = evaluate_case(ca_16b, _fake_resolver, _MemoryBhytStore([row_or_dat]), co_so)
    assert res_or.dong[0].ket_luan == "dat"
    assert "BMI" in res_or.dong[0].tom_tat
    assert "Tuổi" not in res_or.dong[0].tom_tat


def test_non_thuoc_product_types_resolve_before_skipping() -> None:
    co_so = load_co_so_bhyt(CO_SO_PATH)
    base_ca = _load_fixture_case("BHYT-13")
    base_line = base_ca.y_lenh_cho_duyet.chi_tiet[0]

    lines = [
        base_line.model_copy(
            update={
                "chi_tiet_y_lenh_id": "CT-NACL-01",
                "ten_tu_do": "Natri clorid 0,9% 500 mL",
                "loai_san_pham": "khac",
                "duong_dung": "truyền tĩnh mạch",
                "doi_tuong_thanh_toan": "bhyt",
            }
        ),
        base_line.model_copy(
            update={
                "chi_tiet_y_lenh_id": "CT-XN-01",
                "ten_tu_do": "Xét nghiệm creatinin máu, CRP",
                "loai_san_pham": "khac",
                "duong_dung": "không áp dụng",
                "doi_tuong_thanh_toan": "bhyt",
            }
        ),
        base_line.model_copy(
            update={
                "chi_tiet_y_lenh_id": "CT-DD-01",
                "ten_tu_do": "Vitamin tổng hợp cho thai phụ 1 viên",
                "loai_san_pham": "dinh_duong",
                "duong_dung": "uống",
                "doi_tuong_thanh_toan": "bhyt",
            }
        ),
        base_line.model_copy(
            update={
                "chi_tiet_y_lenh_id": "CT-OXY-01",
                "ten_tu_do": "Oxy qua gọng kính 2 L/phút",
                "loai_san_pham": "khac",
                "duong_dung": "đường thở",
                "doi_tuong_thanh_toan": "bhyt",
            }
        ),
        base_line.model_copy(
            update={
                "chi_tiet_y_lenh_id": "CT-TPCN-01",
                "ten_tu_do": "Siro thảo dược trị ho (thực phẩm chức năng)",
                "loai_san_pham": "tpcn",
                "duong_dung": "uống",
                "doi_tuong_thanh_toan": "bhyt",
            }
        ),
        base_line.model_copy(
            update={
                "chi_tiet_y_lenh_id": "CT-TUTUC-01",
                "ten_tu_do": "Natri clorid 0,9% 500 mL",
                "loai_san_pham": "khac",
                "duong_dung": "truyền tĩnh mạch",
                "doi_tuong_thanh_toan": "tu_tuc",
            }
        ),
    ]
    order = base_ca.y_lenh_cho_duyet.model_copy(update={"chi_tiet": lines})
    ca = base_ca.model_copy(update={"y_lenh_cho_duyet": order})

    called_ids: list[str] = []

    def _resolve(_ca: CaBenh, line: ChiTietYLenh) -> KetQuaPhanGiai:
        called_ids.append(line.chi_tiet_y_lenh_id)
        if line.chi_tiet_y_lenh_id == "CT-NACL-01":
            return KetQuaPhanGiai(
                trang_thai="khong_ap_dung",
                thanh_phan=[
                    ThanhPhanPhanGiai(
                        hoat_chat_id="sodium_chloride",
                        ten_inn="sodium chloride",
                        ten_viet="Natri clorid",
                        ma_atc=["B05XA"],
                        ddinter_id=None,
                        loai="dich_truyen_dien_giai",
                    )
                ],
                nguon_khop="ten_thuoc_dav",
                ly_do="Thành phần thuộc nhóm dịch truyền, điện giải hoặc dược liệu",
            )
        if line.chi_tiet_y_lenh_id in {"CT-XN-01", "CT-DD-01"}:
            return KetQuaPhanGiai(
                trang_thai="khong_ap_dung",
                thanh_phan=[],
                ly_do="Dòng không phải thuốc",
            )
        return KetQuaPhanGiai(trang_thai="khong_nhan_dien", ly_do="Không khớp")

    nacl_row = BanGhiDanhMucBHYT(
        dong_id="TT-20-2022:PL1:997:1",
        phu_luc="I",
        stt=997,
        thu_tu_dong=1,
        ten_hoat_chat_van_ban="Natri clorid",
        thanh_phan=[{"hoat_chat_id": "sodium_chloride", "ten": "sodium chloride"}],
        duong_dung_van_ban="Tiêm truyền",
        nhom_duong_dung=["tiem"],
        noi_dung_cho_phep={"hang": ["DB_I", "II", "III_IV", "PK_TRAM"]},
        ty_le_thanh_toan=100,
    ).to_dong_danh_muc()

    res = evaluate_case(ca, _resolve, _MemoryBhytStore([nacl_row]), co_so)
    by_id = {item.chi_tiet_y_lenh_id: item for item in res.dong}

    # Dịch truyền ghi loai_san_pham="khac" vẫn được chấm khi phân giải ra hoạt chất.
    assert by_id["CT-NACL-01"].ket_luan != "khong_ap_dung"
    assert by_id["CT-NACL-01"].ket_luan == "dat"
    assert "sodium_chloride" in by_id["CT-NACL-01"].hoat_chat_ids

    # Xét nghiệm, dinh dưỡng không có hoạt chất, vật tư/oxy không nhận diện -> khong_ap_dung.
    expected_msg = "Không phải thuốc (sản phẩm ngoài phạm vi danh mục thuốc BHYT)."
    for skipped_id in ("CT-XN-01", "CT-DD-01", "CT-OXY-01", "CT-TPCN-01"):
        assert by_id[skipped_id].ket_luan == "khong_ap_dung", skipped_id
        assert by_id[skipped_id].hoat_chat_ids == [], skipped_id
        assert by_id[skipped_id].tom_tat == expected_msg

    # TPCN và tự túc bỏ qua trước khi gọi bộ phân giải.
    assert by_id["CT-TUTUC-01"].ket_luan == "khong_ap_dung"
    assert "tự túc" in by_id["CT-TUTUC-01"].tom_tat.lower()
    assert "CT-TPCN-01" not in called_ids
    assert "CT-TUTUC-01" not in called_ids


def test_multiple_candidates_narrow_truyen_unify_same_outcome_and_keep_conflict() -> None:
    co_so = load_co_so_bhyt(CO_SO_PATH)
    base_ca = _load_fixture_case("BHYT-10")
    base_line = base_ca.y_lenh_cho_duyet.chi_tiet[0]

    def _make_case(line_id: str, ten: str, duong_dung: str) -> CaBenh:
        line = base_line.model_copy(
            update={
                "chi_tiet_y_lenh_id": line_id,
                "thuoc_id": None,
                "ten_tu_do": ten,
                "duong_dung": duong_dung,
                "loai_san_pham": "thuoc",
                "doi_tuong_thanh_toan": "bhyt",
            }
        )
        order = base_ca.y_lenh_cho_duyet.model_copy(update={"chi_tiet": [line]})
        return base_ca.model_copy(update={"y_lenh_cho_duyet": order, "thuoc_dang_dung": []})

    def _fixed_resolver(hid: str) -> Any:
        def _resolve(_ca: CaBenh, _line: ChiTietYLenh) -> KetQuaPhanGiai:
            return KetQuaPhanGiai(
                trang_thai="da_phan_giai",
                thanh_phan=[
                    ThanhPhanPhanGiai(
                        hoat_chat_id=hid,
                        ten_inn=hid,
                        ten_viet=hid,
                        ma_atc=[],
                        ddinter_id=None,
                        loai="thuoc",
                    )
                ],
                nguon_khop="danh_muc_ca",
            )

        return _resolve

    # 1. Natri clorid 0,9% truyền tĩnh mạch -> thu hẹp chọn 997:1 nhờ "truyền".
    nacl_rows = [
        BanGhiDanhMucBHYT(
            dong_id="TT-20-2022:PL1:997:1",
            phu_luc="I",
            stt=997,
            thu_tu_dong=1,
            ten_hoat_chat_van_ban="Natri clorid",
            thanh_phan=[{"hoat_chat_id": "sodium_chloride", "ten": "sodium chloride"}],
            duong_dung_van_ban="Tiêm truyền",
            nhom_duong_dung=["tiem"],
            noi_dung_cho_phep={"hang": ["DB_I", "II", "III_IV", "PK_TRAM"]},
            ty_le_thanh_toan=100,
        ).to_dong_danh_muc(),
        BanGhiDanhMucBHYT(
            dong_id="TT-20-2022:PL1:997:2",
            phu_luc="I",
            stt=997,
            thu_tu_dong=2,
            ten_hoat_chat_van_ban="Natri clorid",
            thanh_phan=[{"hoat_chat_id": "sodium_chloride", "ten": "sodium chloride"}],
            duong_dung_van_ban="Tiêm",
            nhom_duong_dung=["tiem"],
            noi_dung_cho_phep={"hang": ["DB_I", "II", "III_IV", "PK_TRAM"]},
            ty_le_thanh_toan=100,
        ).to_dong_danh_muc(),
    ]
    ca_nacl = _make_case("CT-NACL-IV", "Natri clorid 0,9% 500 mL", "truyền tĩnh mạch")
    res_nacl = evaluate_case(
        ca_nacl, _fixed_resolver("sodium_chloride"), _MemoryBhytStore(nacl_rows), co_so
    )
    line_nacl = res_nacl.dong[0]
    assert line_nacl.ket_luan == "dat"
    assert line_nacl.ty_le_thanh_toan == 100
    assert line_nacl.dong_danh_muc is not None
    assert line_nacl.dong_danh_muc.dong_id == "TT-20-2022:PL1:997:1"
    assert line_nacl.dong_ung_vien == []

    # 2. Acid valproic uống khớp 3 dòng không điều kiện -> dat, dong_ung_vien đủ 3 mã.
    valproate_rows = [
        BanGhiDanhMucBHYT(
            dong_id=f"TT-20-2022:PL1:{stt}:1",
            phu_luc="I",
            stt=stt,
            thu_tu_dong=1,
            ten_hoat_chat_van_ban="Acid valproic",
            thanh_phan=[{"hoat_chat_id": "valproic_acid", "ten": "valproic acid"}],
            duong_dung_van_ban="Uống",
            nhom_duong_dung=["uong"],
            noi_dung_cho_phep={"hang": ["DB_I", "II", "III_IV", "PK_TRAM"]},
            ty_le_thanh_toan=100,
        ).to_dong_danh_muc()
        for stt in (157, 158, 159)
    ]
    ca_valp = _make_case("CT-VALP-PO", "Acid valproic 500 mg", "uống")
    res_valp = evaluate_case(
        ca_valp, _fixed_resolver("valproic_acid"), _MemoryBhytStore(valproate_rows), co_so
    )
    line_valp = res_valp.dong[0]
    assert line_valp.ket_luan == "dat"
    assert line_valp.ty_le_thanh_toan == 100
    assert line_valp.ty_le_neu_dat is None
    assert line_valp.cac_ty_le_co_the == []
    assert line_valp.dong_danh_muc is not None
    assert line_valp.dong_danh_muc.dong_id == "TT-20-2022:PL1:157:1"
    assert line_valp.dong_ung_vien == [
        "TT-20-2022:PL1:157:1",
        "TT-20-2022:PL1:158:1",
        "TT-20-2022:PL1:159:1",
    ]
    assert "Khớp 3 dòng danh mục cho cùng kết quả." in line_valp.luu_y

    # 3. Hai ứng viên khác kết luận -> vẫn khong_du_du_lieu để dược sĩ chọn dòng.
    diff_conclusion_rows = [
        BanGhiDanhMucBHYT(
            dong_id="TT-20-2022:PL1:204:1",
            phu_luc="I",
            stt=204,
            thu_tu_dong=1,
            ten_hoat_chat_van_ban="Meropenem",
            thanh_phan=[{"hoat_chat_id": "meropenem", "ten": "meropenem"}],
            duong_dung_van_ban="Tiêm",
            nhom_duong_dung=["tiem"],
            noi_dung_cho_phep={"hang": ["DB_I"]},
            ty_le_thanh_toan=100,
        ).to_dong_danh_muc(),
        BanGhiDanhMucBHYT(
            dong_id="TT-20-2022:PL1:204:2",
            phu_luc="I",
            stt=204,
            thu_tu_dong=2,
            ten_hoat_chat_van_ban="Meropenem",
            thanh_phan=[{"hoat_chat_id": "meropenem", "ten": "meropenem"}],
            duong_dung_van_ban="Tiêm",
            nhom_duong_dung=["tiem"],
            noi_dung_cho_phep={"hang": ["DB_I"]},
            ty_le_thanh_toan=100,
            bieu_thuc_dieu_kien={"tieu_chi": "TT-20-2022:PL1:204:2:TC1"},
            tieu_chi=[
                TieuChi(
                    tieu_chi_id="TT-20-2022:PL1:204:2:TC1",
                    loai="cap_cuu",
                    mo_ta="Cấp cứu",
                    doan_nguyen_van="(*)",
                    may_kiem_duoc=True,
                )
            ],
        ).to_dong_danh_muc(),
    ]
    store_diff = _MemoryBhytStore(diff_conclusion_rows)
    res_diff = evaluate_case(base_ca, _fake_resolver, store_diff, co_so)
    line_diff = res_diff.dong[0]
    assert line_diff.ket_luan == "khong_du_du_lieu"
    assert line_diff.dong_danh_muc is None
    assert line_diff.dong_ung_vien == ["TT-20-2022:PL1:204:1", "TT-20-2022:PL1:204:2"]
    assert "cần dược sĩ chọn dòng áp dụng" in line_diff.tom_tat

    # 4. Hai ứng viên cùng dat nhưng khác tỷ lệ -> vẫn khong_du_du_lieu.
    diff_rate_rows = [
        valproate_rows[0],
        valproate_rows[1].model_copy(update={"ty_le_thanh_toan": 50}),
    ]
    res_rate = evaluate_case(
        ca_valp, _fixed_resolver("valproic_acid"), _MemoryBhytStore(diff_rate_rows), co_so
    )
    assert res_rate.dong[0].ket_luan == "khong_du_du_lieu"
    assert res_rate.dong[0].dong_danh_muc is None
    assert len(res_rate.dong[0].dong_ung_vien) == 2
    # Không thử vượt trần: TraCuuBHYT đã giới hạn 50 dòng mỗi nhóm, bằng MAX_DONG_UNG_VIEN.


def test_evaluate_case_memoizes_store_tra_cuu_within_single_call() -> None:
    co_so = load_co_so_bhyt(CO_SO_PATH)
    base_ca = _load_fixture_case("BHYT-08")
    base_line = base_ca.y_lenh_cho_duyet.chi_tiet[0]

    lines_pending = [
        base_line.model_copy(update={"chi_tiet_y_lenh_id": "CT-MEMO-1"}),
        base_line.model_copy(update={"chi_tiet_y_lenh_id": "CT-MEMO-2"}),
        base_line.model_copy(
            update={"chi_tiet_y_lenh_id": "CT-UNKNOWN-1", "thuoc_id": None, "ten_tu_do": "Lạ 1"}
        ),
        base_line.model_copy(
            update={"chi_tiet_y_lenh_id": "CT-UNKNOWN-2", "thuoc_id": None, "ten_tu_do": "Lạ 2"}
        ),
    ]
    line_active = base_line.model_copy(update={"chi_tiet_y_lenh_id": "CT-MEMO-3"})
    ca = base_ca.model_copy(
        update={
            "y_lenh_cho_duyet": base_ca.y_lenh_cho_duyet.model_copy(
                update={"chi_tiet": lines_pending}
            ),
            "thuoc_dang_dung": [line_active],
        }
    )

    def _resolve(cur_ca: CaBenh, line: ChiTietYLenh) -> KetQuaPhanGiai:
        if line.chi_tiet_y_lenh_id.startswith("CT-UNKNOWN-"):
            return KetQuaPhanGiai(
                trang_thai="da_phan_giai",
                thanh_phan=[
                    ThanhPhanPhanGiai(
                        hoat_chat_id="khong_ton_tai_id",
                        ten_inn="khong_ton_tai_id",
                        ten_viet="Lạ",
                        ma_atc=[],
                        ddinter_id=None,
                        loai="thuoc",
                    )
                ],
                nguon_khop="danh_muc_ca",
            )
        return _fake_resolver(cur_ca, line)

    inner = _synthetic_catalog_store()
    calls: list[str] = []

    class _CountingStore:
        def van_ban(self) -> DanhSachVanBanBHYT:
            return inner.van_ban()

        def tra_cuu(self, hoat_chat_id: str) -> TraCuuBHYT:
            calls.append(hoat_chat_id)
            return inner.tra_cuu(hoat_chat_id)

    res = evaluate_case(ca, _resolve, _CountingStore(), co_so)
    assert len(res.dong) == 5
    assert calls.count("meropenem") == 1
    assert calls.count("khong_ton_tai_id") == 1
    by_id = {item.chi_tiet_y_lenh_id: item for item in res.dong}
    assert by_id["CT-MEMO-1"].ket_luan == "dat"
    assert by_id["CT-MEMO-2"].ket_luan == "dat"
    assert by_id["CT-MEMO-3"].ket_luan == "dat"
    assert by_id["CT-UNKNOWN-1"].ket_luan == "ngoai_danh_muc"
    assert by_id["CT-UNKNOWN-2"].ket_luan == "ngoai_danh_muc"


def test_all_17_fixture_cases_with_synthetic_store() -> None:
    co_so = load_co_so_bhyt(CO_SO_PATH)
    _assert_all_17_cases(_fake_resolver, _synthetic_catalog_store(), co_so)


@pytest.mark.skipif(
    not REAL_TRA_CUU.is_file(),
    reason="Thiếu data/kb_curated/tra_cuu/tra_cuu.sqlite.",
)
def test_fixture_drugs_resolve_to_exact_axis_ids() -> None:
    resolver = DrugResolver.from_index(REAL_TRA_CUU)
    cases_and_expected = [
        ("BHYT-01", ["albumin_human_usp"]),
        ("BHYT-06", ["glucosamine"]),
        ("BHYT-07", ["gefitinib"]),
        ("BHYT-08", ["meropenem"]),
        ("BHYT-11", ["aprepitant"]),
        ("BHYT-15", ["trastuzumab"]),
        ("BHYT-16", ["liraglutide"]),
    ]
    for case_name, expected_ids in cases_and_expected:
        ca = _load_fixture_case(case_name)
        line = ca.y_lenh_cho_duyet.chi_tiet[0]
        resolved = resolver.resolve_line(ca, line)
        actual_ids = [tp.hoat_chat_id for tp in resolved.thanh_phan]
        assert actual_ids == expected_ids, f"{case_name}: {actual_ids} != {expected_ids}"


@pytest.mark.skipif(
    not (REAL_TRA_CUU.is_file() and REAL_DANH_MUC.is_file() and REAL_TIEU_CHI_DIR.is_dir()),
    reason="Thiếu dữ liệu tra cứu, danh mục hoặc tiêu chí BHYT thật.",
)
def test_all_17_fixture_cases_with_real_catalog_and_criteria() -> None:
    resolver = DrugResolver.from_index(REAL_TRA_CUU)
    store = FileBhytStore(
        REAL_DANH_MUC,
        REAL_QUY_DINH,
        tieu_chi_dir=REAL_TIEU_CHI_DIR,
        ingredient_lookup=lambda hid: (
            IngredientInfo(hid, resolver._axis[hid].ten_inn, resolver._axis[hid].ten_viet)
            if hid in resolver._axis
            else None
        ),
    )
    co_so = load_co_so_bhyt(CO_SO_PATH)
    _assert_all_17_cases(resolver.resolve_line, store, co_so)


@pytest.mark.skipif(
    not (REAL_TRA_CUU.is_file() and REAL_DANH_MUC.is_file() and REAL_TIEU_CHI_DIR.is_dir()),
    reason="Thiếu dữ liệu tra cứu, danh mục hoặc tiêu chí BHYT thật.",
)
def test_non_thuoc_lines_with_real_resolver_and_catalog() -> None:
    resolver = DrugResolver.from_index(REAL_TRA_CUU)
    store = FileBhytStore(
        REAL_DANH_MUC,
        REAL_QUY_DINH,
        tieu_chi_dir=REAL_TIEU_CHI_DIR,
        ingredient_lookup=lambda hid: (
            IngredientInfo(hid, resolver._axis[hid].ten_inn, resolver._axis[hid].ten_viet)
            if hid in resolver._axis
            else None
        ),
    )
    co_so = load_co_so_bhyt(CO_SO_PATH)
    base_ca = _load_fixture_case("BHYT-13")
    base_line = base_ca.y_lenh_cho_duyet.chi_tiet[0]
    lines = [
        base_line.model_copy(
            update={
                "chi_tiet_y_lenh_id": "CT-REAL-NACL",
                "ten_tu_do": "Natri clorid 0,9% 500 mL",
                "loai_san_pham": "khac",
                "duong_dung": "truyền tĩnh mạch",
                "doi_tuong_thanh_toan": "bhyt",
            }
        ),
        base_line.model_copy(
            update={
                "chi_tiet_y_lenh_id": "CT-REAL-XN",
                "ten_tu_do": "Xét nghiệm creatinin máu, CRP",
                "loai_san_pham": "khac",
                "duong_dung": "không áp dụng",
                "doi_tuong_thanh_toan": "bhyt",
            }
        ),
        base_line.model_copy(
            update={
                "chi_tiet_y_lenh_id": "CT-REAL-TPCN",
                "ten_tu_do": "Siro thảo dược trị ho (thực phẩm chức năng)",
                "loai_san_pham": "tpcn",
                "duong_dung": "uống",
                "doi_tuong_thanh_toan": "bhyt",
            }
        ),
    ]
    order = base_ca.y_lenh_cho_duyet.model_copy(update={"chi_tiet": lines})
    ca = base_ca.model_copy(update={"y_lenh_cho_duyet": order})

    res = evaluate_case(ca, resolver.resolve_line, store, co_so)
    by_id = {item.chi_tiet_y_lenh_id: item for item in res.dong}
    assert by_id["CT-REAL-NACL"].ket_luan == "dat"
    assert by_id["CT-REAL-NACL"].dong_danh_muc is not None
    assert by_id["CT-REAL-NACL"].dong_danh_muc.dong_id == "TT-20-2022:PL1:997:1"
    assert "sodium_chloride" in by_id["CT-REAL-NACL"].hoat_chat_ids
    assert by_id["CT-REAL-XN"].ket_luan == "khong_ap_dung"
    assert by_id["CT-REAL-TPCN"].ket_luan == "khong_ap_dung"


@pytest.mark.skipif(
    not (
        REAL_TRA_CUU.is_file()
        and REAL_DANH_MUC.is_file()
        and REAL_TIEU_CHI_DIR.is_dir()
        and DEMO_DIR.is_dir()
        and HOSO_DIR.is_dir()
    ),
    reason="Thiếu dữ liệu ca giả lập hoặc tri thức BHYT thật.",
)
def test_evaluate_all_demo_and_hoso_gia_lap_cases() -> None:
    resolver = DrugResolver.from_index(REAL_TRA_CUU)
    store = FileBhytStore(
        REAL_DANH_MUC,
        REAL_QUY_DINH,
        tieu_chi_dir=REAL_TIEU_CHI_DIR,
        ingredient_lookup=lambda hid: (
            IngredientInfo(hid, resolver._axis[hid].ten_inn, resolver._axis[hid].ten_viet)
            if hid in resolver._axis
            else None
        ),
    )
    co_so = load_co_so_bhyt(CO_SO_PATH)
    cases = load_source_cases(ROOT)
    assert cases, "Không nạp được ca mẫu nào"

    unexpected_outside: list[tuple[str, str, list[str]]] = []
    natri_clorid_seen = 0
    for ca in cases:
        result = evaluate_case(ca, resolver.resolve_line, store, co_so)
        assert result.ca_id == ca.ca_id
        for line in result.dong:
            assert line.ket_luan in VALID_KET_LUAN
            assert line.nhan_hien_thi != "Đạt"
            if "natri clorid" in line.ten_hien_thi.lower():
                natri_clorid_seen += 1
                line_ref = (ca.ca_id, line.chi_tiet_y_lenh_id)
                assert line.ket_luan != "khong_ap_dung", line_ref
                assert "sodium_chloride" in line.hoat_chat_ids, line_ref
            if (
                line.ket_luan == "ngoai_danh_muc"
                and line.hoat_chat_ids
                and set(line.hoat_chat_ids) != {"aprepitant"}
                and not line.tom_tat.startswith(_ROUTE_MISMATCH_PREFIX)
            ):
                unexpected_outside.append((ca.ca_id, line.chi_tiet_y_lenh_id, line.hoat_chat_ids))
    assert natri_clorid_seen > 0
    assert unexpected_outside == [], (
        f"Dòng thuốc đã phân giải bị ngoai_danh_muc: {unexpected_outside}"
    )
