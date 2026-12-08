"""Máy khách gọi API chat trả về đối tượng JSON theo lược đồ."""

import json
import re
import time
from collections.abc import Callable
from threading import Lock

import httpx

from app.core.errors import ProviderError
from app.core.types import ChatMessage
from app.providers.http import post_chat_json
from app.providers.key_router import KeyRouter
from app.tracing import (
    chuan_bi_thong_tin_prompt,
    ma_loi_nha_cung_cap_an_toan,
    phien_ban_prompt_hien_tai,
    span,
    trich_usage,
    vet_hien_tai,
)

_SCHEMA_NAME_RE = re.compile(r"[^a-zA-Z0-9_-]+")


def _safe_schema_name(schema: dict) -> str:
    """Chuẩn hoá tên lược đồ hợp lệ với OpenAI/Gemini response_format."""
    raw = str(schema.get("title") or "ket_qua").strip()
    cleaned = _SCHEMA_NAME_RE.sub("_", raw).strip("_")
    return (cleaned or "ket_qua")[:64]


def _is_strict_json_schema(schema: object) -> bool:
    """Chỉ bật response_format json_schema cho lược đồ object đóng hoàn toàn."""
    if not isinstance(schema, dict) or schema.get("type") != "object":
        return False

    def _walk(node: object) -> bool:
        if isinstance(node, list):
            return all(_walk(item) for item in node)
        if not isinstance(node, dict):
            return True
        if node.get("type") == "object":
            props = node.get("properties")
            if node.get("additionalProperties") is not False:
                return False
            if not isinstance(props, dict) or not props:
                return False
        for key, value in node.items():
            if key == "enum":
                continue
            if not _walk(value):
                return False
        return True

    return _walk(schema)


class ChatLLMClient:
    """Cài đặt giao diện LLMClient cho API chat completions."""

    _tu_ghi_vet: bool = True

    def __init__(
        self,
        model: str,
        url: str,
        keys: list[str],
        client: httpx.Client,
        max_tokens: int,
        max_tokens_retry: int,
        temperature: float = 0.0,
        top_p: float = 1.0,
        max_attempts: int = 3,
        sleep: Callable[[float], None] = time.sleep,
        reasoning: dict[str, str] | None = None,
        cho_khoa_toi_da_giay: float = 0,
    ) -> None:
        if max_attempts <= 0:
            raise ValueError("max_attempts phải > 0")
        self.model = model
        self.url = url
        # CHỈ DÙNG CHO DEV: xoay nhiều khoá miễn phí. Triển khai thật: xoá module này, dùng một khoá trả phí (khoa_env một phần tử).  # noqa: E501
        self.router = KeyRouter(keys, sleep=sleep)
        self.cho_khoa_toi_da_giay = cho_khoa_toi_da_giay
        self.client = client
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.max_tokens_retry = max_tokens_retry
        self.reasoning = dict(reasoning) if reasoning is not None else None
        self.top_p = top_p
        self.max_attempts = max_attempts
        self.sleep = sleep
        self.last_usage: dict | None = None
        self.last_finish_reason: str | None = None
        self.last_retries: int = 0
        self._schema_lock = Lock()
        self._json_schema_unsupported = False

    def complete_json(self, messages: list[ChatMessage], schema: dict) -> dict:
        """Nối lược đồ vào tin nhắn hệ thống, gọi API và đọc JSON đối tượng."""
        self.last_usage = None
        self.last_finish_reason = None
        self.last_retries = 0
        schema_block = (
            "Chỉ trả về một đối tượng JSON đúng lược đồ sau.\n"
            f"{json.dumps(schema, ensure_ascii=False)}"
        )
        payload_messages: list[dict[str, str]] = []
        appended = False
        for msg in messages:
            if msg.role == "system" and not appended:
                sep = "\n\n" if msg.content else ""
                payload_messages.append(
                    {"role": msg.role, "content": f"{msg.content}{sep}{schema_block}"}
                )
                appended = True
            else:
                payload_messages.append({"role": msg.role, "content": msg.content})
        if not appended:
            payload_messages.insert(0, {"role": "system", "content": schema_block})

        with self._schema_lock:
            can_use_json_schema = not self._json_schema_unsupported
        use_json_schema = can_use_json_schema and _is_strict_json_schema(schema)
        response_format: dict[str, object] = (
            {
                "type": "json_schema",
                "json_schema": {
                    "name": _safe_schema_name(schema),
                    "strict": True,
                    "schema": schema,
                },
            }
            if use_json_schema
            else {"type": "json_object"}
        )

        payload = {
            "model": self.model,
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
            "top_p": self.top_p,
            "response_format": response_format,
            "messages": payload_messages,
        }
        if self.reasoning is not None:
            payload.update(self.reasoning)

        retry_counter = [0]
        usages: list[dict[str, int]] = []
        key_attempts: list[int] = []
        vet = vet_hien_tai.get()
        if vet is None:
            return self._execute_with_retry(payload, retry_counter, usages, key_attempts)

        char_count, prompt_hash, prompt_payload = chuan_bi_thong_tin_prompt(messages)
        prompt_version = phien_ban_prompt_hien_tai.get()
        init_attrs: dict[str, object] = {
            "mo_hinh": self.model,
            "so_ky_tu_prompt": char_count,
            "bam_prompt": prompt_hash,
        }
        if prompt_version:
            init_attrs["phien_ban_prompt"] = prompt_version
        vet.cap_nhat_phien_ban(mo_hinh=self.model, prompt=prompt_version or "")

        with span("llm", self.model, **init_attrs) as llm_span:
            if vet.muc_noi_dung != "sieu_du_lieu":
                llm_span.dat_noi_dung({"prompt": prompt_payload})
            error_code: str | None = None
            try:
                parsed = self._execute_with_retry(payload, retry_counter, usages, key_attempts)
            except Exception as exc:
                error_code = ma_loi_nha_cung_cap_an_toan(exc)
                raise
            finally:
                total_in = sum(item["token_vao"] for item in usages)
                total_out = sum(item["token_ra"] for item in usages)
                total_reasoning = sum(item.get("token_suy_luan", 0) for item in usages)
                total_cache = sum(item.get("token_cache_trung", 0) for item in usages)
                total_tokens = sum(item["tong_token"] for item in usages) or (total_in + total_out)
                cost = vet.cong_token(total_in, total_out, mo_hinh=self.model)
                self.last_retries = retry_counter[0]
                attrs: dict[str, object] = {
                    "token_vao": total_in,
                    "token_ra": total_out,
                    "tong_token": total_tokens,
                    "chi_phi_uoc_tinh": cost,
                    "so_lan_thu_lai": retry_counter[0],
                    "ly_do_ket_thuc": self.last_finish_reason or "loi",
                    "so_khoa_da_thu": len(set(key_attempts)),
                }
                if key_attempts:
                    attrs["khoa_so"] = key_attempts[-1]
                if total_reasoning > 0:
                    attrs["token_suy_luan"] = total_reasoning
                if total_cache > 0:
                    attrs["token_cache_trung"] = total_cache
                if error_code is not None:
                    attrs["ma_loi"] = error_code
                llm_span.dat_thuoc_tinh(**attrs)

            if vet.muc_noi_dung != "sieu_du_lieu":
                llm_span.dat_noi_dung(
                    {"phan_hoi": json.dumps(parsed, ensure_ascii=False, default=str)}
                )
            return parsed

    def _execute_with_retry(
        self,
        payload: dict,
        retry_counter: list[int],
        usages: list[dict[str, int]],
        key_attempts: list[int],
    ) -> dict:
        """Gọi API, hạ về json_object nếu từ chối json_schema và thử lại khi cắt độ dài."""
        try:
            return self._request_json(
                payload, retry_counter=retry_counter, usages=usages, key_attempts=key_attempts
            )
        except ProviderError as exc:
            err_code = str(exc)
            resp_fmt = payload.get("response_format")
            using_json_schema = isinstance(resp_fmt, dict) and resp_fmt.get("type") == "json_schema"
            if using_json_schema and err_code in ("HTTP 400", "HTTP 422"):
                payload["response_format"] = {"type": "json_object"}
                try:
                    result = self._execute_with_retry(payload, retry_counter, usages, key_attempts)
                except ProviderError as retry_exc:
                    retry_code = str(retry_exc)
                    if retry_code in ("HTTP 400", "HTTP 422"):
                        # Lỗi do khoá hoặc nội dung yêu cầu, không phải do json_schema.
                        raise exc from None
                    if retry_code in ("het_han_muc_token", "dau_ra_khong_hop_le"):
                        self._danh_dau_khong_ho_tro_json_schema()
                    raise
                self._danh_dau_khong_ho_tro_json_schema()
                return result
            if err_code != "het_han_muc_token":
                self.last_retries = retry_counter[0]
                raise
        payload["max_tokens"] = self.max_tokens_retry
        try:
            return self._request_json(
                payload, retry_counter=retry_counter, usages=usages, key_attempts=key_attempts
            )
        finally:
            self.last_retries = retry_counter[0]

    def _danh_dau_khong_ho_tro_json_schema(self) -> None:
        """Nhớ rằng nhà cung cấp nhận json_object nhưng từ chối json_schema."""
        with self._schema_lock:
            self._json_schema_unsupported = True

    def _request_json(
        self,
        payload: dict,
        *,
        retry_counter: list[int] | None = None,
        usages: list[dict[str, int]] | None = None,
        key_attempts: list[int] | None = None,
    ) -> dict:
        """Gọi API, lưu số đo và phân biệt phản hồi bị cắt với JSON sai."""

        def record_attempt(number: int) -> None:
            if key_attempts is not None:
                if key_attempts and retry_counter is not None:
                    retry_counter[0] += 1
                key_attempts.append(number)

        data = post_chat_json(
            self.client,
            self.url,
            payload,
            self.router,
            record_attempt,
            cho_toi_da_giay=self.cho_khoa_toi_da_giay,
        )

        usage = data.get("usage")
        self.last_usage = usage if isinstance(usage, dict) else None
        if usages is not None and isinstance(usage, dict):
            usages.append(trich_usage(usage))

        choices = data.get("choices")
        if not isinstance(choices, list) or not choices:
            raise ProviderError("dau_ra_khong_hop_le", retryable=False)
        choice = choices[0]
        if not isinstance(choice, dict):
            raise ProviderError("dau_ra_khong_hop_le", retryable=False)
        raw_finish = choice.get("finish_reason")
        self.last_finish_reason = str(raw_finish) if raw_finish is not None else None
        if raw_finish == "length":
            raise ProviderError("het_han_muc_token", retryable=False)

        message = choice.get("message")
        if not isinstance(message, dict):
            raise ProviderError("dau_ra_khong_hop_le", retryable=False)
        content = message.get("content")
        if not isinstance(content, str):
            raise ProviderError("dau_ra_khong_hop_le", retryable=False)

        try:
            parsed = json.loads(content.strip())
        except ValueError:
            raise ProviderError("dau_ra_khong_hop_le", retryable=False) from None
        if not isinstance(parsed, dict):
            raise ProviderError("dau_ra_khong_hop_le", retryable=False)
        return parsed
