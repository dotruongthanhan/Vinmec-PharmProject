"""Mô hình dữ liệu Pydantic cho tra cứu và chấm điều kiện chi trả BHYT (hợp đồng API v1.11)."""

from __future__ import annotations

from datetime import date
from typing import Annotated, Any, Literal, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

MAX_GHI_CHU_KY_TU = 4000
MAX_DONG_MOI_NHOM = 50
MAX_THANH_PHAN_THIEU = 20
MAX_THANH_PHAN_THIEU_KY_TU = 200
MAX_DONG_CA_BHYT = 60
MAX_CON_MOI_NUT = 30
MAX_BANG_CHUNG_MOI_LA = 5
MAX_CHUOI_KET_QUA_BHYT = 500
MAX_DO_SAU_CAY_BHYT = 12
MAX_LUU_Y_DONG = 20
MAX_DONG_UNG_VIEN = 50

GHI_CHU_TY_LE = "Tỷ lệ thanh toán của thuốc, chưa tính mức hưởng của thẻ."
MIEN_TRU_BHYT = "Thông tin tham khảo theo văn bản, không thay giám định của BHXH."
MIEN_TRU_BHYT_CA = (
    "Thông tin tham khảo theo văn bản, không thay giám định của BHXH. "
    "Tỷ lệ chưa tính mức hưởng của thẻ."
)
TenThanhPhanThieu = Annotated[str, StringConstraints(max_length=MAX_THANH_PHAN_THIEU_KY_TU)]
ChuoiNganBHYT = Annotated[str, StringConstraints(min_length=1, max_length=MAX_CHUOI_KET_QUA_BHYT)]
MaNganBHYT = Annotated[str, StringConstraints(min_length=1, max_length=80)]
DongIdBHYT = Annotated[str, StringConstraints(min_length=1, max_length=120)]


class TenGoiKhacBHYT(BaseModel):
    """Tên gọi được biên soạn, chỉ dùng khi chưa phân giải được hoạt chất."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    ten_goi: ChuoiNganBHYT
    dong_ids: list[DongIdBHYT] = Field(min_length=1, max_length=MAX_DONG_UNG_VIEN)
    ghi_chu: str = Field(default="", max_length=1000)
    trang_thai: Literal["cho_duoc_si_duyet", "da_duyet"] = "cho_duoc_si_duyet"


PhuLucBHYT = Literal["I", "II"]
HangCoSoBHYT = Literal["DB_I", "II", "III_IV", "PK_TRAM"]
HangHienThiCoSo = Literal["DB", "I", "II", "III", "IV", "PK_TRAM"]
NhomDuongDungBHYT = Literal[
    "uong",
    "tiem",
    "dung_ngoai",
    "dat",
    "ho_hap",
    "nho_mat_tai_mui",
    "khac",
]
DoTinCayAnhXa = Literal["tu_dong", "chac_chan", "can_duyet"]
DoTinCayTrich = Literal[
    "ban_chinh_thuc",
    "html_thu_cap_da_doi_chieu",
    "html_thu_cap_chua_doi_chieu",
]
TrangThaiDuyetBHYT = Literal["cho_duoc_si_duyet", "da_duyet", "tu_choi"]
ApDungQuyDinh = Literal["luu_y", "kiem_duoc"]
LoaiTieuChi = Literal[
    "chan_doan",
    "muc_do_benh",
    "tinh_trang_lam_sang",
    "xet_nghiem_nguong",
    "dau_an_sinh_hoc",
    "chi_so_nguoi_benh",
    "bac_dieu_tri",
    "doi_tuong_nguoi_benh",
    "chi_dinh_theo_tai_lieu",
    "hoi_chan",
    "cap_cuu",
    "khong_may_kiem_duoc",
]
NhomDongBHYT = Literal["cho_duyet", "dang_dung"]
KetLuanBHYT = Literal["dat", "can_xem", "khong_du_du_lieu", "ngoai_danh_muc", "khong_ap_dung"]
PhepCayBHYT = Literal["tat_ca", "mot_trong", "mien_khi", "chi_ap_dung_tai", "tieu_chi"]
TrangThaiNutBHYT = Literal["dat", "khong_dat", "khong_du_du_lieu", "can_duoc_si_xem"]
LoaiBangChungBHYT = Literal[
    "xet_nghiem",
    "chan_doan",
    "sinh_hieu",
    "phieu_hoi_chan",
    "y_lenh",
    "nguoi_benh",
]


def truncate_note(text: str | None, limit: int = MAX_GHI_CHU_KY_TU) -> str | None:
    """Cắt ghi chú nguyên văn về tối đa `limit` ký tự; giữ nguyên None."""
    if text is None:
        return None
    if len(text) <= limit:
        return text
    return text[:limit]


class BhytModel(BaseModel):
    """Mô hình phản hồi BHYT; từ chối trường ngoài hợp đồng."""

    model_config = ConfigDict(extra="forbid")


class ThuocVuotHang(BhytModel):
    """Một thuốc cơ sở đã đăng ký vượt hạng với BHXH theo hoạt chất và nhóm đường dùng."""

    hoat_chat_id: str = Field(min_length=1, max_length=80)
    nhom_duong_dung: NhomDuongDungBHYT


class CoSoBHYT(BhytModel):
    """Cấu hình cơ sở khám chữa bệnh (bản giả lập cho MVP) phục vụ chấm điều kiện BHYT."""

    ma_co_so: str = Field(min_length=1, max_length=80)
    ten_hien_thi: str = Field(min_length=1, max_length=250)
    la_gia_lap: bool = True
    hang: HangHienThiCoSo
    ma_hang_danh_muc: HangCoSoBHYT
    loai_benh_vien: str = Field(min_length=1, max_length=80)
    danh_sach_khoa: list[MaNganBHYT] = Field(default_factory=list, max_length=100)
    thuoc_vuot_hang_da_dang_ky: list[ThuocVuotHang] = Field(default_factory=list, max_length=500)
    cua_so_xet_nghiem_ngay_mac_dinh: int = Field(default=7, ge=1, le=365)
    xet_nghiem_sau_khi_dung_gio: int = Field(default=6, ge=0, le=72)


class VanBanBHYT(BhytModel):
    """Thông tin một văn bản danh mục hoặc hướng dẫn thanh toán BHYT."""

    van_ban_id: str = Field(min_length=1, max_length=80)
    so_hieu: str = Field(min_length=1, max_length=120)
    ngay_ky: date | None = None
    hieu_luc_tu: date | None = None
    hieu_luc_den: date | None = None
    nguon_lay: str | None = None
    sha256: str | None = None
    ngay_lay: date | None = None


class DanhSachVanBanBHYT(BhytModel):
    """Văn bản danh mục BHYT đang áp dụng và các văn bản liên quan."""

    dang_dung: VanBanBHYT
    khac: list[VanBanBHYT] = Field(default_factory=list)


class ThanhPhanBHYT(BhytModel):
    """Một thành phần hoạt chất đã ánh xạ của dòng danh mục BHYT."""

    hoat_chat_id: str = Field(min_length=1, max_length=80)
    ten: str = Field(default="", max_length=250)
    cach_khop: str | None = Field(default=None, max_length=80)
    do_tin_cay_anh_xa: DoTinCayAnhXa = "tu_dong"

    @field_validator("do_tin_cay_anh_xa", mode="before")
    @classmethod
    def _default_do_tin_cay(cls, value: object) -> object:
        """Dòng cũ thiếu trường do_tin_cay_anh_xa được coi là tu_dong."""
        if value is None or (isinstance(value, str) and not value.strip()):
            return "tu_dong"
        return value

    @model_validator(mode="after")
    def _fill_ten(self) -> Self:
        """Nếu thiếu tên hiển thị của thành phần thì tạm dùng mã hoạt chất."""
        if not self.ten.strip():
            self.ten = self.hoat_chat_id
        return self


class NoiDungChoPhep(BhytModel):
    """Cơ sở được phép sử dụng thuốc theo hạng (TT 20) hoặc cấp chuyên môn (tương lai)."""

    hang: list[HangCoSoBHYT] | None = Field(default=None, exclude_if=lambda value: value is None)
    cap: list[str] | None = Field(default=None, exclude_if=lambda value: value is None)


class NoiDungNhanhBHYT(BhytModel):
    """Điều kiện nơi dùng gắn trên một nút của cây điều kiện (cột ghi chú)."""

    hang: list[HangCoSoBHYT] | None = Field(default=None, exclude_if=lambda value: value is None)
    loai_benh_vien: list[MaNganBHYT] | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
    )


class TieuChi(BhytModel):
    """Một tiêu chí thanh toán đã tách từ cột ghi chú."""

    tieu_chi_id: str = Field(min_length=1, max_length=120)
    loai: LoaiTieuChi
    mo_ta: str = Field(min_length=1, max_length=500)
    doan_nguyen_van: str = Field(min_length=1, max_length=MAX_GHI_CHU_KY_TU)
    tham_so: dict[str, Any] = Field(default_factory=dict)
    may_kiem_duoc: bool = False
    nguon_bang_chung: str | None = Field(default=None, max_length=80)
    trang_thai: TrangThaiDuyetBHYT = "cho_duoc_si_duyet"


class DongDanhMuc(BhytModel):
    """Một dòng thuốc trong Phụ lục I hoặc II của danh mục BHYT."""

    dong_id: str = Field(min_length=1, max_length=120)
    phu_luc: PhuLucBHYT
    stt: int = Field(ge=1)
    thu_tu_dong: int = Field(ge=1)
    nhom_tac_dung: str | None = None
    ten_hoat_chat_van_ban: str = Field(min_length=1, max_length=500)
    la_phoi_hop: bool = False
    dang_thay_the: bool = False
    thanh_phan_thieu: list[TenThanhPhanThieu] = Field(
        default_factory=list,
        max_length=MAX_THANH_PHAN_THIEU,
    )
    thanh_phan: list[ThanhPhanBHYT] = Field(default_factory=list)
    khop_theo_ten: bool = False
    duong_dung_van_ban: str = ""
    nhom_duong_dung: list[NhomDuongDungBHYT] = Field(default_factory=list)
    noi_dung_cho_phep: NoiDungChoPhep | None = None
    can_hoi_chan: bool = False
    ty_le_thanh_toan: int | None = Field(default=None, ge=0, le=100)
    ty_le_mac_dinh: int | None = Field(default=None, ge=0, le=100)
    co_ty_le_theo_nhanh: bool = False
    ty_le_cac_gia_tri: list[int] = Field(default_factory=list)
    ghi_chu_nguyen_van: str | None = Field(default=None, max_length=MAX_GHI_CHU_KY_TU)
    ghi_chu_dung_chung: list[str] = Field(default_factory=list)
    tieu_chi: list[TieuChi] = Field(default_factory=list)
    bieu_thuc_dieu_kien: dict[str, Any] | None = None
    trang_pdf_vbhn15: int | None = Field(default=None, ge=1)
    do_tin_cay_trich: DoTinCayTrich = "html_thu_cap_chua_doi_chieu"
    trang_thai: TrangThaiDuyetBHYT = "cho_duoc_si_duyet"


class QuyDinhChung(BhytModel):
    """Quy định chung của TT 37/2024 áp dụng cho mọi thuốc BHYT."""

    ma: str = Field(min_length=1, max_length=80)
    noi_dung: str = Field(min_length=1, max_length=2000)
    can_cu: str = Field(min_length=1, max_length=300)
    ap_dung: ApDungQuyDinh


class TraCuuBHYT(BhytModel):
    """Kết quả tra cứu điều kiện chi trả BHYT cho một hoạt chất."""

    hoat_chat_id: str = Field(min_length=1, max_length=80)
    ten_hien_thi: str = Field(min_length=1, max_length=250)
    van_ban: VanBanBHYT
    thuoc_danh_muc: bool
    so_dong_chua_anh_xa: int = Field(default=0, ge=0)
    don_chat: list[DongDanhMuc] = Field(default_factory=list, max_length=MAX_DONG_MOI_NHOM)
    phoi_hop: list[DongDanhMuc] = Field(default_factory=list, max_length=MAX_DONG_MOI_NHOM)
    quy_dinh_chung: list[QuyDinhChung] = Field(default_factory=list)
    ghi_chu_ty_le: str = GHI_CHU_TY_LE
    mien_tru: str = MIEN_TRU_BHYT


class CoSoTomTat(BhytModel):
    """Thông tin tóm tắt cơ sở áp dụng khi chấm BHYT theo ca."""

    ten_hien_thi: str = Field(min_length=1, max_length=MAX_CHUOI_KET_QUA_BHYT)
    hang: str = Field(min_length=1, max_length=40)
    ma_hang_danh_muc: HangCoSoBHYT
    loai_benh_vien: str = Field(min_length=1, max_length=80)
    ghi_chu: str = Field(min_length=1, max_length=MAX_CHUOI_KET_QUA_BHYT)


class BangChungBHYT(BhytModel):
    """Một bằng chứng có cấu trúc từ hồ sơ ca gắn với lá tiêu chí."""

    loai: LoaiBangChungBHYT
    ban_ghi_id: str | None = Field(default=None, max_length=120)
    mo_ta: str = Field(min_length=1, max_length=MAX_CHUOI_KET_QUA_BHYT)
    sau_khi_dung: bool = False


class TieuChiTomTat(BhytModel):
    """Thông tin rút gọn của tiêu chí gắn trên nút lá kết quả."""

    tieu_chi_id: str = Field(min_length=1, max_length=120)
    loai: LoaiTieuChi
    mo_ta: str = Field(min_length=1, max_length=MAX_CHUOI_KET_QUA_BHYT)
    doan_nguyen_van: str = Field(min_length=1, max_length=MAX_CHUOI_KET_QUA_BHYT)
    trang_thai_duyet: TrangThaiDuyetBHYT


def _tree_depth(node: NutKetQua) -> int:
    """Tính độ sâu cây kết quả; nút lá có độ sâu 1."""
    if not node.con:
        return 1
    return 1 + max(_tree_depth(child) for child in node.con)


class NutKetQua(BhytModel):
    """Một nút trong cây kết quả chấm điều kiện BHYT (đệ quy, sâu tối đa 12)."""

    phep: PhepCayBHYT
    trang_thai: TrangThaiNutBHYT
    ty_le: int | None = Field(default=None, ge=0, le=100)
    noi_dung: NoiDungNhanhBHYT | None = None
    ngoai_pham_vi: bool = False
    con: list[NutKetQua] = Field(default_factory=list, max_length=MAX_CON_MOI_NUT)
    tieu_chi: TieuChiTomTat | None = None
    giai_thich: str = Field(default="", max_length=MAX_CHUOI_KET_QUA_BHYT)
    bang_chung: list[BangChungBHYT] = Field(
        default_factory=list,
        max_length=MAX_BANG_CHUNG_MOI_LA,
    )

    @model_validator(mode="after")
    def _validate_depth(self) -> Self:
        """Từ chối cây sâu vượt trần hợp đồng."""
        if _tree_depth(self) > MAX_DO_SAU_CAY_BHYT:
            raise ValueError(f"Độ sâu cây kết quả vượt quá {MAX_DO_SAU_CAY_BHYT}")
        return self


NutKetQua.model_rebuild()


class KetQuaDongBHYT(BhytModel):
    """Kết quả đối chiếu điều kiện chi trả BHYT cho một dòng thuốc trong ca."""

    chi_tiet_y_lenh_id: str = Field(min_length=1, max_length=120)
    ten_hien_thi: str = Field(min_length=1, max_length=MAX_CHUOI_KET_QUA_BHYT)
    nhom: NhomDongBHYT
    hoat_chat_ids: list[MaNganBHYT] = Field(default_factory=list, max_length=20)
    nhom_duong_dung: NhomDuongDungBHYT | None = None
    ket_luan: KetLuanBHYT
    nhan_hien_thi: str = Field(min_length=1, max_length=MAX_CHUOI_KET_QUA_BHYT)
    tom_tat: str = Field(default="", max_length=MAX_CHUOI_KET_QUA_BHYT)
    dong_danh_muc: DongDanhMuc | None = None
    dong_ung_vien: list[DongIdBHYT] = Field(default_factory=list, max_length=MAX_DONG_UNG_VIEN)
    ty_le_thanh_toan: int | None = Field(default=None, ge=0, le=100)
    ty_le_neu_dat: int | None = Field(default=None, ge=0, le=100)
    cac_ty_le_co_the: list[int] = Field(default_factory=list, max_length=20)
    cay_ket_qua: NutKetQua | None = None
    luu_y: list[ChuoiNganBHYT] = Field(default_factory=list, max_length=MAX_LUU_Y_DONG)
    du_lieu_chua_duyet: bool = False

    @field_validator("cac_ty_le_co_the")
    @classmethod
    def _validate_possible_rates(cls, values: list[int]) -> list[int]:
        """Mọi tỷ lệ trong cac_ty_le_co_the đều là số nguyên 0–100."""
        for rate in values:
            if not 0 <= rate <= 100:
                raise ValueError("cac_ty_le_co_the phải nằm trong khoảng 0 đến 100")
        return values


class KetQuaBHYTCa(BhytModel):
    """Kết quả chấm điều kiện BHYT cho toàn bộ các dòng thuốc của một ca bệnh."""

    ca_id: str = Field(min_length=1, max_length=80)
    co_so: CoSoTomTat
    van_ban: VanBanBHYT
    dong: list[KetQuaDongBHYT] = Field(default_factory=list, max_length=MAX_DONG_CA_BHYT)
    bi_cat: bool = False
    mien_tru: str = Field(default=MIEN_TRU_BHYT_CA, max_length=MAX_CHUOI_KET_QUA_BHYT)


MAX_BANG_CHUNG_AI_MOI_DONG = 300
MAX_CANH_BAO_AI = 200
NhanDinhAIBHYT = Literal["co_bang_chung", "khong_thay"]
LoaiBanGhiAIBHYT = Literal["dien_bien", "phieu_hoi_chan", "chan_doan"]


class BangChungAIBHYT(BhytModel):
    """Trích dẫn đã kiểm nguyên văn; luôn chờ dược sĩ xác nhận."""

    tieu_chi_id: str = Field(min_length=1, max_length=120)
    nhan_dinh: NhanDinhAIBHYT
    ban_ghi_id: str | None = Field(default=None, min_length=1, max_length=120)
    loai_ban_ghi: LoaiBanGhiAIBHYT | None = None
    trich_doan: str | None = Field(default=None, min_length=1, max_length=300)
    nhan: Literal["AI tìm thấy, chờ dược sĩ xác nhận", "AI không thấy trong văn bản tự do"]

    @model_validator(mode="after")
    def _validate_evidence(self) -> Self:
        """Nhãn và các trường trích dẫn phải đồng nhất với nhận định."""
        found = self.nhan_dinh == "co_bang_chung"
        if found:
            if not self.ban_ghi_id or not self.loai_ban_ghi or not self.trich_doan:
                raise ValueError("Bằng chứng thiếu bản ghi hoặc trích đoạn")
            if self.nhan != "AI tìm thấy, chờ dược sĩ xác nhận":
                raise ValueError("Nhãn không khớp nhận định")
        elif (
            any(v is not None for v in (self.ban_ghi_id, self.loai_ban_ghi, self.trich_doan))
            or self.nhan != "AI không thấy trong văn bản tự do"
        ):
            raise ValueError("Không thấy bằng chứng phải để trống các trường trích dẫn")
        return self


class DongBHYTAI(BhytModel):
    """Bằng chứng AI độc lập với kết luận BHYT của một dòng thuốc."""

    chi_tiet_y_lenh_id: str = Field(min_length=1, max_length=120)
    nhom: NhomDongBHYT
    bang_chung_ai: list[BangChungAIBHYT] = Field(
        default_factory=list, max_length=MAX_BANG_CHUNG_AI_MOI_DONG
    )


class KetQuaBHYTAI(BhytModel):
    """Trạng thái và kết quả tìm trích dẫn, chỉ giữ trong bộ nhớ tiến trình."""

    ca_id: str = Field(min_length=1, max_length=80)
    trang_thai: Literal["chua_chay", "dang_chay", "xong", "loi", "tat"]
    dong: list[DongBHYTAI] = Field(default_factory=list, max_length=MAX_DONG_CA_BHYT)
    so_lan_goi_llm: int = Field(default=0, ge=0, le=10)
    canh_bao: list[ChuoiNganBHYT] = Field(default_factory=list, max_length=MAX_CANH_BAO_AI)
    mo_hinh: str | None = Field(default=None, max_length=120)
    thoi_gian_ms: int | None = Field(default=None, ge=0)


class BanGhiDanhMucBHYT(BaseModel):
    """Bản ghi một dòng danh mục BHYT đọc từ tệp JSONL (đầu ra B1 hoặc bản đã nạp)."""

    model_config = ConfigDict(extra="ignore")

    dong_id: str = Field(min_length=1, max_length=120)
    van_ban_id: str = Field(default="TT-20-2022", min_length=1, max_length=80)
    phu_luc: PhuLucBHYT
    stt: int = Field(ge=1)
    thu_tu_dong: int = Field(ge=1)
    nhom_tac_dung: str | None = None
    ten_hoat_chat_van_ban: str = Field(min_length=1, max_length=500)
    la_phoi_hop: bool = False
    dang_thay_the: bool = False
    thanh_phan_thieu: list[TenThanhPhanThieu] = Field(
        default_factory=list,
        max_length=MAX_THANH_PHAN_THIEU,
    )
    thanh_phan: list[ThanhPhanBHYT] = Field(default_factory=list)
    duong_dung_van_ban: str = ""
    nhom_duong_dung: list[NhomDuongDungBHYT] = Field(default_factory=list)
    dang_dung: str | None = None
    don_vi: str | None = None
    noi_dung_cho_phep: NoiDungChoPhep | None = None
    can_hoi_chan: bool = False
    ty_le_thanh_toan: int | None = Field(default=None, ge=0, le=100)
    ty_le_mac_dinh: int | None = Field(default=None, ge=0, le=100)
    co_ty_le_theo_nhanh: bool = False
    ty_le_cac_gia_tri: list[int] = Field(default_factory=list)
    ghi_chu_nguyen_van: str | None = None
    ghi_chu_dung_chung: list[str] = Field(default_factory=list)
    tieu_chi: list[TieuChi] = Field(default_factory=list)
    bieu_thuc_dieu_kien: dict[str, Any] | None = None
    ma_dung_chung: str | None = None
    trang_pdf_vbhn15: int | None = Field(default=None, ge=1)
    do_tin_cay_trich: DoTinCayTrich = "html_thu_cap_chua_doi_chieu"
    trang_thai: TrangThaiDuyetBHYT = "cho_duoc_si_duyet"
    nguoi_duyet: str | None = None
    nguon_ban_ghi_ids: list[str] = Field(default_factory=list)
    phien_ban: str | None = None
    nguon_tep: str | None = None

    @field_validator(
        "thanh_phan",
        "thanh_phan_thieu",
        "nhom_duong_dung",
        "ty_le_cac_gia_tri",
        "ghi_chu_dung_chung",
        "tieu_chi",
        "nguon_ban_ghi_ids",
        mode="before",
    )
    @classmethod
    def _none_to_empty_list(cls, value: object) -> object:
        """Chuẩn hoá giá trị null ở các trường danh sách thành mảng rỗng."""
        return [] if value is None else value

    @field_validator("dang_thay_the", mode="before")
    @classmethod
    def _none_to_false(cls, value: object) -> object:
        """Chuẩn hoá giá trị null ở dang_thay_the thành False."""
        return False if value is None else value

    @field_validator("duong_dung_van_ban", mode="before")
    @classmethod
    def _none_to_empty_str(cls, value: object) -> object:
        """Chuẩn hoá đường dùng rỗng (ví dụ Phụ lục II) thành chuỗi rỗng."""
        return "" if value is None else value

    @field_validator("ty_le_cac_gia_tri")
    @classmethod
    def _validate_rates(cls, values: list[int]) -> list[int]:
        """Mọi tỷ lệ thanh toán đều phải là số nguyên 0–100."""
        for rate in values:
            if not 0 <= rate <= 100:
                raise ValueError("ty_le_cac_gia_tri phải nằm trong khoảng 0 đến 100")
        return values

    def to_dong_danh_muc(self, *, khop_theo_ten: bool = False) -> DongDanhMuc:
        """Chuyển bản ghi lưu trữ sang mô hình API, cắt ghi chú nguyên văn ở 4.000 ký tự."""
        return DongDanhMuc(
            dong_id=self.dong_id,
            phu_luc=self.phu_luc,
            stt=self.stt,
            thu_tu_dong=self.thu_tu_dong,
            nhom_tac_dung=self.nhom_tac_dung,
            ten_hoat_chat_van_ban=self.ten_hoat_chat_van_ban,
            la_phoi_hop=self.la_phoi_hop,
            dang_thay_the=self.dang_thay_the,
            thanh_phan_thieu=list(self.thanh_phan_thieu),
            thanh_phan=list(self.thanh_phan),
            khop_theo_ten=khop_theo_ten,
            duong_dung_van_ban=self.duong_dung_van_ban,
            nhom_duong_dung=list(self.nhom_duong_dung),
            noi_dung_cho_phep=self.noi_dung_cho_phep,
            can_hoi_chan=self.can_hoi_chan,
            ty_le_thanh_toan=self.ty_le_thanh_toan,
            ty_le_mac_dinh=self.ty_le_mac_dinh,
            co_ty_le_theo_nhanh=self.co_ty_le_theo_nhanh,
            ty_le_cac_gia_tri=list(self.ty_le_cac_gia_tri),
            ghi_chu_nguyen_van=truncate_note(self.ghi_chu_nguyen_van),
            ghi_chu_dung_chung=list(self.ghi_chu_dung_chung),
            tieu_chi=list(self.tieu_chi),
            bieu_thuc_dieu_kien=self.bieu_thuc_dieu_kien,
            trang_pdf_vbhn15=self.trang_pdf_vbhn15,
            do_tin_cay_trich=self.do_tin_cay_trich,
            trang_thai=self.trang_thai,
        )
