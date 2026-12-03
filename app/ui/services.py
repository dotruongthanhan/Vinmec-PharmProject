"""Lớp dịch vụ tách giao diện khỏi đường chạy thẩm định và hệ thống hỏi đáp."""

import json
from collections.abc import Collection, Sequence
from pathlib import Path
from threading import RLock
from typing import TYPE_CHECKING, Any, Literal, Protocol

from pydantic import BaseModel, Field

from app.domain.loader import load_case
from app.domain.models import CaBenh
from app.pipeline import KetQuaThamDinh, run_case
from app.rules import renal_dose as renal_dose_mod
from app.rules.renal_dose import RenalRuleBook, load_renal_rules

if TYPE_CHECKING:
    from app.api import schemas as s

_NOT_READY_MESSAGE = (
    "Chức năng hỏi thêm chưa được nối với hệ thống. Bảng nhận định bên trái vẫn dùng được."
)


class TrichDan(BaseModel):
    """Một mục trích dẫn gắn trong câu trả lời hỏi thêm."""

    so: int
    loai: Literal["du_lieu", "tinh_toan", "tai_lieu"]
    nhan: str
    ban_ghi_id: str | None = None


class TraLoi(BaseModel):
    """Kết quả trả về từ dịch vụ hỏi đáp theo ca bệnh."""

    trang_thai: Literal["chua_san_sang", "ok", "khong_co_nguon", "ngoai_pham_vi", "loi"]
    noi_dung: str
    trich_dan: list[TrichDan] = Field(default_factory=list)
    cong_cu_da_goi: list[str] = Field(default_factory=list)


class ReviewService(Protocol):
    """Giao diện dịch vụ nạp danh sách ca bệnh và chạy thẩm định từng ca."""

    def list_cases(self) -> tuple[list[CaBenh], list[tuple[str, str]]]:
        """Trả về cặp (danh sách ca hợp lệ, danh sách (tên tệp, lỗi))."""
        ...

    def review(self, ca: CaBenh) -> KetQuaThamDinh:
        """Chạy thẩm định một ca bệnh và trả kết quả tổng hợp."""
        ...


class AskService(Protocol):
    """Giao diện dịch vụ hỏi thêm về ca bệnh đang mở."""

    def ask(self, ca: CaBenh, cau_hoi: str, lich_su: list[tuple[str, str]]) -> TraLoi:
        """Trả lời câu hỏi về ca đang mở dựa trên lịch sử hội thoại."""
        ...


class PipelineReviewService:
    """Dịch vụ thẩm định dùng bộ nạp ca bệnh JSON (đơn đợt & đa đợt) và pipeline run_case."""

    def __init__(
        self,
        case_dir: Path | Sequence[Path],
        renal_rules_path: Path | None = None,
        allowlist: Collection[str] | None = None,
    ) -> None:
        if isinstance(case_dir, (str, Path)):
            self._case_dirs: tuple[Path, ...] = (Path(case_dir),)
        else:
            self._case_dirs = tuple(dict.fromkeys(Path(path) for path in case_dir))
        self._allowlist = frozenset(allowlist) if allowlist is not None else None
        if renal_rules_path is None:
            self._renal_rules_path = renal_dose_mod.DEFAULT_RENAL_RULES_PATH
        else:
            self._renal_rules_path = Path(renal_rules_path)
        self._renal_rules: RenalRuleBook | None = None
        self._lock = RLock()
        self._admin_by_patient: dict[str, s.AdministrativeRecord] = {}
        self._medical_by_case: dict[str, s.MedicalRecord] = {}

    def _get_renal_rules(self) -> RenalRuleBook:
        """Nạp và giữ bảng quy tắc chỉnh liều thận trên thực thể dịch vụ."""
        if self._renal_rules is None:
            self._renal_rules = load_renal_rules(self._renal_rules_path)
        return self._renal_rules

    def read_administrative(
        self, patient_ids: Sequence[str]
    ) -> dict[str, "s.AdministrativeRecord"]:
        """Trả dữ liệu hành chính đã nạp sẵn trong bộ nhớ cho các hồ sơ đa đợt từ tệp."""
        with self._lock:
            return {
                pid: self._admin_by_patient[pid]
                for pid in patient_ids
                if pid in self._admin_by_patient
            }

    def read_medical_record(self, case_id: str) -> "s.MedicalRecord | None":
        """Trả y lệnh và phiếu điều trị đã nạp sẵn cho hồ sơ đa đợt từ tệp."""
        with self._lock:
            return self._medical_by_case.get(case_id)

    def _load_multi_encounter_bundle(
        self,
        multi_items: list[tuple[Path, dict[str, Any]]],
    ) -> tuple[
        list[CaBenh],
        list[tuple[str, str]],
        dict[str, "s.AdministrativeRecord"],
        dict[str, "s.MedicalRecord"],
    ]:
        """Chuyển đổi hàng loạt hồ sơ đa đợt sang CaBenh, hành chính và phiếu điều trị."""
        from app.db.administrative import build_administrative, build_display_drugs
        from app.db.medical_record import build_medical_record
        from app.db.reader import build_cases
        from app.db.sources import prepare_case_files

        batch = prepare_case_files(multi_items, include_gold=False)
        errors: list[tuple[str, str]] = [
            (item.nguon_tep, f"{item.bang}: {item.ly_do}") for item in batch.rejected
        ]
        cases, build_errors = build_cases(batch.rows, allowlist=self._allowlist)
        errors.extend(build_errors)
        admin_rows = {**batch.rows, "thuoc_hien_thi": build_display_drugs(batch.rows)}
        patient_ids = [case.nguoi_benh.nguoi_benh_id for case in cases]
        admin_by_patient = build_administrative(admin_rows, patient_ids)
        medical_by_case = {
            case.ca_id: build_medical_record(batch.rows, case.nguoi_benh.nguoi_benh_id, case.ca_id)
            for case in cases
        }
        return cases, errors, admin_by_patient, medical_by_case

    def list_cases(self) -> tuple[list[CaBenh], list[tuple[str, str]]]:
        """Nạp toàn bộ ca bệnh hợp lệ trong các thư mục và gom lỗi từng tệp nếu có."""
        cases: list[CaBenh] = []
        seen_ids: set[str] = set()
        errors: list[tuple[str, str]] = []
        multi_items: list[tuple[Path, dict[str, Any]]] = []

        for folder in self._case_dirs:
            if not folder.exists():
                errors.append((str(folder), "Thư mục ca bệnh không tồn tại"))
                continue
            for file_path in sorted(folder.glob("*.json")):
                if file_path.name.startswith("_"):
                    continue
                try:
                    raw = json.loads(file_path.read_text(encoding="utf-8"))
                except (OSError, UnicodeError, ValueError) as exc:
                    errors.append((file_path.name, str(exc)))
                    continue
                if isinstance(raw, dict) and "ho_so_id" in raw:
                    raw_id = raw.get("ho_so_id")
                    if self._allowlist is not None and (
                        not isinstance(raw_id, str) or raw_id not in self._allowlist
                    ):
                        continue
                    if isinstance(raw_id, str) and raw_id in seen_ids:
                        continue
                    if isinstance(raw_id, str):
                        seen_ids.add(raw_id)
                    multi_items.append((file_path, raw))
                    continue
                if isinstance(raw, dict) and self._allowlist is not None:
                    raw_id = raw.get("ca_id")
                    if not isinstance(raw_id, str) or raw_id not in self._allowlist:
                        continue
                try:
                    flat_case = load_case(file_path)
                except Exception as exc:
                    errors.append((file_path.name, str(exc)))
                    continue
                if flat_case.ca_id in seen_ids:
                    continue
                seen_ids.add(flat_case.ca_id)
                cases.append(flat_case)

        admin_by_patient: dict[str, s.AdministrativeRecord] = {}
        medical_by_case: dict[str, s.MedicalRecord] = {}
        if multi_items:
            multi_cases, multi_errors, admin_by_patient, medical_by_case = (
                self._load_multi_encounter_bundle(multi_items)
            )
            cases.extend(multi_cases)
            errors.extend(multi_errors)

        with self._lock:
            self._admin_by_patient = admin_by_patient
            self._medical_by_case = medical_by_case

        cases.sort(key=lambda ca: ca.ca_id)
        return cases, errors

    def review(self, ca: CaBenh) -> KetQuaThamDinh:
        """Chạy pipeline thẩm định trên một ca bệnh."""
        from app.container import get_rule_context

        ctx = get_rule_context()
        return run_case(
            ca, self._get_renal_rules(), resolver=ctx.resolver, interactions=ctx.interactions
        )


class NotReadyAskService:
    """Bản cài tạm của dịch vụ hỏi thêm khi chưa nối đồ thị hỏi đáp."""

    def ask(self, ca: CaBenh, cau_hoi: str, lich_su: list[tuple[str, str]]) -> TraLoi:
        """Luôn trả trạng thái chưa sẵn sàng, không giả lập câu trả lời."""
        del ca, cau_hoi, lich_su
        return TraLoi(
            trang_thai="chua_san_sang",
            noi_dung=_NOT_READY_MESSAGE,
            trich_dan=[],
            cong_cu_da_goi=[],
        )
