"""Tìm trích dẫn đã che định danh, không thay đổi kết quả bộ luật BHYT."""

from __future__ import annotations

import json
import logging
import time
import unicodedata
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from threading import BoundedSemaphore
from typing import Any, TypeVar

from pydantic import ValidationError

from app.api.rate_limit import DailyBudget
from app.bhyt.models import (
    MAX_BANG_CHUNG_AI_MOI_DONG,
    BangChungAIBHYT,
    DongBHYTAI,
    KetQuaBHYTAI,
    KetQuaBHYTCa,
    KetQuaDongBHYT,
    LoaiBanGhiAIBHYT,
    NutKetQua,
    TieuChiTomTat,
)
from app.config.settings import BhytAiSettings, CaseContextSettings, load_case_source, load_settings
from app.core.errors import ProviderError
from app.core.interfaces import LLMClient
from app.core.types import ChatMessage
from app.deid.known import IdentifierLookupError, _default_case_dirs, known_identifiers
from app.deid.scrubber import DeidError
from app.deid.session import DeidSession
from app.domain.models import CaBenh
from app.llm.case_context import RecordIdMap
from app.llm.prompt_loader import load_prompt
from app.orchestration.ask import _has_injection_directive, _sanitize_markers
from app.providers.http import han_chot_llm
from app.providers.llm_client import ChatLLMClient
from app.tracing import vet_hien_tai

_LOGGER = logging.getLogger(__name__)
_PROMPT = Path(__file__).resolve().parents[2] / "config/prompts/bhyt_bang_chung.v1.md"
# Cùng thời gian chờ mặc định của providers.http.post_chat_json.
_LLM_TIMEOUT_SECONDS = 60.0
_TEXT_TYPES = {"chan_doan", "tinh_trang_lam_sang", "muc_do_benh", "bac_dieu_tri", "hoi_chan"}
_FOUND_LABEL = "AI tìm thấy, chờ dược sĩ xác nhận"
_NOT_FOUND_LABEL = "AI không thấy trong văn bản tự do"
_T = TypeVar("_T")


class _BudgetExhausted(Exception):
    """Không còn lượt trước khi gửi yêu cầu tới mô hình."""


@dataclass(frozen=True)
class _SafeRecord:
    """Văn bản đã che và mã thật chỉ tồn tại trong bộ nhớ của lượt chạy."""

    real_id: str
    kind: LoaiBanGhiAIBHYT
    text: str


def _normalize(text: str) -> str:
    """Chuẩn hoá NFC và khoảng trắng, giữ nguyên dấu và hoa thường."""
    return " ".join(unicodedata.normalize("NFC", text).split())


def _open_deid_session(ca: CaBenh, warnings: list[str]) -> DeidSession:
    """Phiên che cùng ca; nguồn tệp tra cả các thư mục ca bổ sung cấu hình."""
    if load_case_source() == "file":
        root = Path(__file__).resolve().parents[2]
        folders = [
            *_default_case_dirs(),
            *(root / folder for folder in load_settings().app.case_dirs_bo_sung),
        ]
        return DeidSession(known_identifiers(ca, source="file", case_dirs=folders))
    return DeidSession(known_identifiers(ca, source="db"))


def _suspicious(text: str) -> bool:
    """Tái sử dụng bộ lọc chung, kiểm cả biến thể chứa ký tự vô hình/đảo chiều."""
    normalized = unicodedata.normalize("NFC", text)
    visible = "".join(c for c in normalized if unicodedata.category(c) != "Cf")
    return _has_injection_directive(normalized) or _has_injection_directive(visible)


def _register_ids(value: Any, ids: RecordIdMap) -> None:
    """Đăng ký mã trước khi xử lý chữ để mã thật trong nội dung cũng được thay."""
    if isinstance(value, dict):
        for key, item in value.items():
            if key.endswith("_id") and isinstance(item, str) and item:
                ids.tam(item)
            _register_ids(item, ids)
    elif isinstance(value, list):
        for item in value:
            _register_ids(item, ids)


def _select_leaves(line: KetQuaDongBHYT) -> list[TieuChiTomTat]:
    """Chọn đúng lá từ cây đã chấm; nguồn bằng chứng tra ở metadata cùng dòng."""
    if line.ket_luan in {"khong_ap_dung", "ngoai_danh_muc"}:
        return []
    metadata = (
        {tc.tieu_chi_id: tc for tc in line.dong_danh_muc.tieu_chi}
        if line.dong_danh_muc is not None
        else {}
    )
    selected: dict[str, TieuChiTomTat] = {}

    def visit(node: NutKetQua) -> None:
        if node.ngoai_pham_vi:
            return
        tc = node.tieu_chi
        if (
            node.phep == "tieu_chi"
            and not node.con
            and tc is not None
            and node.trang_thai in {"can_duoc_si_xem", "khong_du_du_lieu"}
        ):
            full = metadata.get(tc.tieu_chi_id)
            if tc.loai in _TEXT_TYPES or (
                full is not None and full.nguon_bang_chung == "van_ban_tu_do"
            ):
                selected.setdefault(tc.tieu_chi_id, tc)
        for child in node.con:
            visit(child)

    if line.cay_ket_qua is not None:
        visit(line.cay_ket_qua)
    return list(selected.values())


def _output_schema() -> dict[str, Any]:
    """Lược đồ gửi LLM chỉ nhận trích dẫn và nhận định, không có kết luận chi trả."""
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["bang_chung"],
        "properties": {
            "bang_chung": {
                "type": "array",
                "maxItems": MAX_BANG_CHUNG_AI_MOI_DONG,
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["tieu_chi_id", "nhan_dinh", "ban_ghi_id", "trich_doan"],
                    "properties": {
                        "tieu_chi_id": {"type": "string", "minLength": 1, "maxLength": 120},
                        "nhan_dinh": {"type": "string", "enum": ["co_bang_chung", "khong_thay"]},
                        "ban_ghi_id": {"type": ["string", "null"], "maxLength": 120},
                        "trich_doan": {"type": ["string", "null"], "maxLength": 300},
                    },
                },
            }
        },
    }


class BhytEvidenceFinder:
    """Mỗi dòng một lần gọi, ngân sách theo lần gửi; trích dẫn được kiểm bằng mã."""

    def __init__(
        self,
        llm: LLMClient | None,
        *,
        settings: BhytAiSettings | None = None,
        case_settings: CaseContextSettings | None = None,
        model_name: str | None = None,
        prompt_path: Path = _PROMPT,
        call_timeout_seconds: float = _LLM_TIMEOUT_SECONDS,
    ) -> None:
        self.llm = llm
        self.settings = settings or BhytAiSettings()
        self.case_settings = case_settings or load_settings().case_context
        self.model_name = model_name
        self._prompt_path = prompt_path
        self._call_timeout = call_timeout_seconds
        self._executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="bhyt-evidence")
        # Lần gọi quá giờ vẫn chiếm chỗ đến khi kết thúc, không sinh thêm luồng vô hạn.
        self._slots = BoundedSemaphore(2)

    @property
    def enabled(self) -> bool:
        """Không có mô hình thì luôn trả trạng thái tắt."""
        return self.settings.bat and self.llm is not None

    def close(self) -> None:
        """Không chờ lại một lời gọi đã vượt hạn chót."""
        self._executor.shutdown(wait=False, cancel_futures=True)
        if isinstance(self.llm, ChatLLMClient):
            self.llm.client.close()

    def _prepare_records(
        self,
        ca: CaBenh,
        ids: RecordIdMap,
        warnings: list[str],
        session: DeidSession,
        deadline: float,
    ) -> dict[str, _SafeRecord]:
        _register_ids(ca.model_dump(), ids)
        raw: list[tuple[str, LoaiBanGhiAIBHYT, str]] = [
            *[(n.dien_bien_id, "dien_bien", n.noi_dung) for n in ca.dien_bien],
            *[
                (n.phieu_hoi_chan_id, "phieu_hoi_chan", n.ly_do + "\n" + n.ket_luan)
                for n in ca.phieu_hoi_chan
            ],
            *[(n.chan_doan_id, "chan_doan", n.noi_dung) for n in ca.chan_doan],
        ]
        records: dict[str, _SafeRecord] = {}
        seen_ids: set[str] = set()
        used = skipped = blocked = 0
        for real_id, kind, text in raw:
            if time.monotonic() >= deadline:
                raise TimeoutError
            temp_id = ids.tam(real_id)
            if temp_id in seen_ids:
                records.pop(temp_id, None)
                skipped += 1
                continue
            seen_ids.add(temp_id)
            if used + len(text) > self.case_settings.max_chars:
                skipped += 1
                continue
            if not text.strip():
                continue
            if _suspicious(text):
                blocked += 1
                continue
            try:
                safe = _sanitize_markers(session.scrub(text))
                safe = session.mask_known(ids.doi_van_ban_sang_tam(safe))
            except DeidError:
                skipped += 1
                continue
            if _suspicious(safe):
                blocked += 1
                continue
            if used + len(safe) > self.case_settings.max_chars:
                skipped += 1
                continue
            records[temp_id] = _SafeRecord(real_id=real_id, kind=kind, text=safe)
            used += len(safe)
        if blocked:
            warnings.append(f"Bỏ {blocked} bản ghi nghi chèn lệnh, không gửi mô hình.")
        if skipped:
            warnings.append(f"Bỏ {skipped} bản ghi do che định danh, mã trùng hoặc vượt ngữ cảnh.")
        return records

    def _safe_leaves(
        self,
        leaves: list[TieuChiTomTat],
        ids: RecordIdMap,
        session: DeidSession,
        warnings: list[str],
    ) -> list[TieuChiTomTat]:
        """Mô tả tiêu chí cũng qua phiên che và bộ lọc, không sửa mô hình bộ luật."""
        safe_leaves: list[TieuChiTomTat] = []
        for tc in leaves[:MAX_BANG_CHUNG_AI_MOI_DONG]:
            if _suspicious(tc.mo_ta):
                continue
            try:
                text = _sanitize_markers(session.scrub(tc.mo_ta))
                text = session.mask_known(ids.doi_van_ban_sang_tam(text))
            except DeidError:
                continue
            if not _suspicious(text):
                safe_leaves.append(tc.model_copy(update={"mo_ta": text}))
        if len(safe_leaves) != len(leaves):
            warnings.append("Bỏ mô tả tiêu chí không an toàn hoặc vượt trần ngữ cảnh.")
        return safe_leaves

    def _prepare(
        self,
        ca: CaBenh,
        rule_result: KetQuaBHYTCa,
        warnings: list[str],
        deadline: float,
    ) -> tuple[str, dict[str, _SafeRecord], list[tuple[KetQuaDongBHYT, list[TieuChiTomTat]]]]:
        """Chuẩn bị trong nhóm luồng hữu hạn, bao gồm tra định danh và đọc prompt."""
        _, template = load_prompt(self._prompt_path)
        targets = [(line, leaves) for line in rule_result.dong if (leaves := _select_leaves(line))]
        if not targets:
            return template, {}, []
        ids = RecordIdMap()
        session = _open_deid_session(ca, warnings)
        records = self._prepare_records(ca, ids, warnings, session, deadline)
        safe_targets: list[tuple[KetQuaDongBHYT, list[TieuChiTomTat]]] = []
        for line, leaves in targets:
            if time.monotonic() >= deadline:
                raise TimeoutError
            if safe_leaves := self._safe_leaves(leaves, ids, session, warnings):
                safe_targets.append((line, safe_leaves))
        return template, records, safe_targets

    def _messages(
        self, template: str, leaves: list[TieuChiTomTat], records: dict[str, _SafeRecord]
    ) -> list[ChatMessage]:
        data = {
            "tieu_chi": [{"tieu_chi_id": tc.tieu_chi_id, "mo_ta": tc.mo_ta} for tc in leaves],
            "ban_ghi": [
                {"ban_ghi_id": code, "loai_ban_ghi": record.kind, "van_ban": record.text}
                for code, record in records.items()
            ],
        }
        return [
            ChatMessage(role="system", content=template),
            ChatMessage(
                role="user",
                content="<<<DU_LIEU_BENH_AN\n"
                + json.dumps(data, ensure_ascii=False)
                + "\nDU_LIEU_BENH_AN>>>",
            ),
        ]

    def _complete_once(
        self,
        messages: list[ChatMessage],
        deadline: float,
        budget: DailyBudget,
        calls: list[int],
    ) -> dict:
        """Một yêu cầu HTTP, không thử lại ngầm, không ghi prompt/đầu ra vào tracer."""
        assert self.llm is not None
        schema = _output_schema()
        trace_token = vet_hien_tai.set(None)
        deadline_token = han_chot_llm.set(deadline)
        try:
            llm = self.llm
            if not isinstance(llm, ChatLLMClient):
                if time.monotonic() >= deadline:
                    raise TimeoutError
                if not budget.take():
                    raise _BudgetExhausted
                calls[0] += 1
                return llm.complete_json(messages, schema)

            # Tái sử dụng cấu hình, HTTP client và bộ chọn khoá; cố ý không thử lại.
            number, key = llm.router.chon(
                cho_toi_da_giay=llm.cho_khoa_toi_da_giay, han_chot=deadline
            )
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError
            payload = {
                "model": llm.model,
                "temperature": llm.temperature,
                "max_tokens": llm.max_tokens,
                "top_p": llm.top_p,
                "response_format": {"type": "json_object"},
                "messages": [
                    {
                        "role": "system",
                        "content": messages[0].content
                        + "\nChỉ trả JSON đúng lược đồ:\n"
                        + json.dumps(schema, ensure_ascii=False),
                    },
                    {"role": "user", "content": messages[1].content},
                ],
            }
            if llm.reasoning is not None:
                payload.update(llm.reasoning)
            if not budget.take():
                raise _BudgetExhausted
            calls[0] += 1
            response = llm.client.post(
                llm.url,
                json=payload,
                headers={"Authorization": f"Bearer {key}"},
                timeout=min(self._call_timeout, remaining),
            )
            llm.router.bao_ket_qua(number, response.status_code, None)
            if not response.is_success:
                raise ProviderError("loi_llm_bhyt", retryable=False)
            data = response.json()
            choice = data["choices"][0]
            if choice.get("finish_reason") == "length":
                raise ProviderError("het_han_muc_token", retryable=False)
            result = json.loads(choice["message"]["content"])
            if not isinstance(result, dict):
                raise ValueError("JSON không phải đối tượng")
            return result
        finally:
            han_chot_llm.reset(deadline_token)
            vet_hien_tai.reset(trace_token)

    def _submit(
        self,
        fn: Callable[[], _T],
    ) -> Future[_T]:
        if not self._slots.acquire(blocking=False):
            raise TimeoutError
        try:
            future = self._executor.submit(fn)
        except Exception:
            self._slots.release()
            raise
        future.add_done_callback(lambda _: self._slots.release())
        return future

    def _verify(
        self, raw: object, leaves: list[TieuChiTomTat], records: dict[str, _SafeRecord]
    ) -> tuple[list[BangChungAIBHYT], int]:
        """Kiểm toàn bộ chuỗi trả về trước khi kiểm trần; tuyệt đối không cắt trích đoạn."""
        if not isinstance(raw, dict) or set(raw) != {"bang_chung"}:
            raise ValueError("Sai JSON bằng chứng")
        items = raw["bang_chung"]
        if not isinstance(items, list) or len(items) > MAX_BANG_CHUNG_AI_MOI_DONG:
            raise ValueError("Sai danh sách bằng chứng")
        allowed = {tc.tieu_chi_id for tc in leaves}
        kept: list[BangChungAIBHYT] = []
        discarded = 0
        seen: set[tuple[str, str | None, str | None]] = set()
        for item in items:
            try:
                if not isinstance(item, dict) or set(item) != {
                    "tieu_chi_id",
                    "nhan_dinh",
                    "ban_ghi_id",
                    "trich_doan",
                }:
                    raise ValueError
                tc_id, record_id, quote = (
                    item["tieu_chi_id"],
                    item["ban_ghi_id"],
                    item["trich_doan"],
                )
                if not isinstance(tc_id, str) or tc_id not in allowed:
                    raise ValueError
                if item["nhan_dinh"] == "khong_thay":
                    if record_id is not None or quote is not None:
                        raise ValueError
                    evidence = BangChungAIBHYT(
                        tieu_chi_id=tc_id, nhan_dinh="khong_thay", nhan=_NOT_FOUND_LABEL
                    )
                else:
                    if item["nhan_dinh"] != "co_bang_chung" or not isinstance(record_id, str):
                        raise ValueError
                    record = records.get(record_id)
                    if record is None or not isinstance(quote, str):
                        raise ValueError
                    normalized = _normalize(quote)
                    if not normalized or normalized not in _normalize(record.text):
                        raise ValueError
                    if len(quote) > 300:
                        raise ValueError
                    evidence = BangChungAIBHYT(
                        tieu_chi_id=tc_id,
                        nhan_dinh="co_bang_chung",
                        ban_ghi_id=record.real_id,
                        loai_ban_ghi=record.kind,
                        trich_doan=normalized,
                        nhan=_FOUND_LABEL,
                    )
                fingerprint = (tc_id, evidence.ban_ghi_id, evidence.trich_doan)
                if fingerprint in seen:
                    raise ValueError
                seen.add(fingerprint)
                kept.append(evidence)
            except (ValueError, ValidationError):
                discarded += 1
        return kept, discarded

    def _run_line(
        self,
        template: str,
        leaves: list[TieuChiTomTat],
        records: dict[str, _SafeRecord],
        deadline: float,
        budget: DailyBudget,
        calls: list[int],
    ) -> tuple[list[BangChungAIBHYT], int]:
        """Bọc cả dựng prompt và kiểm trích dẫn trong cùng hạn chót của lần gọi."""
        messages = self._messages(template, leaves, records)
        raw = self._complete_once(messages, deadline, budget, calls)
        return self._verify(raw, leaves, records)

    def run(self, ca: CaBenh, rule_result: KetQuaBHYTCa, daily_budget: DailyBudget) -> KetQuaBHYTAI:
        """Tìm cho lá đã chấm, giữ kết quả từng dòng nếu một dòng khác gặp lỗi."""
        started = time.monotonic()
        if not self.enabled:
            return KetQuaBHYTAI(ca_id=ca.ca_id, trang_thai="tat")
        deadline = started + self.settings.thoi_gian_toi_da_giay
        warnings: list[str] = []
        rows: list[DongBHYTAI] = []
        calls = [0]
        succeeded = discarded = 0
        failed = False
        try:
            prepared = self._submit(partial(self._prepare, ca, rule_result, warnings, deadline))
            template, records, targets = prepared.result(
                timeout=max(0, deadline - time.monotonic())
            )
            if targets and not records:
                warnings.append("Thiếu văn bản tự do an toàn để tìm bằng chứng.")
            for index, (line, leaves) in enumerate(targets if records else []):
                if calls[0] >= self.settings.toi_da_lan_goi:
                    warnings.append(f"Bỏ {len(targets) - index} dòng do đạt trần gọi mô hình.")
                    break
                if time.monotonic() >= deadline:
                    failed = True
                    warnings.append("Hết tổng thời gian tìm bằng chứng; giữ phần đã có.")
                    break
                row = DongBHYTAI(chi_tiet_y_lenh_id=line.chi_tiet_y_lenh_id, nhom=line.nhom)
                call_deadline = min(deadline, time.monotonic() + self._call_timeout)
                try:
                    future = self._submit(
                        partial(
                            self._run_line,
                            template,
                            leaves,
                            records,
                            call_deadline,
                            daily_budget,
                            calls,
                        )
                    )
                    row.bang_chung_ai, dropped = future.result(
                        timeout=max(0, call_deadline - time.monotonic())
                    )
                    discarded += dropped
                    if dropped:
                        warnings.append(f"Bỏ {dropped} trích dẫn không hợp lệ ở dòng {index + 1}.")
                    succeeded += 1
                except _BudgetExhausted:
                    warnings.append("Hết ngân sách LLM trong ngày; giữ phần bằng chứng đã có.")
                    break
                except TimeoutError:
                    failed = True
                    warnings.append("Quá thời gian chờ mô hình; giữ phần bằng chứng đã có.")
                    rows.append(row)
                    break
                except Exception:
                    failed = True
                    warnings.append(f"LLM hoặc JSON lỗi ở dòng {index + 1}; không có bằng chứng.")
                rows.append(row)
        except TimeoutError:
            failed = True
            warnings.append("Hết tổng thời gian chuẩn bị dữ liệu BHYT AI; không gọi thêm mô hình.")
        except IdentifierLookupError:
            failed = True
            warnings.append(
                "Không lấy được định danh của ca để che; không gửi văn bản tới mô hình."
            )
        except Exception:
            failed = True
            warnings.append("Không chuẩn bị được dữ liệu tìm bằng chứng BHYT AI.")
        status = "loi" if failed and not succeeded else "xong"
        if status == "loi":
            rows = []
        _LOGGER.info(
            "bhyt_ai so_lan_goi=%d so_bang_chung=%d so_bi_bo=%d",
            calls[0],
            sum(len(row.bang_chung_ai) for row in rows),
            discarded,
        )
        return KetQuaBHYTAI(
            ca_id=ca.ca_id,
            trang_thai=status,
            dong=rows,
            so_lan_goi_llm=calls[0],
            canh_bao=warnings,
            mo_hinh=self.model_name,
            thoi_gian_ms=int((time.monotonic() - started) * 1000),
        )
