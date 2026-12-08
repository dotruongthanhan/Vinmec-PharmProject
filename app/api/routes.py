"""Các điểm cuối HTTP theo hợp đồng API v1, bổ sung v1.1 và hỏi đáp v1.2."""

from typing import Annotated

from fastapi import APIRouter, Body, Depends, HTTPException, Path, Query, Request, Response
from fastapi.responses import JSONResponse

from app.api import formulas, lookup
from app.api import schemas as s
from app.api.auth_schemas import NguoiDung
from app.api.service import CaseService
from app.auth.dependencies import require_role, revoke_current_session
from app.auth.principal import Principal
from app.auth.roles import ADMIN, CLINICAL_PHARMACIST
from app.bhyt.models import CoSoBHYT
from app.bhyt.store import (
    BhytChuaNapError,
    BhytStore,
    HoatChatKhongTonTaiError,
    get_bhyt_store,
    get_co_so_bhyt,
    load_co_so_bhyt,
)

router = APIRouter(prefix="/api")
_allowed = require_role(CLINICAL_PHARMACIST, ADMIN)
Caller = Annotated[Principal, Depends(_allowed)]
Writer = Annotated[Principal, Depends(require_role(CLINICAL_PHARMACIST, ADMIN, strict=True))]
LogoutCaller = Annotated[Principal, Depends(require_role(CLINICAL_PHARMACIST, ADMIN, online=False))]


def _service(request: Request) -> CaseService:
    """Lấy dịch vụ được gắn trên ứng dụng, thuận tiện tiêm khi kiểm thử."""
    return request.app.state.service


def _bhyt_store(request: Request) -> BhytStore:
    """Lấy kho BHYT gắn trên app.state khi kiểm thử; không thì dựng theo cấu hình."""
    store = getattr(request.app.state, "bhyt_store", None)
    if store is not None:
        return store
    return get_bhyt_store()


def _bhyt_co_so(request: Request) -> CoSoBHYT:
    """Lấy cấu hình cơ sở BHYT trên app.state khi kiểm thử; không thì đọc theo settings."""
    co_so = getattr(request.app.state, "bhyt_co_so", None)
    if co_so is not None:
        return co_so
    co_so_path = getattr(request.app.state, "bhyt_co_so_path", None)
    if co_so_path is not None:
        return load_co_so_bhyt(co_so_path)
    return get_co_so_bhyt()


@router.get("/health")
def health(request: Request) -> dict[str, object]:
    """Báo tình trạng và chế độ thực tế."""
    return {
        "ok": True,
        "che_do": _service(request).mode(),
        "xac_thuc": request.app.state.auth_settings.auth_mode,
    }


@router.get("/me", response_model=NguoiDung)
def me(principal: Caller) -> NguoiDung:
    """Trả danh tính và vai trò đã được máy chủ kiểm tra."""
    return NguoiDung(
        id=principal.nguoi_dung_id,
        email=principal.email,
        vai_tro=principal.vai_tro,
        phien_id=principal.phien_id,
    )


@router.post("/dang-xuat")
def sign_out(request: Request, principal: LogoutCaller) -> dict[str, bool]:
    """Thu hồi phiên hiện tại trước khi phía web đăng xuất Supabase."""
    revoke_current_session(request, principal)
    return {"ok": True}


@router.get("/cases", response_model=s.DanhSachCa)
def list_cases(request: Request, response: Response, principal: Caller) -> s.DanhSachCa:
    """Trả hàng đợi thẩm định."""
    response.headers["Cache-Control"] = "private, no-store"
    return _service(request).list_cases()


@router.get("/cases/{ca_id}", response_model=s.ChiTietCa)
def get_case(ca_id: str, request: Request, response: Response, principal: Caller) -> s.ChiTietCa:
    """Trả chi tiết ca bệnh đã nạp."""
    response.headers["Cache-Control"] = "private, no-store"
    return _service(request).get_case(ca_id)


@router.get("/cases/{ca_id}/bhyt", response_model=s.KetQuaBHYTCa)
def get_case_bhyt(
    ca_id: Annotated[str, Path(min_length=1, max_length=80, pattern="^[A-Za-z0-9_-]+$")],
    request: Request,
    response: Response,
    principal: Caller,
) -> s.KetQuaBHYTCa | JSONResponse:
    """Chấm điều kiện chi trả BHYT ngay cho một ca bệnh; không lưu và không gọi LLM."""
    del principal
    response.headers["Cache-Control"] = "private, no-store"
    try:
        co_so = _bhyt_co_so(request)
        store = _bhyt_store(request)
        return _service(request).get_case_bhyt(ca_id, store=store, co_so=co_so)
    except BhytChuaNapError:
        request.state.ma_loi = "bhyt_chua_nap"
        return JSONResponse(
            status_code=503,
            content={"ma_loi": "bhyt_chua_nap"},
            headers={"Cache-Control": "private, no-store"},
        )


@router.post("/cases/{ca_id}/bhyt/ai", response_model=s.KetQuaBHYTAI)
def start_bhyt_ai(
    ca_id: Annotated[str, Path(min_length=1, max_length=80, pattern="^[A-Za-z0-9_-]+$")],
    request: Request,
    response: Response,
    principal: Writer,
    body: Annotated[s.ChayAI | None, Body()] = None,
) -> s.KetQuaBHYTAI | JSONResponse:
    """Vai trò duoc_si_ls/admin, kiểm ghi trực tuyến như /ai; chống trùng theo ca."""
    response.headers["Cache-Control"] = "private, no-store"
    service = _service(request)
    service.require_case(ca_id)
    try:
        return service.start_bhyt_ai(
            ca_id, store=_bhyt_store(request), co_so=_bhyt_co_so(request),
            restart=body.chay_lai if body is not None else False, principal=principal,
        )
    except BhytChuaNapError:
        request.state.ma_loi = "bhyt_chua_nap"
        return JSONResponse(
            status_code=503, content={"ma_loi": "bhyt_chua_nap"},
            headers={"Cache-Control": "private, no-store"},
        )


@router.get("/cases/{ca_id}/bhyt/ai", response_model=s.KetQuaBHYTAI)
def get_bhyt_ai(
    ca_id: Annotated[str, Path(min_length=1, max_length=80, pattern="^[A-Za-z0-9_-]+$")],
    request: Request,
    response: Response,
    principal: Caller,
) -> s.KetQuaBHYTAI | JSONResponse:
    """Vai trò đọc duoc_si_ls/admin như /ai, không khởi động tác vụ."""
    response.headers["Cache-Control"] = "private, no-store"
    service = _service(request)
    service.require_case(ca_id)
    try:
        _bhyt_co_so(request)
        return service.get_bhyt_ai(ca_id, store=_bhyt_store(request))
    except BhytChuaNapError:
        request.state.ma_loi = "bhyt_chua_nap"
        return JSONResponse(
            status_code=503, content={"ma_loi": "bhyt_chua_nap"},
            headers={"Cache-Control": "private, no-store"},
        )


@router.get("/cases/{ca_id}/lich-su-tham-dinh", response_model=s.LichSuThamDinh)
def get_review_history(
    ca_id: str, request: Request, response: Response, principal: Caller
) -> s.LichSuThamDinh:
    """Trả danh sách các lần hệ thống đã thẩm định và lưu cho ca bệnh."""
    response.headers["Cache-Control"] = "private, no-store"
    return _service(request).list_review_history(ca_id)


@router.get("/cases/{ca_id}/records/{ban_ghi_id}", response_model=s.BanGhi)
def get_record(ca_id: str, ban_ghi_id: str, request: Request, principal: Caller) -> s.BanGhi:
    """Trả bản ghi thuộc ca đang mở."""
    return _service(request).get_record(ca_id, ban_ghi_id)


@router.post(
    "/cases/{ca_id}/feedback",
    response_model=s.PhanHoiDaGhi,
)
def feedback(ca_id: str, body: s.GuiPhanHoi, request: Request, principal: Writer) -> s.PhanHoiDaGhi:
    """Ghi phản hồi của dược sĩ, là điểm ghi duy nhất."""
    return _service(request).feedback(ca_id, body, principal)


@router.get("/conversations")
def list_conversations(request: Request, principal: Caller) -> dict[str, list[dict[str, object]]]:
    """Đọc lịch sử hội thoại đã lưu theo từng phạm vi (chung và từng ca)."""
    return _service(request).list_conversations(principal)


@router.post("/conversations/{ca_id}/clear")
def clear_conversation(ca_id: str, request: Request, principal: Writer) -> dict[str, bool]:
    """Xoá lịch sử hội thoại của một phạm vi."""
    _service(request).clear_conversation(ca_id, principal)
    return {"ok": True}


@router.get("/ask/tien-trinh", response_model=s.TienTrinhHoiDap)
def get_global_ask_progress(
    request: Request, response: Response, principal: Caller
) -> s.TienTrinhHoiDap:
    """Đọc tiến trình câu hỏi chung đang xử lý hoặc vừa xong của chính người gọi."""
    response.headers["Cache-Control"] = "private, no-store"
    return _service(request).get_ask_progress("__global__", principal)


@router.post("/ask", response_model=s.TraLoi)
def ask_global(
    body: s.GuiCauHoi, request: Request, response: Response, principal: Writer
) -> s.TraLoi:
    """Trả lời câu hỏi chung trên toàn bộ danh sách y lệnh và kho tài liệu."""
    result = _service(request).ask("__global__", body, principal)
    if result.ma_vet:
        response.headers["X-Ma-Vet"] = result.ma_vet
    return result


@router.get("/cases/{ca_id}/ask/tien-trinh", response_model=s.TienTrinhHoiDap)
def get_case_ask_progress(
    ca_id: Annotated[str, Path(min_length=1, max_length=128)],
    request: Request,
    response: Response,
    principal: Caller,
) -> s.TienTrinhHoiDap:
    """Đọc tiến trình hỏi đáp theo ca đang xử lý hoặc vừa xong của chính người gọi."""
    response.headers["Cache-Control"] = "private, no-store"
    return _service(request).get_ask_progress(ca_id, principal)


@router.post("/cases/{ca_id}/ask", response_model=s.TraLoi)
def ask(
    ca_id: str,
    body: s.GuiCauHoi,
    request: Request,
    response: Response,
    principal: Writer,
) -> s.TraLoi:
    """Trả lời câu hỏi theo ca bệnh đang mở dựa trên hồ sơ và tài liệu."""
    result = _service(request).ask(ca_id, body, principal)
    if result.ma_vet:
        response.headers["X-Ma-Vet"] = result.ma_vet
    return result


@router.post("/cases/{ca_id}/ai", response_model=s.KetQuaAI)
def start_ai(
    ca_id: str,
    request: Request,
    principal: Writer,
    body: Annotated[s.ChayAI | None, Body()] = None,
) -> s.KetQuaAI:
    """Khởi động phân tích AI nền cho một ca hoặc trả trạng thái hiện có."""
    return _service(request).start_ai(
        ca_id,
        restart=body.chay_lai if body is not None else False,
        principal=principal,
    )


@router.get("/cases/{ca_id}/ai", response_model=s.KetQuaAI)
def get_ai(ca_id: str, request: Request, principal: Caller) -> s.KetQuaAI:
    """Chỉ đọc trạng thái phân tích AI hiện tại của ca bệnh."""
    return _service(request).get_ai(ca_id)


@router.get("/cases/{ca_id}/sources/{doan_trich_id}", response_model=s.DoanNguon)
def get_source(ca_id: str, doan_trich_id: str, request: Request, principal: Caller) -> s.DoanNguon:
    """Trả nguyên văn đoạn nguồn đã cấp cho ca bệnh trong lần phân tích gần nhất."""
    return _service(request).get_source(ca_id, doan_trich_id, principal)


@router.get("/thuoc", response_model=s.DanhSachThuoc)
def search_drugs(
    response: Response,
    principal: Caller,
    q: Annotated[str | None, Query(max_length=100)] = None,
    trang: Annotated[int, Query(ge=1, le=10000)] = 1,
    so_dong: Annotated[int, Query(ge=1, le=100)] = 30,
) -> s.DanhSachThuoc:
    """Tìm hoạt chất theo tên thuốc, hoạt chất hoặc đồng nghĩa (không dấu)."""
    response.headers["Cache-Control"] = "private, no-store"
    return lookup.search_drugs(q, trang, so_dong)


@router.get("/thuoc/goi-y", response_model=s.KetQuaGoiYThuoc)
def suggest_drugs(
    response: Response,
    principal: Caller,
    q: Annotated[str, Query(max_length=100)],
    gioi_han: Annotated[int, Query(ge=1, le=15)] = 8,
) -> s.KetQuaGoiYThuoc:
    """Gợi ý tên thuốc khi gõ (hoạt chất, đồng nghĩa, biệt dược); không ghi q vào nhật ký."""
    response.headers["Cache-Control"] = "private, no-store"
    return lookup.suggest_drugs(q, gioi_han)


@router.get("/thuoc/{hoat_chat_id}", response_model=s.ChiTietThuoc)
def drug_detail(hoat_chat_id: str, response: Response, principal: Caller) -> s.ChiTietThuoc:
    """Toàn bộ thông tin tra cứu của một hoạt chất, mỗi phần ghi nguồn."""
    response.headers["Cache-Control"] = "private, no-store"
    return lookup.drug_detail(hoat_chat_id)


@router.get("/bhyt/thuoc/{hoat_chat_id}", response_model=s.TraCuuBHYT)
def bhyt_drug_detail(
    hoat_chat_id: Annotated[str, Path(min_length=1, max_length=80, pattern="^[a-z0-9_]+$")],
    request: Request,
    response: Response,
    principal: Caller,
) -> s.TraCuuBHYT | JSONResponse:
    """Tra cứu điều kiện chi trả BHYT theo hoạt chất; không ghi mã thuốc kèm người dùng vào log."""
    del principal
    response.headers["Cache-Control"] = "private, no-store"
    try:
        return _bhyt_store(request).tra_cuu(hoat_chat_id)
    except BhytChuaNapError:
        request.state.ma_loi = "bhyt_chua_nap"
        return JSONResponse(
            status_code=503,
            content={"ma_loi": "bhyt_chua_nap"},
            headers={"Cache-Control": "private, no-store"},
        )
    except HoatChatKhongTonTaiError:
        raise HTTPException(
            404,
            detail={"ma": "khong_tim_thay", "thong_bao": "Không tìm thấy hoạt chất."},
            headers={"Cache-Control": "private, no-store"},
        ) from None


@router.get("/bhyt/van-ban", response_model=s.DanhSachVanBanBHYT)
def bhyt_documents(
    request: Request,
    response: Response,
    principal: Caller,
) -> s.DanhSachVanBanBHYT | JSONResponse:
    """Danh sách văn bản danh mục BHYT đang áp dụng và các văn bản liên quan."""
    del principal
    response.headers["Cache-Control"] = "private, no-store"
    try:
        return _bhyt_store(request).van_ban()
    except BhytChuaNapError:
        request.state.ma_loi = "bhyt_chua_nap"
        return JSONResponse(
            status_code=503,
            content={"ma_loi": "bhyt_chua_nap"},
            headers={"Cache-Control": "private, no-store"},
        )


@router.post("/tuong-tac", response_model=s.KetQuaTraTuongTac)
def lookup_interactions(
    body: s.TraTuongTacYeuCau, response: Response, principal: Caller
) -> s.KetQuaTraTuongTac:
    """Tra tương tác thủ công giữa các tên thuốc tự do; chỉ đọc, không lưu."""
    response.headers["Cache-Control"] = "private, no-store"
    return lookup.lookup_interactions(body.thuoc)


@router.get("/cong-thuc", response_model=s.DanhMucCongThuc)
def list_formulas(response: Response, principal: Caller) -> s.DanhMucCongThuc:
    """Danh mục công thức lâm sàng đã cài."""
    response.headers["Cache-Control"] = "private, no-store"
    return formulas.list_formulas()


@router.post("/cong-thuc/{ma}", response_model=s.KetQuaCongThuc)
def calculate_formula(
    ma: str, body: s.TinhCongThucYeuCau, response: Response, principal: Caller
) -> s.KetQuaCongThuc:
    """Tính một công thức bằng hàm đã cài và kiểm; không dùng LLM."""
    response.headers["Cache-Control"] = "private, no-store"
    return formulas.calculate(ma, body.dau_vao)
