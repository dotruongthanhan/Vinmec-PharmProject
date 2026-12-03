"""Chuẩn hoá văn bản đường dùng của dòng y lệnh về nhóm đường dùng danh mục BHYT."""

from __future__ import annotations

from app.bhyt.models import NhomDuongDungBHYT
from app.kb.names import normalize_key

_HO_HAP_PHRASES: tuple[str, ...] = (
    "xit mui hong",
    "xit hong",
    "khi dung",
    "phun mu",
    "duong ho hap",
    "duong tho",
    "ho hap",
    "inhalation",
)
_HO_HAP_TOKENS: frozenset[str] = frozenset({"hit", "inh"})

_NHO_MAT_TAI_MUI_PHRASES: tuple[str, ...] = (
    "nho mat",
    "tra mat",
    "nho tai",
    "nho mui",
    "xit mui",
    "rua mat",
    "rua mui",
)

_TIEM_PHRASES: tuple[str, ...] = (
    "truyen tinh mach",
    "tinh mach",
    "duoi da",
    "trong da",
    "tiem bap",
    "tuy song",
    "noi khop",
    "noi nhan",
)
_TIEM_TOKENS: frozenset[str] = frozenset(
    {"tiem", "truyen", "bap", "iv", "im", "sc", "sq", "tm", "tb", "tdd", "ivp", "ivgtt"}
)

_UONG_PHRASES: tuple[str, ...] = (
    "duoi luoi",
    "ong thong",
    "qua sonde",
)
_UONG_TOKENS: frozenset[str] = frozenset(
    {"uong", "ngam", "nhai", "po", "oral", "sonde", "sublingual"}
)

_DUNG_NGOAI_PHRASES: tuple[str, ...] = (
    "ngoai da",
    "dung ngoai",
    "mieng dan",
    "dan da",
    "dan tham thau",
    "rua ngoai",
)
_DUNG_NGOAI_TOKENS: frozenset[str] = frozenset({"boi", "xoa", "dap", "topical"})

_DAT_PHRASES: tuple[str, ...] = (
    "truc trang",
    "am dao",
    "hau mon",
)
_DAT_TOKENS: frozenset[str] = frozenset({"dat", "thut"})


def _has_phrase(key: str, phrases: tuple[str, ...]) -> bool:
    padded = f" {key} "
    return any(f" {phrase} " in padded for phrase in phrases)


def nhom_duong_dung(van_ban: str | None) -> NhomDuongDungBHYT | None:
    """Đưa chuỗi đường dùng về một trong 7 nhóm của danh mục BHYT; không khớp trả None."""
    if not van_ban:
        return None
    key = normalize_key(van_ban)
    if not key:
        return None
    tokens = set(key.split())

    if "cay" in tokens and _has_phrase(key, ("duoi da",)):
        return "khac"

    if _has_phrase(key, _HO_HAP_PHRASES) or bool(tokens & _HO_HAP_TOKENS):
        return "ho_hap"

    if _has_phrase(key, _NHO_MAT_TAI_MUI_PHRASES):
        return "nho_mat_tai_mui"

    if _has_phrase(key, _TIEM_PHRASES) or bool(tokens & _TIEM_TOKENS):
        return "tiem"

    if _has_phrase(key, _UONG_PHRASES) or bool(tokens & _UONG_TOKENS):
        return "uong"

    if (
        _has_phrase(key, _DUNG_NGOAI_PHRASES)
        or bool(tokens & _DUNG_NGOAI_TOKENS)
        or ("dan" in tokens and ("da" in tokens or len(tokens) == 1))
    ):
        return "dung_ngoai"

    if _has_phrase(key, _DAT_PHRASES) or bool(tokens & _DAT_TOKENS):
        return "dat"

    if "xit" in tokens:
        return "ho_hap"

    if "khac" in tokens:
        return "khac"

    return None
