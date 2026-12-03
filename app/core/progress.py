"""Theo dõi tiến trình các bước phân tích AI trong bộ nhớ, an toàn đa luồng và ngữ cảnh."""

import time
from collections.abc import Callable, Sequence
from contextvars import ContextVar
from dataclasses import dataclass, field
from threading import RLock
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.tracing.context import bat_dau_buoc_node, ket_thuc_buoc_node

MAX_PROGRESS_STEPS = 40
MAX_PROGRESS_TEXT_LEN = 160
MAX_ASK_PROGRESS_ENTRIES = 200
ASK_PROGRESS_RETENTION_SECONDS = 60.0

TrangThaiBuoc = Literal["cho", "dang_chay", "xong", "loi", "bo_qua"]
AskProgressKey = tuple[str, str]


def _clip_str(value: str, limit: int = MAX_PROGRESS_TEXT_LEN) -> str:
    """Cắt chuỗi theo trần độ dài hiển thị."""
    return value[:limit]


def _clip_opt(value: str | None, limit: int = MAX_PROGRESS_TEXT_LEN) -> str | None:
    """Cắt chuỗi tuỳ chọn theo trần độ dài hiển thị."""
    if value is None:
        return None
    return value[:limit]


class MucThongTinBuoc(BaseModel):
    """Một dòng cặp nhãn–giá trị trong hộp chi tiết mở rộng của một bước AI."""

    model_config = ConfigDict(extra="forbid")

    nhan: str
    gia_tri: str

    @field_validator("nhan", mode="before")
    @classmethod
    def _clip_nhan(cls, value: object) -> object:
        """Cắt nhãn tối đa 80 ký tự."""
        return _clip_str(value, 80) if isinstance(value, str) else value

    @field_validator("gia_tri", mode="before")
    @classmethod
    def _clip_gia_tri(cls, value: object) -> object:
        """Cắt giá trị tối đa 600 ký tự."""
        return _clip_str(value, 600) if isinstance(value, str) else value


class ThongTinBuoc(BaseModel):
    """Dữ liệu chi tiết mở rộng cho nút Xem thêm của một bước tiến trình AI."""

    model_config = ConfigDict(extra="forbid")

    tieu_de: str
    mo_ta: str | None = None
    muc: list[MucThongTinBuoc] = Field(default_factory=list, max_length=25)
    noi_dung: str | None = None

    @field_validator("tieu_de", mode="before")
    @classmethod
    def _clip_tieu_de(cls, value: object) -> object:
        """Cắt tiêu đề tối đa 120 ký tự."""
        return _clip_str(value, 120) if isinstance(value, str) else value

    @field_validator("mo_ta", mode="before")
    @classmethod
    def _clip_mo_ta(cls, value: object) -> object:
        """Cắt mô tả tối đa 300 ký tự."""
        return _clip_str(value, 300) if isinstance(value, str) else value

    @field_validator("muc", mode="before")
    @classmethod
    def _limit_muc(cls, value: object) -> object:
        """Giới hạn tối đa 25 mục hiển thị trong modal."""
        if isinstance(value, Sequence) and not isinstance(value, (str, bytes)):
            return list(value)[:25]
        return value

    @field_validator("noi_dung", mode="before")
    @classmethod
    def _clip_noi_dung(cls, value: object) -> object:
        """Cắt nội dung chi tiết tối đa 2000 ký tự."""
        return _clip_str(value, 2000) if isinstance(value, str) else value


class NguonTomTat(BaseModel):
    """Tóm tắt số đoạn lấy được theo từng nhãn nguồn công khai."""

    model_config = ConfigDict(extra="forbid")

    nhan: str
    so_doan: int = Field(ge=0)

    @field_validator("nhan", mode="before")
    @classmethod
    def _clip_nhan(cls, value: object) -> object:
        """Cắt nhãn nguồn tối đa 160 ký tự."""
        if isinstance(value, str):
            return _clip_str(value)
        return value


class BuocTienTrinh(BaseModel):
    """Ảnh chụp một bước tiến trình phân tích AI tại thời điểm truy vấn."""

    model_config = ConfigDict(extra="forbid")

    ma: str
    ten: str
    trang_thai: TrangThaiBuoc = "cho"
    chi_tiet: str | None = None
    nguon: list[NguonTomTat] = Field(default_factory=list)
    thoi_gian_ms: float | None = None
    ly_do: str | None = None
    goi_y: str | None = None
    thong_tin_them: ThongTinBuoc | None = None
    thong_tin_them: ThongTinBuoc | None = None

    @field_validator("ma", "ten", "chi_tiet", "ly_do", "goi_y", mode="before")
    @classmethod
    def _clip_strings(cls, value: object) -> object:
        """Cắt mọi chuỗi mô tả bước tối đa 160 ký tự."""
        if isinstance(value, str):
            return _clip_str(value)
        return value


@dataclass
class _StepRecord:
    """Bản ghi nội bộ có thể thay đổi của một bước trong Tiến trình."""

    ma: str
    ten: str
    trang_thai: TrangThaiBuoc = "cho"
    chi_tiet: str | None = None
    nguon: list[NguonTomTat] = field(default_factory=list)
    bat_dau: float | None = None
    ket_thuc: float | None = None
    thoi_gian_ms: float | None = None
    ly_do: str | None = None
    goi_y: str | None = None
    thong_tin_them: ThongTinBuoc | None = None


class TienTrinh:
    """Bộ ghi danh sách bước tiến trình theo thứ tự nối thêm, an toàn đa luồng."""

    def __init__(self, bat_dau: float | None = None) -> None:
        self._lock = RLock()
        self._bat_dau: float = bat_dau if bat_dau is not None else time.perf_counter()
        self._ket_thuc: float | None = None
        self._steps: list[_StepRecord] = []
        self._index: dict[str, int] = {}

    @property
    def thoi_diem_bat_dau(self) -> float:
        """Mốc `perf_counter()` lúc khởi tạo tiến trình."""
        return self._bat_dau

    @property
    def thoi_diem_ket_thuc(self) -> float | None:
        """Mốc `perf_counter()` lúc chốt tiến trình hoặc None nếu đang chạy."""
        with self._lock:
            return self._ket_thuc

    def _append_unlocked(self, ma: str, ten: str) -> _StepRecord | None:
        """Thêm bước mới nếu chưa tồn tại và chưa vượt trần 40 bước."""
        clipped_ma = _clip_str(ma)
        if clipped_ma in self._index or len(self._steps) >= MAX_PROGRESS_STEPS:
            return None
        record = _StepRecord(ma=clipped_ma, ten=_clip_str(ten))
        self._index[clipped_ma] = len(self._steps)
        self._steps.append(record)
        return record

    def dang_ky(self, ma: str, ten: str) -> None:
        """Đăng ký sẵn một bước ở trạng thái chờ."""
        with self._lock:
            self._append_unlocked(ma, ten)

    def them(self, ma: str, ten: str) -> None:
        """Nối thêm bước mới; vượt trần 40 bước thì bỏ qua im lặng."""
        with self._lock:
            self._append_unlocked(ma, ten)

    def bat_dau(self, ma: str, chi_tiet: str | None = None, ten: str | None = None) -> None:
        """Đánh dấu bước bắt đầu chạy và ghi mốc thời gian.

        Bước chưa có thì được tạo ngay lúc bắt đầu (hiển thị dần theo diễn biến thật); `ten` đặt
        hoặc cập nhật tên hiển thị.
        """
        with self._lock:
            clipped_ma = _clip_str(ma)
            idx = self._index.get(clipped_ma)
            if idx is None:
                record = self._append_unlocked(clipped_ma, ten if ten is not None else clipped_ma)
                if record is None:
                    return
            else:
                record = self._steps[idx]
                if ten is not None:
                    record.ten = _clip_str(ten)
            record.trang_thai = "dang_chay"
            record.bat_dau = time.perf_counter()
            record.ket_thuc = None
            record.thoi_gian_ms = None
            record.chi_tiet = _clip_opt(chi_tiet)
            record.ly_do = None
            record.goi_y = None
            record.thong_tin_them = None

    def xong(
        self,
        ma: str,
        chi_tiet: str | None = None,
        nguon: list[NguonTomTat] | None = None,
        thong_tin_them: ThongTinBuoc | None = None,
    ) -> None:
        """Đánh dấu bước hoàn tất và chốt thời lượng chạy."""
        with self._lock:
            idx = self._index.get(_clip_str(ma))
            if idx is None:
                return
            record = self._steps[idx]
            now = time.perf_counter()
            if record.bat_dau is None:
                record.bat_dau = now
            record.trang_thai = "xong"
            record.ket_thuc = now
            record.thoi_gian_ms = max(0.0, (now - record.bat_dau) * 1000.0)
            record.chi_tiet = _clip_opt(chi_tiet)
            record.nguon = (
                [NguonTomTat(nhan=item.nhan, so_doan=item.so_doan) for item in nguon]
                if nguon
                else []
            )
            record.ly_do = None
            record.goi_y = None
            record.thong_tin_them = (
                thong_tin_them.model_copy(deep=True) if thong_tin_them is not None else None
            )

    def cap_nhat_thong_tin_them(
        self,
        ma: str,
        thong_tin_them: ThongTinBuoc | None,
    ) -> None:
        """Cập nhật thông tin mở rộng của bước đã ghi mà không đổi thời lượng."""
        with self._lock:
            idx = self._index.get(_clip_str(ma))
            if idx is None:
                return
            self._steps[idx].thong_tin_them = (
                thong_tin_them.model_copy(deep=True) if thong_tin_them is not None else None
            )

    def loi(
        self,
        ma: str,
        ly_do: str,
        goi_y: str | None = None,
        thong_tin_them: ThongTinBuoc | None = None,
    ) -> None:
        """Đánh dấu bước lỗi kèm lý do an toàn và gợi ý cho dược sĩ."""
        with self._lock:
            idx = self._index.get(_clip_str(ma))
            if idx is None:
                return
            record = self._steps[idx]
            now = time.perf_counter()
            if record.bat_dau is None:
                record.bat_dau = now
            record.trang_thai = "loi"
            record.ket_thuc = now
            record.thoi_gian_ms = max(0.0, (now - record.bat_dau) * 1000.0)
            record.chi_tiet = None
            record.ly_do = _clip_opt(ly_do)
            record.goi_y = _clip_opt(goi_y)
            record.thong_tin_them = (
                thong_tin_them.model_copy(deep=True) if thong_tin_them is not None else None
            )

    def dang_chay_ma(self) -> str | None:
        """Trả mã bước đang ở trạng thái dang_chay gần nhất nếu có."""
        with self._lock:
            for record in reversed(self._steps):
                if record.trang_thai == "dang_chay":
                    return record.ma
            return None

    def chot(self, thanh_cong: bool) -> None:
        """Chốt toàn bộ bước còn chờ hoặc đang chạy khi tác vụ kết thúc."""
        with self._lock:
            now = time.perf_counter()
            if self._ket_thuc is None:
                self._ket_thuc = now
            end_time = self._ket_thuc
            for record in self._steps:
                if record.trang_thai == "cho":
                    record.trang_thai = "bo_qua"
                    record.thoi_gian_ms = None
                elif record.trang_thai == "dang_chay":
                    if record.bat_dau is None:
                        record.bat_dau = end_time
                    record.ket_thuc = end_time
                    record.thoi_gian_ms = max(0.0, (end_time - record.bat_dau) * 1000.0)
                    if thanh_cong:
                        record.trang_thai = "xong"
                    else:
                        record.trang_thai = "loi"
                        if record.ly_do is None:
                            record.ly_do = "Bước phân tích không hoàn tất"
                        if record.goi_y is None:
                            record.goi_y = "Bảng luật vẫn dùng được; bấm Thử lại sau ít phút"

    def chup(self, now: float | None = None) -> list[BuocTienTrinh]:
        """Trả bản sao danh sách bước hiện tại; bước đang chạy có thời gian tới `now`."""
        with self._lock:
            current = (
                now
                if now is not None
                else (self._ket_thuc if self._ket_thuc is not None else time.perf_counter())
            )
            snapshot: list[BuocTienTrinh] = []
            for record in self._steps:
                if record.trang_thai == "dang_chay" and record.bat_dau is not None:
                    elapsed_ms: float | None = max(0.0, (current - record.bat_dau) * 1000.0)
                else:
                    elapsed_ms = record.thoi_gian_ms
                snapshot.append(
                    BuocTienTrinh(
                        ma=record.ma,
                        ten=record.ten,
                        trang_thai=record.trang_thai,
                        chi_tiet=record.chi_tiet,
                        nguon=[NguonTomTat(nhan=n.nhan, so_doan=n.so_doan) for n in record.nguon],
                        thoi_gian_ms=elapsed_ms,
                        ly_do=record.ly_do,
                        goi_y=record.goi_y,
                        thong_tin_them=(
                            record.thong_tin_them.model_copy(deep=True)
                            if record.thong_tin_them is not None
                            else None
                        ),
                    )
                )
            return snapshot

    def tong_ms(self, now: float | None = None) -> float:
        """Tổng thời gian chạy (ms) tới thời điểm `now` hoặc lúc kết thúc."""
        with self._lock:
            current = (
                now
                if now is not None
                else (self._ket_thuc if self._ket_thuc is not None else time.perf_counter())
            )
            return max(0.0, (current - self._bat_dau) * 1000.0)


tien_trinh_hien_tai: ContextVar[TienTrinh | None] = ContextVar(
    "tien_trinh_hien_tai",
    default=None,
)


def ghi_buoc(
    hanh_dong: Literal["dang_ky", "them", "bat_dau", "xong", "loi", "cap_nhat_thong_tin_them"],
    ma: str,
    *,
    ten: str | None = None,
    chi_tiet: str | None = None,
    nguon: list[NguonTomTat] | None = None,
    ly_do: str | None = None,
    goi_y: str | None = None,
    thong_tin_them: ThongTinBuoc | None = None,
) -> None:
    """Ghi sự kiện vào bộ tiến trình trong ContextVar và span node của tracer nếu có."""
    # Không truyền thong_tin_them sang tracer để tuyệt đối không lưu định danh thật vào vết.
    if not ma.startswith("cong_cu_"):
        if hanh_dong == "bat_dau":
            bat_dau_buoc_node(ma)
        elif hanh_dong == "xong":
            ket_thuc_buoc_node(
                ma,
                trang_thai="ok",
                so_nguon=len(nguon) if nguon else None,
                so_doan=sum(item.so_doan for item in nguon) if nguon else None,
            )
        elif hanh_dong == "loi":
            ket_thuc_buoc_node(ma, trang_thai="loi")

    tracker = tien_trinh_hien_tai.get()
    if tracker is None:
        return
    if hanh_dong == "dang_ky":
        tracker.dang_ky(ma, ten if ten is not None else ma)
    elif hanh_dong == "them":
        tracker.them(ma, ten if ten is not None else ma)
    elif hanh_dong == "bat_dau":
        tracker.bat_dau(ma, chi_tiet=chi_tiet, ten=ten)
    elif hanh_dong == "xong":
        tracker.xong(ma, chi_tiet=chi_tiet, nguon=nguon, thong_tin_them=thong_tin_them)
    elif hanh_dong == "loi":
        tracker.loi(
            ma,
            ly_do=ly_do or "Bước phân tích gặp lỗi",
            goi_y=goi_y,
            thong_tin_them=thong_tin_them,
        )
    elif hanh_dong == "cap_nhat_thong_tin_them":
        tracker.cap_nhat_thong_tin_them(ma, thong_tin_them)


@dataclass
class _AskProgressEntry:
    """Mục tiến trình hỏi đáp đang chạy hoặc mới xong trong sổ đăng ký."""

    token: int
    tracker: TienTrinh
    dang_chay: bool = True
    xong_luc: float | None = None
    ket_thuc_perf: float | None = None


class AskProgressRegistry:
    """Sổ đăng ký tiến trình hỏi đáp theo (ca_id, nguoi_dung_id), an toàn đa luồng."""

    def __init__(
        self,
        *,
        clock: Callable[[], float] | None = None,
        retention_seconds: float = ASK_PROGRESS_RETENTION_SECONDS,
        max_entries: int = MAX_ASK_PROGRESS_ENTRIES,
    ) -> None:
        self._lock = RLock()
        self._clock = clock
        self._retention_seconds = retention_seconds
        self._max_entries = max(1, max_entries)
        self._entries: dict[AskProgressKey, _AskProgressEntry] = {}
        self._next_token = 0

    def _now(self) -> float:
        """Lấy mốc đồng hồ đơn điệu hiện tại (cho phép giả lập trong kiểm thử)."""
        return self._clock() if self._clock is not None else time.monotonic()

    def _prune_expired_locked(self, now_mono: float) -> None:
        """Xoá các mục đã hoàn tất quá thời hạn lưu giữ."""
        expired = [
            key
            for key, entry in self._entries.items()
            if (
                not entry.dang_chay
                and entry.xong_luc is not None
                and now_mono - entry.xong_luc >= self._retention_seconds
            )
        ]
        for key in expired:
            del self._entries[key]

    def bat_dau(
        self,
        khoa: AskProgressKey,
        cac_buoc_dang_ky: Sequence[tuple[str, str]],
    ) -> tuple[int, TienTrinh]:
        """Tạo mục tiến trình mới thay mục cũ cùng khoá và giữ trần 200 mục."""
        with self._lock:
            self._prune_expired_locked(self._now())
            self._entries.pop(khoa, None)
            while len(self._entries) >= self._max_entries:
                del self._entries[next(iter(self._entries))]
            tracker = TienTrinh()
            for ma, ten in cac_buoc_dang_ky:
                tracker.dang_ky(ma, ten)
            self._next_token += 1
            token = self._next_token
            self._entries[khoa] = _AskProgressEntry(token=token, tracker=tracker)
            return token, tracker

    def ket_thuc(self, khoa: AskProgressKey, token: int, thanh_cong: bool) -> None:
        """Chốt mục tiến trình khớp token và giữ thêm 60 giây trước khi dọn."""
        with self._lock:
            entry = self._entries.get(khoa)
            if entry is None or entry.token != token or not entry.dang_chay:
                return
            entry.tracker.chot(thanh_cong)
            entry.dang_chay = False
            now_mono = self._now()
            entry.xong_luc = now_mono
            entry.ket_thuc_perf = entry.tracker.thoi_diem_ket_thuc
            self._prune_expired_locked(now_mono)

    def doc(self, khoa: AskProgressKey) -> tuple[bool, list[BuocTienTrinh], float] | None:
        """Đọc trạng thái, danh sách bước và tổng thời gian nếu mục còn hạn."""
        with self._lock:
            self._prune_expired_locked(self._now())
            entry = self._entries.get(khoa)
            if entry is None:
                return None
            snapshot_at = entry.ket_thuc_perf if not entry.dang_chay else None
            return (
                entry.dang_chay,
                entry.tracker.chup(now=snapshot_at),
                entry.tracker.tong_ms(now=snapshot_at),
            )
