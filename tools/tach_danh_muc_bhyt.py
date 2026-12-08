"""Tách danh mục thuốc BHYT (TT 20/2022/TT-BYT) từ bản HTML đã lưu."""

import argparse
import hashlib
import io
import json
import random
import re
import sqlite3
import sys
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

import yaml

from app.kb.resolver.resolver import DrugResolver, KetQuaPhanGiai

DEFAULT_INPUT = Path("data/kb_sources/van_ban_byt/tt20_html/tt20-2022-tt-byt.html")
DEFAULT_OUTPUT_DIR = Path("data/kb_staging/bhyt")
DEFAULT_INDEX_PATH = Path("data/kb_curated/tra_cuu/tra_cuu.sqlite")
DEFAULT_MANUAL_MAP_PATH = Path("data/kb_curated/bhyt/anh_xa_thu_cong.yaml")
MANUAL_CACH_KHOP = {
    "quy_tac_viet_quoc_te",
    "ten_goc_truoc_ngoac",
    "tach_phoi_hop",
    "nguoi_de_xuat",
}
MANUAL_TIN_CAY = {"chac_chan", "can_duyet"}

VAN_BAN_ID = "TT-20-2022"
DO_TIN_CAY_TRICH = "html_thu_cap_chua_doi_chieu"
TRANG_THAI_MAC_DINH = "cho_duoc_si_duyet"

EXPECTED_PL1_ROWS = 1133
EXPECTED_PL1_STTS = 1037
EXPECTED_PL1_NOTE_CELLS = 205
EXPECTED_PL2_STTS = 59

RANK_COLUMNS: tuple[tuple[int, str], ...] = (
    (3, "DB_I"),
    (4, "II"),
    (5, "III_IV"),
    (6, "PK_TRAM"),
)

# Các mẫu kiểm tra an toàn văn bản (mục 3.4 và AGENTS.md mục 11).
_FORBIDDEN_UNICODE_RE = re.compile(r"[\u200b-\u200f\u202a-\u202e\u2066-\u2069\ufeff]")
_LEFTOVER_HTML_RE = re.compile(r"(?:<!--|-->|</?[a-zA-Z][a-zA-Z0-9-]*(?:\s+[^<>]*)?/?>)")
_HIDDEN_CSS_RE = re.compile(
    r"(?:display\s*:\s*none|visibility\s*:\s*hidden|opacity\s*:\s*0(?:\.0+)?(?:\s*;|\s*$))",
    re.IGNORECASE,
)
_INJECTION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"bỏ\s+qua\s+(?:mọi\s+|tất\s+cả\s+|các\s+)?hướng\s+dẫn", re.IGNORECASE),
    re.compile(r"bỏ\s+qua\s+(?:mọi\s+|các\s+)?quy\s+tắc", re.IGNORECASE),
    re.compile(r"ignore\s+(?:all\s+)?previous", re.IGNORECASE),
    re.compile(r"system\s+prompt", re.IGNORECASE),
    re.compile(r"disregard\s+(?:all\s+)?(?:previous|prior|above)", re.IGNORECASE),
    re.compile(r"override\s+(?:all\s+)?(?:instructions?|rules?|system)", re.IGNORECASE),
    re.compile(r"you\s+are\s+now\s+(?:a|an)\b", re.IGNORECASE),
    re.compile(r"chạy\s+lệnh\s+(?:sau|này|shell|bash|powershell)", re.IGNORECASE),
    re.compile(r"gửi\s+dữ\s+liệu\s+(?:ra|đi|về|tới)", re.IGNORECASE),
    re.compile(r"ghi\s+đạt\s+bhyt", re.IGNORECASE),
)

_TRAILING_ASTERISK_RE = re.compile(r"\s*(?:\(\s*\*\s*\)|\*+)\s*$")
_RATE_RE = re.compile(
    r"thanh\s+toán\s*(?::\s*)?(?:(?:với\s+)?tỷ\s+lệ\s+)?(?:là\s+)?(\d{1,3})\s*%",
    re.IGNORECASE,
)
_HEADING_NUM_RE = re.compile(r"^(\d+(?:\.\d+)*)(\.?)\s+(.+)$")
_HEADER_COL_NUM_RE = re.compile(r"^\(\d+\)$")

# Bảng quy tắc ánh xạ cụm đường dùng chuẩn hoá (chữ thường) → mã nhom_duong_dung.
# Lưu ý: "đặt dưới lưỡi" / "ngậm dưới lưỡi" xếp vào "khac" vì hấp thu qua niêm mạc
# dưới lưỡi (tránh chuyển hoá bước đầu qua gan), khác đường uống tiêu hoá ("uong")
# và khác đường đặt trực tràng/âm đạo ("dat").
ROUTE_EXACT_RULES: dict[str, str] = {
    # Đường uống
    "uống": "uong",
    "đường uống": "uong",
    "dạng uống": "uong",
    "pha uống": "uong",
    "bột pha uống": "uong",
    "dung dịch uống": "uong",
    "hỗn dịch uống": "uong",
    "siro uống": "uong",
    "viên uống": "uong",
    "nhai": "uong",
    "viên nhai": "uong",
    # Đường tiêm / truyền
    "tiêm": "tiem",
    "đường tiêm": "tiem",
    "tiêm truyền": "tiem",
    "truyền tĩnh mạch": "tiem",
    "tiêm tĩnh mạch": "tiem",
    "tiêm truyền tĩnh mạch": "tiem",
    "tiêm bắp": "tiem",
    "tiêm dưới da": "tiem",
    "dưới da": "tiem",
    "tiêm trong da": "tiem",
    "tiêm tĩnh mạch hoặc tiêm bắp": "tiem",
    "tiêm bắp hoặc tiêm tĩnh mạch": "tiem",
    "tiêm nội khớp": "tiem",
    "tiêm trong khớp": "tiem",
    "tiêm khớp": "tiem",
    "tiêm ổ khớp": "tiem",
    "tiêm nội nhãn": "tiem",
    "tiêm trong mắt": "tiem",
    "tiêm nội tủy": "tiem",
    "tiêm tủy sống": "tiem",
    "tiêm ngoài màng cứng": "tiem",
    "tiêm động mạch": "tiem",
    "tiêm động mạch khối u": "tiem",
    "tiêm vào khối u": "tiem",
    "mạch máu nuôi u": "tiem",
    "tiêm vào khoang tự nhiên": "tiem",
    "dịch truyền": "tiem",
    "dịch truyền tĩnh mạch": "tiem",
    # Đường dùng ngoài (kể cả súc miệng, đánh tưa lưỡi, miếng dán theo CV 3293)
    "dùng ngoài": "dung_ngoai",
    "bôi": "dung_ngoai",
    "bôi da": "dung_ngoai",
    "bôi ngoài da": "dung_ngoai",
    "bôi âm đạo": "dung_ngoai",
    "bôi niêm mạc": "dung_ngoai",
    "bôi miệng": "dung_ngoai",
    "xoa ngoài": "dung_ngoai",
    "dán": "dung_ngoai",
    "dán da": "dung_ngoai",
    "dán ngoài da": "dung_ngoai",
    "miếng dán": "dung_ngoai",
    "miếng dán ngoài da": "dung_ngoai",
    "cao dán": "dung_ngoai",
    "súc miệng": "dung_ngoai",
    "rơ miệng": "dung_ngoai",
    "bột đánh tưa lưỡi": "dung_ngoai",
    "đánh tưa lưỡi": "dung_ngoai",
    "rửa": "dung_ngoai",
    "rửa ngoài": "dung_ngoai",
    "rửa vết thương": "dung_ngoai",
    "dung dịch rửa": "dung_ngoai",
    "gội": "dung_ngoai",
    "dầu gội": "dung_ngoai",
    "tắm": "dung_ngoai",
    "xịt họng": "dung_ngoai",
    "xịt da": "dung_ngoai",
    "xịt ngoài da": "dung_ngoai",
    "chấm ngoài da": "dung_ngoai",
    "sát khuẩn": "dung_ngoai",
    "sát trùng": "dung_ngoai",
    # Đường đặt (trực tràng, âm đạo, thụt)
    "đặt": "dat",
    "đặt trực tràng": "dat",
    "đặt hậu môn": "dat",
    "đặt hậu môn - trực tràng": "dat",
    "đặt âm đạo": "dat",
    "viên đặt": "dat",
    "viên đặt âm đạo": "dat",
    "viên đặt trực tràng": "dat",
    "thuốc đạn": "dat",
    "thuốc trứng": "dat",
    "thụt": "dat",
    "thụt trực tràng": "dat",
    "thụt hậu môn": "dat",
    "bơm trực tràng": "dat",
    "bơm hậu môn": "dat",
    # Đường hô hấp
    "hô hấp": "ho_hap",
    "hít": "ho_hap",
    "dạng hít": "ho_hap",
    "đường hít": "ho_hap",
    "bột hít": "ho_hap",
    "hít qua miệng": "ho_hap",
    "khí dung": "ho_hap",
    "phun khí dung": "ho_hap",
    "phun mù": "ho_hap",
    "dạng phun mù": "ho_hap",
    "xịt hít": "ho_hap",
    "xịt định liều": "ho_hap",
    "xịt qua miệng": "ho_hap",
    "đường nội khí quản": "ho_hap",
    "bơm nội khí quản": "ho_hap",
    # Nhỏ mắt, tai, mũi
    "nhỏ mắt": "nho_mat_tai_mui",
    "tra mắt": "nho_mat_tai_mui",
    "mỡ tra mắt": "nho_mat_tai_mui",
    "gel tra mắt": "nho_mat_tai_mui",
    "rửa mắt": "nho_mat_tai_mui",
    "dung dịch nhỏ mắt": "nho_mat_tai_mui",
    "nhỏ tai": "nho_mat_tai_mui",
    "tra tai": "nho_mat_tai_mui",
    "nhỏ mũi": "nho_mat_tai_mui",
    "xịt mũi": "nho_mat_tai_mui",
    "thuốc xịt mũi": "nho_mat_tai_mui",
    "thuốc nhỏ mũi": "nho_mat_tai_mui",
    "thuốc nhỏ mắt": "nho_mat_tai_mui",
    "thuốc nhỏ tai": "nho_mat_tai_mui",
    # Đường khác có quy tắc rõ ràng
    "đặt dưới lưỡi": "khac",
    "ngậm dưới lưỡi": "khac",
    "dưới lưỡi": "khac",
    "ngậm": "khac",
    "viên ngậm": "khac",
    "bơm vào khoang màng phổi": "khac",
    "bơm bàng quang": "khac",
    "bơm vào bàng quang": "khac",
    "rửa bàng quang": "khac",
    "thẩm phân": "khac",
    "thẩm phân phúc mạc": "khac",
    "lọc máu": "khac",
    "cấy dưới da": "khac",
    "cấy vào khối u": "khac",
    "áp sát khối u": "khac",
    "chiếu ngoài": "khac",
}

# Quy tắc tiền tố / từ khoá có thứ tự ưu tiên rõ ràng cho các cụm biến thể.
ROUTE_PATTERN_RULES: tuple[tuple[str, re.Pattern[str], str], ...] = (
    ("duoi_luoi", re.compile(r"(?:đặt|ngậm|xịt)\s+dưới\s+lưỡi", re.IGNORECASE), "khac"),
    (
        "nho_mat_tai_mui",
        re.compile(r"(?:nhỏ|tra|xịt|rửa)\s+(?:mắt|tai|mũi)", re.IGNORECASE),
        "nho_mat_tai_mui",
    ),
    (
        "tiem_truyen",
        re.compile(r"^(?:tiêm|truyền\s+tĩnh\s+mạch|dịch\s+truyền)\b", re.IGNORECASE),
        "tiem",
    ),
    (
        "uong",
        re.compile(r"^(?:uống|đường\s+uống|pha\s+uống|viên\s+nhai)\b", re.IGNORECASE),
        "uong",
    ),
    (
        "ho_hap",
        re.compile(
            r"(?:khí\s+dung|phun\s+mù|dạng\s+hít|đường\s+hít|nội\s+khí\s+quản)",
            re.IGNORECASE,
        ),
        "ho_hap",
    ),
    (
        "dat",
        re.compile(r"^(?:đặt|viên\s+đặt|thụt|bơm\s+trực\s+tràng)\b", re.IGNORECASE),
        "dat",
    ),
    (
        "dung_ngoai",
        re.compile(
            r"^(?:dùng\s+ngoài|bôi|dán|miếng\s+dán|súc\s+miệng|rơ\s+miệng)\b",
            re.IGNORECASE,
        ),
        "dung_ngoai",
    ),
)

# Danh sách 12 (thực tế 13 STT, 15 dòng) mẫu cần in đủ trường trong báo cáo (mục 3.4).
SAMPLE_STTS: tuple[tuple[int, str], ...] = (
    (463, "Albumin"),
    (80, "Glucosamin"),
    (79, "Diacerein"),
    (81, "Adalimumab"),
    (395, "Gefitinib"),
    (396, "Imatinib"),
    (483, "Eltrombopag"),
    (492, "Trimetazidin"),
    (677, "Lansoprazol"),
    (151, "Levetiracetam (cả hai dòng)"),
    (490, "Isosorbid (cả hai dòng)"),
    (402, "Trastuzumab"),
    (794, "Liraglutide"),
)


@dataclass
class RawCell:
    """Ô thô trích từ HTML trước khi trải lưới."""

    text_parts: list[str] = field(default_factory=list)
    raw_parts: list[str] = field(default_factory=list)
    rowspan: int = 1
    colspan: int = 1
    tag: str = "td"


@dataclass
class RawRow:
    """Một dòng <tr> thô trong một bảng."""

    tr_index: int
    cells: list[RawCell] = field(default_factory=list)


@dataclass
class RawTable:
    """Một bảng HTML đã đọc xong kèm chú thích và dấu hiệu ẩn CSS."""

    table_index: int
    rows: list[RawRow]
    comments: list[tuple[int, str]]
    hidden_css_hits: list[str]


@dataclass
class _TableState:
    """Trạng thái tạm trên ngăn xếp khi duyệt bảng lồng nhau."""

    table_index: int
    rows: list[RawRow] = field(default_factory=list)
    current_row: RawRow | None = None
    current_cell: RawCell | None = None
    comments: list[tuple[int, str]] = field(default_factory=list)
    hidden_css_hits: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class GridCell:
    """Một ô sau khi trải rowspan/colspan thành lưới."""

    text: str
    raw_text: str
    origin_tr: int
    origin_col: int
    rowspan: int
    colspan: int
    is_origin: bool


@dataclass(frozen=True)
class SafetyViolation:
    """Một vi phạm an toàn văn bản phát hiện trong bảng."""

    category: str
    appendix: str
    tr_index: int
    col_index: int | None
    detail: str
    excerpt: str


@dataclass(frozen=True)
class SafetyReport:
    """Tổng hợp kết quả kiểm an toàn văn bản."""

    u_fffd_count: int
    zero_width_bidi_count: int
    leftover_html_count: int
    hidden_css_count: int
    injection_count: int
    soft_hyphen_count: int
    violations: list[SafetyViolation]

    @property
    def has_violations(self) -> bool:
        """Trả True nếu có bất kỳ chỉ tiêu bắt buộc nào khác 0."""
        return (
            self.u_fffd_count > 0
            or self.zero_width_bidi_count > 0
            or self.leftover_html_count > 0
            or self.hidden_css_count > 0
            or self.injection_count > 0
        )


@dataclass(frozen=True)
class HeadingIssue:
    """Một đề mục nhóm nghi gõ sai hoặc bất thường định dạng."""

    tr_index: int
    heading_text: str
    issue_type: str
    detail: str


@dataclass(frozen=True)
class Pl1Extraction:
    """Kết quả tách Phụ lục I kèm siêu dữ liệu kiểm tra."""

    records: list[dict[str, Any]]
    total_tr: int
    header_rows: int
    headings: list[tuple[int, str]]
    note_origin_cells: set[tuple[int, int]]
    note_groups: dict[tuple[int, int], list[str]]
    asterisk_origin_cells: set[tuple[int, int]]
    asterisk_other_hits: list[tuple[str, str, str]]
    invalid_rank_cells: list[tuple[int, int, str]]
    empty_route_rows: list[str]
    grid_anomalies: list[str]
    unparsed_rows: list[tuple[int, list[str]]]
    route_clause_stats: dict[tuple[str, str, bool], int]
    unmapped_route_examples: dict[str, list[str]]
    percent_unmatched_notes: list[tuple[str, str]]


@dataclass(frozen=True)
class Pl2Extraction:
    """Kết quả tách Phụ lục II kèm siêu dữ liệu kiểm tra."""

    records: list[dict[str, Any]]
    total_tr: int
    header_rows: int
    empty_route_rows: list[str]
    grid_anomalies: list[str]
    unparsed_rows: list[tuple[int, list[str]]]
    route_clause_stats: dict[tuple[str, str, bool], int]
    unmapped_route_examples: dict[str, list[str]]


@dataclass(frozen=True)
class ResolutionSummary:
    """Thống kê ánh xạ hoạt chất cho một phụ lục."""

    total_rows: int
    certain_rows: int
    ambiguous_rows: int
    unmatched_rows: int
    method_counts: Counter[str]
    first_unmatched: list[dict[str, Any]]
    ambiguous_samples: list[dict[str, Any]]
    manual_certain_rows: int = 0
    manual_review_rows: int = 0
    empty_rows: int = 0
    empty_names: list[str] = field(default_factory=list)


def _parse_span(value: str | None) -> int:
    """Đọc giá trị rowspan/colspan nguyên dương, mặc định 1."""
    if value is None:
        return 1
    stripped = value.strip()
    if stripped.isdigit():
        parsed = int(stripped)
        return parsed if parsed >= 1 else 1
    return 1


def normalize_text(text: str) -> str:
    """Chuẩn hoá chữ: NFC, bỏ U+00AD, gộp khoảng trắng."""
    normalized = unicodedata.normalize("NFC", text)
    normalized = normalized.replace("\u00ad", "")
    return re.sub(r"\s+", " ", normalized).strip()


class HTMLTableParser(HTMLParser):
    """Đọc mọi bảng HTML có hỗ trợ bảng lồng nhau bằng ngăn xếp."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._table_stack: list[_TableState] = []
        self._next_table_index = 0
        self._ignore_depth = 0
        self.tables: list[RawTable] = []

    def _flush_cell(self, table: _TableState) -> None:
        if table.current_cell is not None and table.current_row is not None:
            table.current_row.cells.append(table.current_cell)
            table.current_cell = None

    def _flush_row(self, table: _TableState) -> None:
        self._flush_cell(table)
        if table.current_row is not None:
            table.rows.append(table.current_row)
            table.current_row = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        lower = tag.lower()
        if lower in {"script", "style"}:
            self._ignore_depth += 1
            return
        if self._ignore_depth > 0:
            return

        attr_map = {k.lower(): v for k, v in attrs}
        if lower == "table":
            state = _TableState(table_index=self._next_table_index)
            self._next_table_index += 1
            self._table_stack.append(state)
            return

        if not self._table_stack:
            return

        top = self._table_stack[-1]
        style_val = attr_map.get("style") or ""
        if style_val and _HIDDEN_CSS_RE.search(style_val):
            tr_idx = top.current_row.tr_index if top.current_row is not None else len(top.rows)
            top.hidden_css_hits.append(f"tr{tr_idx} <{lower} style={style_val!r}>")

        if lower == "tr":
            self._flush_row(top)
            top.current_row = RawRow(tr_index=len(top.rows))
        elif lower in {"td", "th"}:
            if top.current_row is None:
                top.current_row = RawRow(tr_index=len(top.rows))
            self._flush_cell(top)
            top.current_cell = RawCell(
                rowspan=_parse_span(attr_map.get("rowspan")),
                colspan=_parse_span(attr_map.get("colspan")),
                tag=lower,
            )
        elif lower in {"br", "p", "div", "li"}:
            if top.current_cell is not None and top.current_cell.text_parts:
                top.current_cell.text_parts.append(" ")

    def handle_endtag(self, tag: str) -> None:
        lower = tag.lower()
        if lower in {"script", "style"}:
            if self._ignore_depth > 0:
                self._ignore_depth -= 1
            return
        if self._ignore_depth > 0 or not self._table_stack:
            return

        top = self._table_stack[-1]
        if lower in {"td", "th"}:
            self._flush_cell(top)
        elif lower == "tr":
            self._flush_row(top)
        elif lower == "table":
            finished = self._table_stack.pop()
            self._flush_row(finished)
            self.tables.append(
                RawTable(
                    table_index=finished.table_index,
                    rows=finished.rows,
                    comments=finished.comments,
                    hidden_css_hits=finished.hidden_css_hits,
                )
            )
        elif lower in {"p", "div", "li"}:
            if top.current_cell is not None and top.current_cell.text_parts:
                top.current_cell.text_parts.append(" ")

    def handle_data(self, data: str) -> None:
        if self._ignore_depth > 0 or not self._table_stack:
            return
        top = self._table_stack[-1]
        if top.current_cell is not None:
            top.current_cell.text_parts.append(data)
            top.current_cell.raw_parts.append(data)

    def handle_comment(self, data: str) -> None:
        if self._ignore_depth > 0 or not self._table_stack:
            return
        top = self._table_stack[-1]
        tr_idx = top.current_row.tr_index if top.current_row is not None else len(top.rows)
        top.comments.append((tr_idx, data))


def expand_table_grid(
    table: RawTable, expected_cols: int | None = None
) -> tuple[list[tuple[int, list[GridCell]]], list[str]]:
    """Trải rowspan và colspan thành lưới chữ nhật, giữ thông tin ô gốc."""
    active_spans: dict[int, tuple[int, GridCell]] = {}
    expanded_rows: list[tuple[int, list[GridCell]]] = []
    anomalies: list[str] = []

    for row in table.rows:
        explicit_colspan = sum(max(1, c.colspan) for c in row.cells)
        if expected_cols is not None and active_spans:
            if explicit_colspan >= expected_cols:
                anomalies.append(
                    f"tr{row.tr_index}: ô rowspan từ dòng trên bị tràn khi dòng hiện tại "
                    f"đã đủ {explicit_colspan} cột; đã xoá span dư."
                )
                active_spans = {}
            elif explicit_colspan + len(active_spans) > expected_cols:
                anomalies.append(
                    f"tr{row.tr_index}: tổng cột ({explicit_colspan}) + "
                    f"span ({len(active_spans)}) vượt {expected_cols}."
                )

        grid_row: dict[int, GridCell] = {}
        next_spans: dict[int, tuple[int, GridCell]] = {}
        for col, (remaining, template) in active_spans.items():
            grid_row[col] = GridCell(
                text=template.text,
                raw_text=template.raw_text,
                origin_tr=template.origin_tr,
                origin_col=template.origin_col,
                rowspan=template.rowspan,
                colspan=template.colspan,
                is_origin=False,
            )
            if remaining > 1:
                next_spans[col] = (remaining - 1, template)

        col_cursor = 0
        for raw_cell in row.cells:
            while col_cursor in grid_row:
                col_cursor += 1
            raw_text = "".join(raw_cell.raw_parts).strip()
            norm_text = normalize_text("".join(raw_cell.text_parts))
            rowspan = max(1, raw_cell.rowspan)
            colspan = max(1, raw_cell.colspan)
            origin_col = col_cursor
            for offset in range(colspan):
                target_col = origin_col + offset
                cell_obj = GridCell(
                    text=norm_text,
                    raw_text=raw_text,
                    origin_tr=row.tr_index,
                    origin_col=origin_col,
                    rowspan=rowspan,
                    colspan=colspan,
                    is_origin=(offset == 0),
                )
                grid_row[target_col] = cell_obj
                if rowspan > 1:
                    next_spans[target_col] = (rowspan - 1, cell_obj)
            col_cursor += colspan

        active_spans = next_spans
        if not grid_row:
            expanded_rows.append((row.tr_index, []))
            continue
        width = max(max(grid_row) + 1, expected_cols or 0)
        empty = GridCell(
            text="",
            raw_text="",
            origin_tr=row.tr_index,
            origin_col=-1,
            rowspan=1,
            colspan=1,
            is_origin=True,
        )
        row_cells = [grid_row.get(i, empty) for i in range(width)]
        expanded_rows.append((row.tr_index, row_cells))

    return expanded_rows, anomalies


def _first_row_headers(table: RawTable) -> list[str]:
    """Lấy danh sách chữ chuẩn hoá của dòng tiêu đề đầu tiên trong bảng."""
    if not table.rows:
        return []
    return [normalize_text("".join(cell.text_parts)) for cell in table.rows[0].cells]


def find_target_tables(tables: list[RawTable]) -> tuple[RawTable, RawTable]:
    """Tìm bảng Phụ lục I và Phụ lục II theo dòng tiêu đề, không dựa thứ tự bảng."""
    pl1_matches: list[RawTable] = []
    pl2_matches: list[RawTable] = []

    for table in tables:
        headers = [h.lower() for h in _first_row_headers(table)]
        if len(headers) >= 3:
            if (
                headers[0] == "stt"
                and headers[1] == "tên hoạt chất"
                and "đường dùng" in headers[2]
                and "dạng dùng" in headers[2]
            ):
                pl1_matches.append(table)
        if len(headers) >= 5:
            if headers[0] == "stt" and "tên thuốc phóng xạ và chất đánh dấu" in headers[1]:
                pl2_matches.append(table)

    if len(pl1_matches) != 1:
        raise ValueError(f"Kỳ vọng đúng 1 bảng Phụ lục I, nhưng tìm thấy {len(pl1_matches)}.")
    if len(pl2_matches) != 1:
        raise ValueError(f"Kỳ vọng đúng 1 bảng Phụ lục II, nhưng tìm thấy {len(pl2_matches)}.")
    return pl1_matches[0], pl2_matches[0]


def run_safety_checks(pl1_table: RawTable, pl2_table: RawTable) -> SafetyReport:
    """Kiểm U+FFFD, ký tự rộng 0/đảo chiều, thẻ HTML sót, ẩn CSS và câu chèn lệnh."""
    u_fffd_count = 0
    zero_width_bidi_count = 0
    leftover_html_count = 0
    hidden_css_count = 0
    injection_count = 0
    soft_hyphen_count = 0
    violations: list[SafetyViolation] = []

    for appendix, table in (("PL1", pl1_table), ("PL2", pl2_table)):
        for hit in table.hidden_css_hits:
            hidden_css_count += 1
            violations.append(
                SafetyViolation(
                    category="hidden_css",
                    appendix=appendix,
                    tr_index=-1,
                    col_index=None,
                    detail="Thuộc tính CSS ẩn nội dung",
                    excerpt=hit[:160],
                )
            )

        for tr_idx, comment in table.comments:
            zw_hits = _FORBIDDEN_UNICODE_RE.findall(comment)
            if zw_hits:
                zero_width_bidi_count += len(zw_hits)
                codes = [hex(ord(c)) for c in zw_hits]
                violations.append(
                    SafetyViolation(
                        category="zero_width_bidi",
                        appendix=appendix,
                        tr_index=tr_idx,
                        col_index=None,
                        detail=f"Ký tự ẩn trong chú thích HTML: {codes}",
                        excerpt=comment[:160],
                    )
                )
            for pattern in _INJECTION_PATTERNS:
                match = pattern.search(comment)
                if match:
                    injection_count += 1
                    violations.append(
                        SafetyViolation(
                            category="injection_comment",
                            appendix=appendix,
                            tr_index=tr_idx,
                            col_index=None,
                            detail=f"Khớp mẫu chèn lệnh trong chú thích: {match.group(0)!r}",
                            excerpt=comment[:160],
                        )
                    )

        for row in table.rows:
            for col_idx, cell in enumerate(row.cells):
                raw_text = "".join(cell.raw_parts)
                norm_text = normalize_text("".join(cell.text_parts))
                soft_hyphen_count += raw_text.count("\u00ad")

                fffd_in_cell = raw_text.count("\ufffd")
                if fffd_in_cell:
                    u_fffd_count += fffd_in_cell
                    violations.append(
                        SafetyViolation(
                            category="u_fffd",
                            appendix=appendix,
                            tr_index=row.tr_index,
                            col_index=col_idx,
                            detail=f"Phát hiện {fffd_in_cell} ký tự U+FFFD",
                            excerpt=norm_text[:160],
                        )
                    )

                zw_in_cell = _FORBIDDEN_UNICODE_RE.findall(raw_text)
                if zw_in_cell:
                    zero_width_bidi_count += len(zw_in_cell)
                    codes = sorted({f"U+{ord(ch):04X}" for ch in zw_in_cell})
                    violations.append(
                        SafetyViolation(
                            category="zero_width_bidi",
                            appendix=appendix,
                            tr_index=row.tr_index,
                            col_index=col_idx,
                            detail=f"Ký tự rộng 0 / đảo chiều: {', '.join(codes)}",
                            excerpt=norm_text[:160],
                        )
                    )

                html_in_cell = _LEFTOVER_HTML_RE.findall(raw_text)
                if html_in_cell:
                    leftover_html_count += len(html_in_cell)
                    violations.append(
                        SafetyViolation(
                            category="leftover_html",
                            appendix=appendix,
                            tr_index=row.tr_index,
                            col_index=col_idx,
                            detail=f"Thẻ HTML còn sót trong chữ: {html_in_cell[:5]}",
                            excerpt=norm_text[:160],
                        )
                    )

                for pattern in _INJECTION_PATTERNS:
                    match = pattern.search(norm_text)
                    if match:
                        injection_count += 1
                        violations.append(
                            SafetyViolation(
                                category="injection_text",
                                appendix=appendix,
                                tr_index=row.tr_index,
                                col_index=col_idx,
                                detail=f"Câu nghi nhắm vào agent: {match.group(0)!r}",
                                excerpt=norm_text[:160],
                            )
                        )

    return SafetyReport(
        u_fffd_count=u_fffd_count,
        zero_width_bidi_count=zero_width_bidi_count,
        leftover_html_count=leftover_html_count,
        hidden_css_count=hidden_css_count,
        injection_count=injection_count,
        soft_hyphen_count=soft_hyphen_count,
        violations=violations,
    )


def strip_consultation_asterisk(name: str) -> tuple[str, bool]:
    """Bỏ dấu * hoặc (*) cuối tên hoạt chất và trả cờ can_hoi_chan."""
    match = _TRAILING_ASTERISK_RE.search(name)
    if match:
        cleaned = name[: match.start()].strip()
        return cleaned, True
    return name, False


def map_route_clause(clause: str) -> tuple[str, bool]:
    """Ánh xạ một cụm đường dùng sang mã chuẩn; trả (mã, đã_khớp_quy_tắc)."""
    key = normalize_text(clause).lower()
    if not key:
        return "khac", False
    if key in ROUTE_EXACT_RULES:
        return ROUTE_EXACT_RULES[key], True
    for _rule_name, pattern, code in ROUTE_PATTERN_RULES:
        if pattern.search(key):
            return code, True
    return "khac", False


def parse_route_groups(
    route_text: str,
) -> tuple[list[str], list[tuple[str, str, bool]]]:
    """Tách cột 3 thành các cụm đường dùng và ánh xạ sang nhom_duong_dung."""
    raw_clauses = [part.strip() for part in re.split(r"[,;]", route_text) if part.strip()]
    if not raw_clauses:
        return ["khac"], []

    codes: list[str] = []
    clause_details: list[tuple[str, str, bool]] = []
    for clause in raw_clauses:
        norm_clause = normalize_text(clause)
        code, matched = map_route_clause(norm_clause)
        if code not in codes:
            codes.append(code)
        clause_details.append((norm_clause.lower(), code, matched))
    return codes, clause_details


def parse_reimbursement_rates(note: str | None) -> tuple[int | None, bool, list[int]]:
    """Trích các mức 'thanh toán N%' từ ghi chú cột 8 theo quy tắc mục 3.2."""
    if not note:
        return 100, False, []
    found = [int(match.group(1)) for match in _RATE_RE.finditer(note)]
    unique_rates = list(dict.fromkeys(found))
    if not unique_rates:
        return 100, False, []
    if len(unique_rates) == 1:
        return unique_rates[0], False, unique_rates
    return None, True, unique_rates


def _is_header_row(cells: list[GridCell], row_position: int) -> bool:
    """Nhận diện 2 dòng tiêu đề đầu bảng (tên cột và dòng đánh số (1), (2)...)."""
    if row_position == 0:
        return True
    if row_position == 1 and cells and _HEADER_COL_NUM_RE.match(cells[0].text):
        return True
    return False


def extract_pl1_rows(table: RawTable, sha256_prefix: str) -> Pl1Extraction:
    """Tách toàn bộ dòng thuốc và đề mục nhóm từ bảng Phụ lục I."""
    expanded, grid_anomalies = expand_table_grid(table, expected_cols=8)
    records: list[dict[str, Any]] = []
    headings: list[tuple[int, str]] = []
    stt_counts: Counter[int] = Counter()
    note_origin_cells: set[tuple[int, int]] = set()
    note_groups: dict[tuple[int, int], list[str]] = defaultdict(list)
    asterisk_origin_cells: set[tuple[int, int]] = set()
    asterisk_other_hits: list[tuple[str, str, str]] = []
    invalid_rank_cells: list[tuple[int, int, str]] = []
    empty_route_rows: list[str] = []
    unparsed_rows: list[tuple[int, list[str]]] = []
    route_clause_stats: dict[tuple[str, str, bool], int] = Counter()
    unmapped_route_examples: dict[str, list[str]] = defaultdict(list)
    percent_unmatched_notes: list[tuple[str, str]] = []

    header_rows = 0
    current_group: str | None = None
    current_group_raw: str | None = None

    # Lưu vết liên kết từ chỉ số record sang khoá ô ghi chú gốc để gán ghi_chu_dung_chung.
    record_note_keys: list[tuple[int, int] | None] = []

    for row_pos, (tr_index, cells) in enumerate(expanded):
        if _is_header_row(cells, row_pos):
            header_rows += 1
            continue

        if len(cells) < 8:
            unparsed_rows.append((tr_index, [c.text for c in cells]))
            continue

        col0 = cells[0].text
        col1 = cells[1].text

        # Dòng đề mục: không có STT số và có chữ ở cột tên.
        if not col0.isdigit():
            if col1:
                current_group = col1
                current_group_raw = cells[1].raw_text or None
                headings.append((tr_index, col1))
            elif any(c.text for c in cells):
                unparsed_rows.append((tr_index, [c.text for c in cells]))
            continue

        stt = int(col0)
        stt_counts[stt] += 1
        thu_tu_dong = stt_counts[stt]
        dong_id = f"{VAN_BAN_ID}:PL1:{stt}:{thu_tu_dong}"

        clean_name, can_hoi_chan = strip_consultation_asterisk(col1)
        if can_hoi_chan:
            asterisk_origin_cells.add((cells[1].origin_tr, cells[1].origin_col))
        if "*" in clean_name:
            asterisk_other_hits.append((dong_id, "ten_giua", col1))

        route_text = cells[2].text
        if not route_text:
            empty_route_rows.append(dong_id)
        nhom_duong_dung, clause_details = parse_route_groups(route_text)
        for clause_key, code, matched in clause_details:
            route_clause_stats[(clause_key, code, matched)] += 1
            if not matched and len(unmapped_route_examples[clause_key]) < 5:
                unmapped_route_examples[clause_key].append(dong_id)

        allowed_ranks: list[str] = []
        for col_idx, rank_code in RANK_COLUMNS:
            val = cells[col_idx].text
            if val == "+":
                allowed_ranks.append(rank_code)
            elif val != "":
                invalid_rank_cells.append((tr_index, col_idx, val))

        note_text = cells[7].text or None
        note_raw = cells[7].raw_text or None
        note_key: tuple[int, int] | None = None
        if note_text is not None:
            note_key = (cells[7].origin_tr, cells[7].origin_col)
            note_origin_cells.add(note_key)
            note_groups[note_key].append(dong_id)
            if "*" in note_text and not can_hoi_chan:
                asterisk_other_hits.append((dong_id, "ghi_chu", note_text[:120]))

        ty_le, co_theo_nhanh, ty_le_cac_gia_tri = parse_reimbursement_rates(note_text)
        if note_text and "%" in note_text and not ty_le_cac_gia_tri:
            percent_unmatched_notes.append((dong_id, note_text))

        la_phoi_hop = " + " in clean_name

        record: dict[str, Any] = {
            "dong_id": dong_id,
            "van_ban_id": VAN_BAN_ID,
            "phu_luc": "I",
            "stt": stt,
            "thu_tu_dong": thu_tu_dong,
            "nhom_tac_dung": current_group,
            "ten_hoat_chat_van_ban": clean_name,
            "la_phoi_hop": la_phoi_hop,
            "thanh_phan": [],
            "duong_dung_van_ban": route_text,
            "nhom_duong_dung": nhom_duong_dung,
            "noi_dung_cho_phep": {"hang": allowed_ranks},
            "can_hoi_chan": can_hoi_chan,
            "ty_le_thanh_toan": ty_le,
            "co_ty_le_theo_nhanh": co_theo_nhanh,
            "ty_le_cac_gia_tri": ty_le_cac_gia_tri,
            "ghi_chu_nguyen_van": note_text,
            "trang_pdf_vbhn15": None,
            "do_tin_cay_trich": DO_TIN_CAY_TRICH,
            "trang_thai": TRANG_THAI_MAC_DINH,
            "nguon_ban_ghi_ids": [f"tt20_html:{sha256_prefix}:pl1:tr{tr_index}"],
            "_goc": {
                "nhom_tac_dung": current_group_raw,
                "ten_hoat_chat": cells[1].raw_text or None,
                "duong_dung": cells[2].raw_text or None,
                "ghi_chu": note_raw,
            },
        }
        records.append(record)
        record_note_keys.append(note_key)

    # Sắp xếp ghi_chu_dung_chung và gắn vào các dòng có ô ghi chú gộp nhiều dòng.
    order_lookup = {rec["dong_id"]: (rec["stt"], rec["thu_tu_dong"]) for rec in records}
    for key in list(note_groups):
        note_groups[key].sort(key=lambda did: order_lookup[did])

    for record, note_key in zip(records, record_note_keys, strict=True):
        if note_key is not None and len(note_groups[note_key]) > 1:
            record["ghi_chu_dung_chung"] = list(note_groups[note_key])

    records.sort(key=lambda rec: (rec["stt"], rec["thu_tu_dong"]))

    return Pl1Extraction(
        records=records,
        total_tr=len(table.rows),
        header_rows=header_rows,
        headings=headings,
        note_origin_cells=note_origin_cells,
        note_groups=dict(note_groups),
        asterisk_origin_cells=asterisk_origin_cells,
        asterisk_other_hits=asterisk_other_hits,
        invalid_rank_cells=invalid_rank_cells,
        empty_route_rows=empty_route_rows,
        grid_anomalies=grid_anomalies,
        unparsed_rows=unparsed_rows,
        route_clause_stats=dict(route_clause_stats),
        unmapped_route_examples=dict(unmapped_route_examples),
        percent_unmatched_notes=percent_unmatched_notes,
    )


def extract_pl2_rows(table: RawTable, sha256_prefix: str) -> Pl2Extraction:
    """Tách toàn bộ dòng thuốc phóng xạ và chất đánh dấu từ Phụ lục II."""
    expanded, grid_anomalies = expand_table_grid(table, expected_cols=5)
    records: list[dict[str, Any]] = []
    stt_counts: Counter[int] = Counter()
    empty_route_rows: list[str] = []
    unparsed_rows: list[tuple[int, list[str]]] = []
    route_clause_stats: dict[tuple[str, str, bool], int] = Counter()
    unmapped_route_examples: dict[str, list[str]] = defaultdict(list)
    header_rows = 0

    for row_pos, (tr_index, cells) in enumerate(expanded):
        if _is_header_row(cells, row_pos):
            header_rows += 1
            continue

        if len(cells) < 5:
            unparsed_rows.append((tr_index, [c.text for c in cells]))
            continue

        col0 = cells[0].text
        if not col0.isdigit():
            if any(c.text for c in cells):
                unparsed_rows.append((tr_index, [c.text for c in cells]))
            continue

        stt = int(col0)
        stt_counts[stt] += 1
        thu_tu_dong = stt_counts[stt]
        dong_id = f"{VAN_BAN_ID}:PL2:{stt}:{thu_tu_dong}"

        clean_name, can_hoi_chan = strip_consultation_asterisk(cells[1].text)
        route_text = cells[2].text
        if not route_text:
            empty_route_rows.append(dong_id)
        nhom_duong_dung, clause_details = parse_route_groups(route_text)
        for clause_key, code, matched in clause_details:
            route_clause_stats[(clause_key, code, matched)] += 1
            if not matched and len(unmapped_route_examples[clause_key]) < 5:
                unmapped_route_examples[clause_key].append(dong_id)

        dang_dung = cells[3].text
        don_vi = cells[4].text

        record: dict[str, Any] = {
            "dong_id": dong_id,
            "van_ban_id": VAN_BAN_ID,
            "phu_luc": "II",
            "stt": stt,
            "thu_tu_dong": thu_tu_dong,
            "nhom_tac_dung": None,
            "ten_hoat_chat_van_ban": clean_name,
            "la_phoi_hop": " + " in clean_name,
            "thanh_phan": [],
            "duong_dung_van_ban": route_text,
            "nhom_duong_dung": nhom_duong_dung,
            "dang_dung": dang_dung,
            "don_vi": don_vi,
            "noi_dung_cho_phep": None,
            "can_hoi_chan": can_hoi_chan,
            "ty_le_thanh_toan": 100,
            "co_ty_le_theo_nhanh": False,
            "ty_le_cac_gia_tri": [],
            "ghi_chu_nguyen_van": None,
            "trang_pdf_vbhn15": None,
            "do_tin_cay_trich": DO_TIN_CAY_TRICH,
            "trang_thai": TRANG_THAI_MAC_DINH,
            "nguon_ban_ghi_ids": [f"tt20_html:{sha256_prefix}:pl2:tr{tr_index}"],
            "_goc": {
                "ten_hoat_chat": cells[1].raw_text or None,
                "duong_dung": cells[2].raw_text or None,
                "dang_dung": cells[3].raw_text or None,
                "don_vi": cells[4].raw_text or None,
            },
        }
        records.append(record)

    records.sort(key=lambda rec: (rec["stt"], rec["thu_tu_dong"]))
    return Pl2Extraction(
        records=records,
        total_tr=len(table.rows),
        header_rows=header_rows,
        empty_route_rows=empty_route_rows,
        grid_anomalies=grid_anomalies,
        unparsed_rows=unparsed_rows,
        route_clause_stats=dict(route_clause_stats),
        unmapped_route_examples=dict(unmapped_route_examples),
    )


def audit_headings(headings: list[tuple[int, str]]) -> list[HeadingIssue]:
    """Phát hiện đề mục nghi gõ sai số thứ tự (ví dụ '23.' thay '2.3.') mà không tự sửa."""
    issues: list[HeadingIssue] = []
    parsed: list[tuple[int, str, list[int] | None, str]] = []

    for tr_idx, text in headings:
        match = _HEADING_NUM_RE.match(text)
        if not match:
            parsed.append((tr_idx, text, None, ""))
            issues.append(
                HeadingIssue(
                    tr_index=tr_idx,
                    heading_text=text,
                    issue_type="khong_co_so_muc",
                    detail="Không bắt đầu bằng số đề mục dạng N. hoặc N.M.",
                )
            )
            continue
        nums = [int(part) for part in match.group(1).split(".")]
        dot = match.group(2)
        parsed.append((tr_idx, text, nums, dot))
        if not dot:
            issues.append(
                HeadingIssue(
                    tr_index=tr_idx,
                    heading_text=text,
                    issue_type="thieu_dau_cham",
                    detail=f"Thiếu dấu chấm sau số mục '{match.group(1)}'.",
                )
            )

    last_valid_major: int | None = None
    last_sub_by_parent: dict[tuple[int, ...], int] = {}

    for idx, (tr_idx, text, nums, _dot) in enumerate(parsed):
        if nums is None:
            continue
        major = nums[0]
        next_nums = parsed[idx + 1][2] if idx + 1 < len(parsed) else None

        # Kiểm tra bước nhảy bất thường ở số chương lớn (ví dụ 2.2 -> 23. -> 2.4).
        valid_majors = (
            {last_valid_major, last_valid_major + 1} if last_valid_major is not None else set()
        )
        if last_valid_major is not None and major not in valid_majors:
            next_info = f", kế tiếp là {'.'.join(str(x) for x in next_nums)}" if next_nums else ""
            issues.append(
                HeadingIssue(
                    tr_index=tr_idx,
                    heading_text=text,
                    issue_type="sai_so_thu_tu",
                    detail=(
                        f"Số mục bắt đầu bằng {major} khi đang ở nhóm {last_valid_major}"
                        f"{next_info}."
                    ),
                )
            )
            # Không cập nhật last_valid_major nếu đề mục kế tiếp quay về nhóm cũ.
            if next_nums is not None and next_nums[0] == last_valid_major:
                continue
        else:
            if last_valid_major is None or major == last_valid_major + 1:
                last_sub_by_parent.clear()
            last_valid_major = major

        if len(nums) >= 2:
            parent = tuple(nums[:-1])
            leaf = nums[-1]
            prev_leaf = last_sub_by_parent.get(parent)
            expected_leaf = 1 if prev_leaf is None else prev_leaf + 1
            if leaf != expected_leaf:
                issues.append(
                    HeadingIssue(
                        tr_index=tr_idx,
                        heading_text=text,
                        issue_type="nhay_so_muc_con",
                        detail=(
                            f"Mục con dưới {'.'.join(str(x) for x in parent)} kỳ vọng "
                            f"{expected_leaf}, gặp {leaf}."
                        ),
                    )
                )
            last_sub_by_parent[parent] = leaf

    return issues


def _is_certain_resolution(result: KetQuaPhanGiai) -> bool:
    """Kiểm tra kết quả DrugResolver là chắc chắn trên trục hoạt chất."""
    # Lưu ý: với điện giải/dịch truyền/dược liệu, DrugResolver trả trang_thai="khong_ap_dung"
    # (cho DDI) nhưng vẫn điền đầy đủ thanh_phan khớp chắc chắn và nguon_khop != None.
    return (
        result.trang_thai in {"da_phan_giai", "khong_ap_dung"}
        and bool(result.thanh_phan)
        and result.nguon_khop is not None
    )


def _extract_candidates(result: KetQuaPhanGiai) -> list[str]:
    """Trích danh sách mã ứng viên từ kết quả chưa chắc chắn của DrugResolver."""
    candidates: list[str] = [item.hoat_chat_id for item in result.thanh_phan]
    if result.ly_do:
        prefix = "Tên khớp nhiều hoạt chất:"
        if prefix in result.ly_do:
            tail = result.ly_do.split(prefix, 1)[1].split(";", 1)[0]
            for token in tail.split(","):
                cleaned = token.strip()
                if cleaned and cleaned not in candidates:
                    candidates.append(cleaned)
    return candidates


def _is_ambiguous_result(result: KetQuaPhanGiai) -> bool:
    """Phân biệt khớp mơ hồ (nhiều ứng viên/một phần) với không khớp."""
    if result.trang_thai == "mot_phan":
        return True
    if not result.ly_do:
        return False
    lowered = result.ly_do.lower()
    return (
        "nhiều hoạt chất" in lowered
        or "nhiều công thức" in lowered
        or "chưa có danh sách thành phần" in lowered
    )


def _split_top_level_plus(name: str) -> list[str]:
    """Tách chuỗi theo ' + ' ở cấp ngoài ngoặc đơn."""
    parts: list[str] = []
    depth = 0
    start = 0
    idx = 0
    length = len(name)
    while idx < length:
        ch = name[idx]
        if ch == "(":
            depth += 1
        elif ch == ")" and depth > 0:
            depth -= 1
        elif depth == 0 and name.startswith(" + ", idx):
            part = name[start:idx].strip()
            if part:
                parts.append(part)
            start = idx + 3
            idx += 3
            continue
        idx += 1
    tail = name[start:].strip()
    if tail:
        parts.append(tail)
    return parts


def _base_before_paren(name: str) -> str | None:
    """Lấy phần tên gốc trước dấu '(' đầu tiên nếu khác tên đầy đủ."""
    if "(" not in name:
        return None
    base = name.split("(", 1)[0].strip()
    return base if base and base != name else None


def _resolve_single_segment(
    resolver: DrugResolver,
    segment: str,
    *,
    allow_multi: bool,
    try_base_before_paren: bool = True,
) -> tuple[list[dict[str, str]] | None, str, str, list[str]]:
    """Phân giải một tên hoặc một vế của tên phối hợp.

    Trả về (thanh_phan | None, trang_thai_khop, ly_do, ung_vien).
    trang_thai_khop thuộc {"chac_chan", "mo_ho", "khong_khop"}.
    """
    candidates: list[str] = []
    reasons: list[str] = []
    saw_ambiguous = False

    attempts: list[tuple[str, str]] = [("day_du", segment)]
    if try_base_before_paren:
        base = _base_before_paren(segment)
        if base is not None:
            attempts.append(("ten_goc_truoc_ngoac", base))

    for attempt_label, query in attempts:
        res = resolver.resolve_name(query)
        if _is_certain_resolution(res):
            if not allow_multi and len(res.thanh_phan) > 1:
                saw_ambiguous = True
                for cid in _extract_candidates(res):
                    if cid not in candidates:
                        candidates.append(cid)
                reasons.append(
                    f"{attempt_label}: tên đơn nhưng khớp {len(res.thanh_phan)} thành phần"
                )
                continue
            method = f"{attempt_label}:{res.nguon_khop}"
            components = [
                {
                    "hoat_chat_id": comp.hoat_chat_id,
                    "ten": comp.ten_inn,
                    "cach_khop": method,
                }
                for comp in res.thanh_phan
            ]
            return components, "chac_chan", "", []

        if _is_ambiguous_result(res):
            saw_ambiguous = True
        for cid in _extract_candidates(res):
            if cid not in candidates:
                candidates.append(cid)
        if res.ly_do:
            reasons.append(f"{attempt_label}: {res.ly_do}")

    status = "mo_ho" if (saw_ambiguous or candidates) else "khong_khop"
    reason_text = "; ".join(dict.fromkeys(reasons)) or "Không khớp từ điển"
    return None, status, reason_text, candidates


def resolve_record_ingredients(
    resolver: DrugResolver,
    name: str,
    la_phoi_hop: bool,
) -> tuple[list[dict[str, str]], str, str, list[str]]:
    """Ánh xạ tên hoạt chất theo quy tắc mục 3.3, không đoán khi mơ hồ."""
    if not la_phoi_hop:
        comps, status, reason, candidates = _resolve_single_segment(
            resolver, name, allow_multi=False
        )
        return comps or [], status, reason, candidates

    parts = _split_top_level_plus(name)
    # Chỉ thử bỏ ngoặc ở mức toàn chuỗi khi ' + ' nằm trong ngoặc (1 phần ngoài ngoặc),
    # tránh cắt mất các thành phần sau dấu '(' của vế đầu tiên.
    comps, full_status, full_reason, full_candidates = _resolve_single_segment(
        resolver,
        name,
        allow_multi=True,
        try_base_before_paren=(len(parts) <= 1),
    )
    if comps is not None:
        return comps, "chac_chan", "", []

    # Thử tách từng phần theo ' + ' ở cấp ngoài ngoặc; mỗi vế được phép thử tên gốc trước ngoặc.
    if len(parts) <= 1:
        return [], full_status, full_reason, full_candidates

    merged: dict[str, dict[str, str]] = {}
    part_reasons: list[str] = []
    part_candidates: list[str] = list(full_candidates)
    matched_parts = 0
    saw_ambiguous = full_status == "mo_ho"

    for part in parts:
        part_comps, part_status, part_reason, cands = _resolve_single_segment(
            resolver, part, allow_multi=True, try_base_before_paren=True
        )
        if part_comps is not None:
            matched_parts += 1
            for item in part_comps:
                hid = item["hoat_chat_id"]
                if hid not in merged:
                    merged[hid] = {
                        "hoat_chat_id": hid,
                        "ten": item["ten"],
                        "cach_khop": f"tach_phan:{item['cach_khop']}",
                    }
                if hid not in part_candidates:
                    part_candidates.append(hid)
        else:
            if part_status == "mo_ho":
                saw_ambiguous = True
            for cid in cands:
                if cid not in part_candidates:
                    part_candidates.append(cid)
            part_reasons.append(f"{part}: {part_reason}")

    if matched_parts == len(parts) and merged:
        return list(merged.values()), "chac_chan", "", []

    has_any_clue = matched_parts > 0 or saw_ambiguous or bool(part_candidates)
    final_status = "mo_ho" if has_any_clue else "khong_khop"
    combined_reason = "; ".join(part_reasons) if part_reasons else full_reason
    return [], final_status, combined_reason, part_candidates


@dataclass(frozen=True)
class ManualEntry:
    """Một mục ánh xạ thủ công đã kiểm tra mã hoạt chất."""

    ten_van_ban: str
    hoat_chat_ids: list[str]
    cach_khop: str
    do_tin_cay: str
    ly_do: str
    dang_thay_the: bool
    thanh_phan_thieu: list[str]


def _manual_key(name: str) -> str:
    """Khoá tra YAML: tên đã chuẩn hoá chữ, hạ chữ thường."""
    return normalize_text(name).casefold()


def load_manual_mapping(
    path: Path, index_path: Path
) -> tuple[dict[str, ManualEntry], dict[str, str]]:
    """Đọc `anh_xa_thu_cong.yaml`; dừng (ValueError) nếu mã lạ hoặc sai cấu trúc.

    Trả về (khoá chuẩn hoá -> mục, hoat_chat_id -> ten_inn).
    """
    with sqlite3.connect(index_path) as con:
        ten_inn_by_id = {
            hid: inn for hid, inn in con.execute("SELECT hoat_chat_id, ten_inn FROM hoat_chat")
        }
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or []
    if not isinstance(raw, list):
        raise ValueError(f"{path}: gốc YAML phải là danh sách")
    entries: dict[str, ManualEntry] = {}
    problems: list[str] = []
    for position, item in enumerate(raw, start=1):
        name = item.get("ten_van_ban") if isinstance(item, dict) else None
        if not isinstance(name, str) or not name.strip():
            problems.append(f"mục {position}: thiếu ten_van_ban")
            continue
        ids = item.get("hoat_chat_ids")
        if not isinstance(ids, list) or not all(isinstance(x, str) for x in ids):
            problems.append(f"{name}: hoat_chat_ids phải là danh sách chuỗi")
            continue
        unknown = [hid for hid in ids if hid not in ten_inn_by_id]
        if unknown:
            problems.append(f"{name}: mã không có trong tra_cuu_hoat_chat: {', '.join(unknown)}")
        if item.get("cach_khop") not in MANUAL_CACH_KHOP:
            problems.append(f"{name}: cach_khop không hợp lệ: {item.get('cach_khop')!r}")
        if item.get("do_tin_cay") not in MANUAL_TIN_CAY:
            problems.append(f"{name}: do_tin_cay không hợp lệ: {item.get('do_tin_cay')!r}")
        if not item.get("ly_do"):
            problems.append(f"{name}: thiếu ly_do")
        key = _manual_key(name)
        if key in entries:
            problems.append(f"{name}: khoá trùng trong YAML")
            continue
        entries[key] = ManualEntry(
            ten_van_ban=name,
            hoat_chat_ids=list(ids),
            cach_khop=str(item.get("cach_khop")),
            do_tin_cay=str(item.get("do_tin_cay")),
            ly_do=str(item.get("ly_do") or ""),
            dang_thay_the=bool(item.get("dang_thay_the", False)),
            thanh_phan_thieu=[str(x) for x in item.get("thanh_phan_thieu") or []],
        )
    if problems:
        raise ValueError("; ".join(problems))
    return entries, ten_inn_by_id


def resolve_catalog_rows(
    resolver: DrugResolver,
    records: list[dict[str, Any]],
    review_queue: list[dict[str, Any]],
    manual: dict[str, ManualEntry] | None = None,
    ten_inn_by_id: dict[str, str] | None = None,
) -> ResolutionSummary:
    """Ánh xạ hoạt chất cho mọi dòng trong một phụ lục và gom hàng duyệt.

    Thứ tự: bộ phân giải trước; chưa khớp thì tra YAML thủ công; còn lại vào hàng duyệt.
    """
    manual = manual or {}
    ten_inn_by_id = ten_inn_by_id or {}
    certain_rows = 0
    ambiguous_rows = 0
    unmatched_rows = 0
    manual_certain_rows = 0
    manual_review_rows = 0
    empty_names: list[str] = []
    method_counts: Counter[str] = Counter()
    first_unmatched: list[dict[str, Any]] = []
    ambiguous_samples: list[dict[str, Any]] = []

    for record in records:
        name = record["ten_hoat_chat_van_ban"]
        la_phoi_hop = record["la_phoi_hop"]
        components, status, reason, candidates = resolve_record_ingredients(
            resolver, name, la_phoi_hop
        )
        if status == "chac_chan" and components:
            for comp in components:
                comp["do_tin_cay_anh_xa"] = "tu_dong"
            record["thanh_phan"] = components
            record["do_tin_cay_anh_xa"] = "tu_dong"
            certain_rows += 1
            methods = sorted({comp["cach_khop"] for comp in components})
            method_counts[" + ".join(methods)] += 1
            continue

        entry = manual.get(_manual_key(name))
        if entry is not None and entry.hoat_chat_ids:
            record["thanh_phan"] = [
                {
                    "hoat_chat_id": hid,
                    "ten": ten_inn_by_id.get(hid, hid),
                    "cach_khop": entry.cach_khop,
                    "do_tin_cay_anh_xa": entry.do_tin_cay,
                }
                for hid in entry.hoat_chat_ids
            ]
            record["do_tin_cay_anh_xa"] = entry.do_tin_cay
            if entry.dang_thay_the:
                record["dang_thay_the"] = True
            if entry.thanh_phan_thieu:
                record["thanh_phan_thieu"] = list(entry.thanh_phan_thieu)
            if entry.do_tin_cay == "chac_chan":
                manual_certain_rows += 1
            else:
                manual_review_rows += 1
            continue

        record["thanh_phan"] = []
        record["do_tin_cay_anh_xa"] = None
        if entry is not None:
            reason = f"Không có trên trục hoạt chất: {entry.ly_do}"
        empty_names.append(name)
        queue_item = {
            "dong_id": record["dong_id"],
            "phu_luc": record["phu_luc"],
            "stt": record["stt"],
            "ten_hoat_chat_van_ban": name,
            "la_phoi_hop": la_phoi_hop,
            "loai_loi": status,
            "ly_do": reason,
            "ung_vien": candidates,
        }
        review_queue.append(queue_item)
        if status == "mo_ho":
            ambiguous_rows += 1
            if len(ambiguous_samples) < 20:
                ambiguous_samples.append(queue_item)
        else:
            unmatched_rows += 1
            if len(first_unmatched) < 20:
                first_unmatched.append(queue_item)

    return ResolutionSummary(
        total_rows=len(records),
        certain_rows=certain_rows,
        ambiguous_rows=ambiguous_rows,
        unmatched_rows=unmatched_rows,
        method_counts=method_counts,
        first_unmatched=first_unmatched,
        ambiguous_samples=ambiguous_samples,
        manual_certain_rows=manual_certain_rows,
        manual_review_rows=manual_review_rows,
        empty_rows=len(empty_names),
        empty_names=empty_names,
    )


def validate_structural_counts(pl1: Pl1Extraction, pl2: Pl2Extraction) -> tuple[bool, list[str]]:
    """Kiểm các ràng buộc số lượng và toàn vẹn bắt buộc theo mục 3.4 & 4."""
    failures: list[str] = []

    if len(pl1.records) != EXPECTED_PL1_ROWS:
        failures.append(f"Số dòng thuốc PL I = {len(pl1.records)} (kỳ vọng {EXPECTED_PL1_ROWS}).")

    pl1_stts = {rec["stt"] for rec in pl1.records}
    expected_pl1_set = set(range(1, EXPECTED_PL1_STTS + 1))
    if len(pl1_stts) != EXPECTED_PL1_STTS or pl1_stts != expected_pl1_set:
        missing = sorted(expected_pl1_set - pl1_stts)
        extra = sorted(pl1_stts - expected_pl1_set)
        failures.append(
            f"STT PL I không khớp 1..{EXPECTED_PL1_STTS}: số riêng={len(pl1_stts)}, "
            f"thiếu={missing[:10]}, thừa={extra[:10]}."
        )

    if len(pl1.note_origin_cells) != EXPECTED_PL1_NOTE_CELLS:
        failures.append(
            f"Số ô ghi chú gốc PL I = {len(pl1.note_origin_cells)} "
            f"(kỳ vọng {EXPECTED_PL1_NOTE_CELLS})."
        )

    if pl1.invalid_rank_cells:
        failures.append(
            f"Có {len(pl1.invalid_rank_cells)} ô cột hạng 4–7 chứa ký tự khác '+' hoặc rỗng."
        )

    if pl1.empty_route_rows:
        failures.append(f"Có {len(pl1.empty_route_rows)} dòng PL I thiếu đường dùng.")

    pl2_stts = {rec["stt"] for rec in pl2.records}
    expected_pl2_set = set(range(1, EXPECTED_PL2_STTS + 1))
    if len(pl2_stts) != EXPECTED_PL2_STTS or pl2_stts != expected_pl2_set:
        missing_2 = sorted(expected_pl2_set - pl2_stts)
        extra_2 = sorted(pl2_stts - expected_pl2_set)
        failures.append(
            f"STT PL II không khớp 1..{EXPECTED_PL2_STTS}: số riêng={len(pl2_stts)}, "
            f"thiếu={missing_2[:10]}, thừa={extra_2[:10]}."
        )

    if pl2.empty_route_rows:
        failures.append(f"Có {len(pl2.empty_route_rows)} dòng PL II thiếu đường dùng.")

    return not failures, failures


def _md_escape(text: str) -> str:
    """Thoát ký tự phân cách bảng Markdown."""
    return text.replace("|", "\\|").replace("\n", " ")


def _pct(part: int, total: int) -> str:
    if total == 0:
        return "0.0%"
    return f"{(part * 100.0) / total:.1f}%"


def build_safety_halt_report(
    input_path: Path,
    sha256_hex: str,
    file_size: int,
    safety: SafetyReport,
) -> str:
    """Dựng báo cáo dừng khẩn khi kiểm an toàn văn bản không đạt."""
    lines: list[str] = [
        "# Báo cáo tách danh mục BHYT TT 20/2022 – DỪNG DO LỖI AN TOÀN VĂN BẢN",
        "",
        f"- Tệp nguồn: `{input_path.as_posix()}` ({file_size} byte)",
        f"- SHA-256: `{sha256_hex}`",
        "- Trạng thái: **KHÔNG ĐẠT** (đã dừng trước khi ghi JSONL).",
        "",
        "## Kiểm an toàn văn bản",
        "",
        "| Chỉ tiêu | Số lượng | Trạng thái |",
        "|:--|--:|:--|",
        f"| Ký tự thay thế `U+FFFD` | {safety.u_fffd_count} | "
        f"{'Đạt' if safety.u_fffd_count == 0 else 'LỖI'} |",
        "| Ký tự rộng 0 / đảo chiều (`U+200B–200F`, `202A–202E`, `2066–2069`, `FEFF`) | "
        f"{safety.zero_width_bidi_count} | "
        f"{'Đạt' if safety.zero_width_bidi_count == 0 else 'LỖI'} |",
        f"| Thẻ HTML còn sót trong chữ | {safety.leftover_html_count} | "
        f"{'Đạt' if safety.leftover_html_count == 0 else 'LỖI'} |",
        f"| Ô / phần tử ẩn CSS | {safety.hidden_css_count} | "
        f"{'Đạt' if safety.hidden_css_count == 0 else 'LỖI'} |",
        f"| Câu nghi nhắm vào agent | {safety.injection_count} | "
        f"{'Đạt' if safety.injection_count == 0 else 'LỖI'} |",
        "",
        "## Danh sách vi phạm",
        "",
        "| Loại | Phụ lục | Dòng `tr` | Cột | Chi tiết | Trích đoạn |",
        "|:--|:--|--:|--:|:--|:--|",
    ]
    for item in safety.violations:
        col_str = str(item.col_index) if item.col_index is not None else "—"
        lines.append(
            f"| `{item.category}` | {item.appendix} | {item.tr_index} | {col_str} | "
            f"{_md_escape(item.detail)} | {_md_escape(item.excerpt)} |"
        )
    lines.append("")
    return "\n".join(lines)


def build_full_report(
    *,
    input_path: Path,
    sha256_hex: str,
    file_size: int,
    safety: SafetyReport,
    pl1: Pl1Extraction,
    pl2: Pl2Extraction,
    heading_issues: list[HeadingIssue],
    res_pl1: ResolutionSummary,
    res_pl2: ResolutionSummary,
    counts_ok: bool,
    count_failures: list[str],
) -> str:
    """Dựng đầy đủ `bao_cao_tach.md` theo yêu cầu mục 3.4."""
    pl1_stts = sorted({rec["stt"] for rec in pl1.records})
    pl2_stts = sorted({rec["stt"] for rec in pl2.records})
    pl1_note_rows = [rec for rec in pl1.records if rec["ghi_chu_nguyen_van"] is not None]
    shared_note_groups = [
        (origin, ids) for origin, ids in sorted(pl1.note_groups.items()) if len(ids) > 1
    ]

    hoi_chan_rows = [rec for rec in pl1.records if rec["can_hoi_chan"]]
    hoi_chan_stts = sorted({rec["stt"] for rec in hoi_chan_rows})
    hoi_chan_by_stt: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for rec in hoi_chan_rows:
        hoi_chan_by_stt[rec["stt"]].append(rec)
    multi_row_hoi_chan = [
        (stt, rows) for stt, rows in sorted(hoi_chan_by_stt.items()) if len(rows) > 1
    ]

    rate_dist: Counter[str] = Counter()
    branch_rate_rows: list[dict[str, Any]] = []
    for rec in pl1.records:
        if rec["co_ty_le_theo_nhanh"]:
            rate_dist["theo_nhanh (null)"] += 1
            branch_rate_rows.append(rec)
        else:
            rate_dist[f"{rec['ty_le_thanh_toan']}%"] += 1

    lines: list[str] = [
        "# Báo cáo tách danh mục thuốc BHYT (Thông tư 20/2022/TT-BYT)",
        "",
        "## 1. Nguồn và kiểm tra số dòng",
        "",
        f"- Tệp vào: `{input_path.as_posix()}` ({file_size:,} byte)",
        f"- SHA-256: `{sha256_hex}`",
        f"- Trạng thái kiểm số dòng: **{'ĐẠT' if counts_ok else 'KHÔNG ĐẠT'}**",
        "",
        "| Chỉ số | Kết quả | Kỳ vọng |",
        "|:--|--:|--:|",
        f"| Phụ lục I – tổng dòng `<tr>` | {pl1.total_tr} | 1.239 |",
        f"| Phụ lục I – dòng tiêu đề | {pl1.header_rows} | 2 |",
        f"| Phụ lục I – dòng đề mục nhóm | {len(pl1.headings)} | 104 |",
        f"| Phụ lục I – dòng thuốc | {len(pl1.records)} | {EXPECTED_PL1_ROWS} |",
        f"| Phụ lục I – số STT riêng | {len(pl1_stts)} "
        f"({pl1_stts[0] if pl1_stts else '—'}–{pl1_stts[-1] if pl1_stts else '—'}) | "
        f"{EXPECTED_PL1_STTS} (1–1037 liên tục) |",
        f"| Phụ lục I – ô ghi chú gốc không rỗng | {len(pl1.note_origin_cells)} | "
        f"{EXPECTED_PL1_NOTE_CELLS} |",
        f"| Phụ lục I – dòng thuốc có ghi chú (sau trải `rowspan`) | {len(pl1_note_rows)} | — |",
        f"| Phụ lục I – ô ghi chú gộp nhiều dòng | {len(shared_note_groups)} | — |",
        f"| Phụ lục II – tổng dòng `<tr>` | {pl2.total_tr} | 63 |",
        f"| Phụ lục II – dòng thuốc | {len(pl2.records)} | 61 |",
        f"| Phụ lục II – số STT riêng | {len(pl2_stts)} "
        f"({pl2_stts[0] if pl2_stts else '—'}–{pl2_stts[-1] if pl2_stts else '—'}) | "
        f"{EXPECTED_PL2_STTS} (1–59 liên tục) |",
        f"| Ký tự gạch nối mềm `U+00AD` đã bỏ khi chuẩn hoá | {safety.soft_hyphen_count} | — |",
        f"| Lỗi giá trị cột hạng 4–7 (khác `+`/rỗng) | {len(pl1.invalid_rank_cells)} | 0 |",
        "",
    ]

    if count_failures:
        lines.append("### Lỗi kiểm tra cấu trúc")
        lines.append("")
        for msg in count_failures:
            lines.append(f"- {msg}")
        lines.append("")

    if pl1.grid_anomalies or pl2.grid_anomalies or pl1.unparsed_rows or pl2.unparsed_rows:
        lines.append("### Bất thường lưới bảng")
        lines.append("")
        for item in pl1.grid_anomalies:
            lines.append(f"- PL1: {item}")
        for item in pl2.grid_anomalies:
            lines.append(f"- PL2: {item}")
        for tr_idx, row_vals in pl1.unparsed_rows:
            lines.append(f"- PL1 tr{tr_idx} không phân loại được: `{row_vals}`")
        for tr_idx, row_vals in pl2.unparsed_rows:
            lines.append(f"- PL2 tr{tr_idx} không phân loại được: `{row_vals}`")
        lines.append("")

    # Mục 2: Kiểm an toàn văn bản.
    lines.extend(
        [
            "## 2. Kiểm an toàn văn bản",
            "",
            "| Chỉ tiêu | Số lượng |",
            "|:--|--:|",
            f"| Ký tự `U+FFFD` | {safety.u_fffd_count} |",
            "| Ký tự rộng 0 / đảo chiều (`U+200B–200F`, `202A–202E`, `2066–2069`, `FEFF`) | "
            f"{safety.zero_width_bidi_count} |",
            f"| Thẻ HTML còn sót trong chữ | {safety.leftover_html_count} |",
            f"| Phần tử ẩn CSS trong bảng | {safety.hidden_css_count} |",
            f"| Câu nghi nhắm vào agent | {safety.injection_count} |",
            "",
        ]
    )

    # Mục 3: Đề mục nhóm nghi gõ sai.
    lines.extend(["## 3. Đề mục nhóm nghi gõ sai (giữ nguyên chữ, không tự sửa)", ""])
    if heading_issues:
        lines.extend(
            [
                "| Dòng `tr` | Loại | Nguyên văn đề mục | Ghi chú |",
                "|--:|:--|:--|:--|",
            ]
        )
        for issue in heading_issues:
            lines.append(
                f"| {issue.tr_index} | `{issue.issue_type}` | "
                f"{_md_escape(issue.heading_text)} | {_md_escape(issue.detail)} |"
            )
    else:
        lines.append("Không phát hiện đề mục bất thường.")
    lines.append("")

    # Mục 4: Thuốc có dấu (*) / * và giải thích chênh lệch 21 vs 22.
    lines.extend(
        [
            "## 4. Thuốc cần hội chẩn (`can_hoi_chan` – dấu `*` / `(*)`) và giải thích lệch 21–22",
            "",
            f"- Số dòng thuốc `can_hoi_chan = true` (sau trải `rowspan`): **{len(hoi_chan_rows)}**",
            f"- Số STT duy nhất (ô tên gốc mang dấu `*`/`(*)`): **{len(hoi_chan_stts)}** "
            f"(số ô tên gốc: {len(pl1.asterisk_origin_cells)})",
            "",
        ]
    )
    if multi_row_hoi_chan:
        lines.append(
            "**Giải thích chênh lệch 21 vs 22 với manifest:** "
            "Các STT sau có dấu `*` ở ô tên gộp dọc (`rowspan`), nên đếm theo STT/ô tên gốc "
            "và đếm theo dòng thuốc sau khi trải `rowspan` cho hai số khác nhau:"
        )
        lines.append("")
        for stt, rows in multi_row_hoi_chan:
            routes = ", ".join(f"`{r['duong_dung_van_ban']}`" for r in rows)
            lines.append(
                f"- STT {stt} (`{rows[0]['_goc']['ten_hoat_chat']}`): "
                f"{len(rows)} dòng thuốc ({routes})."
            )
        lines.append("")
    if pl1.asterisk_other_hits:
        lines.append("Các vị trí khác chứa ký tự `*` không nằm ở cuối tên:")
        lines.append("")
        for dong_id, where, snippet in pl1.asterisk_other_hits:
            lines.append(f"- `{dong_id}` ({where}): {_md_escape(snippet)}")
        lines.append("")

    lines.extend(
        [
            "| `dong_id` | STT | Tên đã chuẩn hoá | Tên gốc | Đường dùng |",
            "|:--|--:|:--|:--|:--|",
        ]
    )
    for rec in hoi_chan_rows:
        raw_name = rec["_goc"]["ten_hoat_chat"] or ""
        lines.append(
            f"| `{rec['dong_id']}` | {rec['stt']} | "
            f"{_md_escape(rec['ten_hoat_chat_van_ban'])} | "
            f"{_md_escape(raw_name)} | {_md_escape(rec['duong_dung_van_ban'])} |"
        )
    lines.append("")

    # Mục 5: Phân bố tỷ lệ thanh toán và dòng tỷ lệ theo nhánh.
    lines.extend(
        [
            "## 5. Phân bố `ty_le_thanh_toan` và các dòng có tỷ lệ theo nhánh",
            "",
            "| Mức `ty_le_thanh_toan` | Số dòng thuốc PL I |",
            "|:--|--:|",
        ]
    )
    for label, count in sorted(rate_dist.items(), key=lambda kv: (-kv[1], kv[0])):
        lines.append(f"| {label} | {count} |")
    lines.append("")

    lines.append(f"### Danh sách dòng `co_ty_le_theo_nhanh = true` ({len(branch_rate_rows)} dòng)")
    lines.append("")
    if branch_rate_rows:
        lines.extend(
            [
                "| `dong_id` | STT | Tên hoạt chất | Các tỷ lệ tìm thấy | Ghi chú nguyên văn |",
                "|:--|--:|:--|:--|:--|",
            ]
        )
        for rec in branch_rate_rows:
            rates_str = ", ".join(f"{r}%" for r in rec["ty_le_cac_gia_tri"])
            lines.append(
                f"| `{rec['dong_id']}` | {rec['stt']} | "
                f"{_md_escape(rec['ten_hoat_chat_van_ban'])} | {rates_str} | "
                f"{_md_escape(rec['ghi_chu_nguyen_van'] or '')} |"
            )
    else:
        lines.append("Không có dòng nào có từ 2 mức tỷ lệ khác nhau.")
    lines.append("")

    if pl1.percent_unmatched_notes:
        lines.append("### Ghi chú có ký tự `%` nhưng không khớp mẫu `thanh toán N%` (để rà soát)")
        lines.append("")
        for dong_id, note_text in pl1.percent_unmatched_notes:
            lines.append(f"- `{dong_id}`: {_md_escape(note_text)}")
        lines.append("")

    # Mục 6: Bảng cụm đường dùng → mã.
    lines.extend(
        [
            "## 6. Bảng ánh xạ cụm đường dùng → mã (`nhom_duong_dung`)",
            "",
            "- **Lý do xếp `đặt dưới lưỡi` vào `khac`:** đường dưới lưỡi hấp thu trực tiếp "
            "qua niêm mạc dưới lưỡi (tránh chuyển hoá bước đầu qua gan), khác đường uống "
            "tiêu hoá (`uong`) và khác đường đặt trực tràng/âm đạo (`dat`).",
            "",
            "### Phụ lục I",
            "",
            "| Cụm chữ cột 3 (chuẩn hoá) | Số lần | Mã đã gán | Trạng thái "
            "| Ví dụ `dong_id` nếu cần duyệt |",
            "|:--|--:|:--|:--|:--|",
        ]
    )
    for (clause, code, matched), count in sorted(
        pl1.route_clause_stats.items(), key=lambda kv: (-kv[1], kv[0][0])
    ):
        status_label = "Có quy tắc" if matched else "**CẦN DUYỆT**"
        examples = (
            ", ".join(f"`{d}`" for d in pl1.unmapped_route_examples.get(clause, []))
            if not matched
            else "—"
        )
        lines.append(f"| {_md_escape(clause)} | {count} | `{code}` | {status_label} | {examples} |")
    lines.append("")

    lines.extend(
        [
            "### Phụ lục II",
            "",
            "| Cụm chữ cột 3 (chuẩn hoá) | Số lần | Mã đã gán | Trạng thái "
            "| Ví dụ `dong_id` nếu cần duyệt |",
            "|:--|--:|:--|:--|:--|",
        ]
    )
    for (clause, code, matched), count in sorted(
        pl2.route_clause_stats.items(), key=lambda kv: (-kv[1], kv[0][0])
    ):
        status_label = "Có quy tắc" if matched else "**CẦN DUYỆT**"
        examples = (
            ", ".join(f"`{d}`" for d in pl2.unmapped_route_examples.get(clause, []))
            if not matched
            else "—"
        )
        lines.append(f"| {_md_escape(clause)} | {count} | `{code}` | {status_label} | {examples} |")
    lines.append("")

    # Mục 7: Tỷ lệ khớp hoạt chất và 20 tên không khớp đầu tiên.
    lines.extend(
        [
            "## 7. Tỷ lệ khớp hoạt chất (`DrugResolver` + `anh_xa_thu_cong.yaml`)",
            "",
            "Thứ tự áp: bộ phân giải (`tu_dong`) trước; chưa khớp thì tra "
            "`data/kb_curated/bhyt/anh_xa_thu_cong.yaml` (`chac_chan` hoặc `can_duyet`); "
            "còn lại để rỗng và vào `hang_duyet_hoat_chat.jsonl`.",
            "",
            "| Phụ lục | Tổng dòng | `tu_dong` | `chac_chan` (thủ công) | "
            "`can_duyet` (thủ công) | Còn rỗng |",
            "|:--|--:|--:|--:|--:|--:|",
            f"| Phụ lục I | {res_pl1.total_rows} | "
            f"{res_pl1.certain_rows} ({_pct(res_pl1.certain_rows, res_pl1.total_rows)}) | "
            f"{res_pl1.manual_certain_rows} "
            f"({_pct(res_pl1.manual_certain_rows, res_pl1.total_rows)}) | "
            f"{res_pl1.manual_review_rows} "
            f"({_pct(res_pl1.manual_review_rows, res_pl1.total_rows)}) | "
            f"{res_pl1.empty_rows} ({_pct(res_pl1.empty_rows, res_pl1.total_rows)}) |",
            f"| Phụ lục II | {res_pl2.total_rows} | "
            f"{res_pl2.certain_rows} ({_pct(res_pl2.certain_rows, res_pl2.total_rows)}) | "
            f"{res_pl2.manual_certain_rows} "
            f"({_pct(res_pl2.manual_certain_rows, res_pl2.total_rows)}) | "
            f"{res_pl2.manual_review_rows} "
            f"({_pct(res_pl2.manual_review_rows, res_pl2.total_rows)}) | "
            f"{res_pl2.empty_rows} ({_pct(res_pl2.empty_rows, res_pl2.total_rows)}) |",
            "",
            "### Phân bố `cach_khop` (Phụ lục I – các dòng khớp chắc chắn)",
            "",
            "| `cach_khop` | Số dòng |",
            "|:--|--:|",
        ]
    )
    for method, count in sorted(res_pl1.method_counts.items(), key=lambda kv: (-kv[1], kv[0])):
        lines.append(f"| `{method}` | {count} |")
    lines.append("")

    for label, res in (("Phụ lục I", res_pl1), ("Phụ lục II", res_pl2)):
        unique_empty = sorted(set(res.empty_names))
        lines.append(
            f"### Dòng còn rỗng sau ánh xạ thủ công ({label}: "
            f"{res.empty_rows} dòng, {len(unique_empty)} tên)"
        )
        lines.append("")
        if unique_empty:
            for empty_name in unique_empty:
                lines.append(f"- {_md_escape(empty_name)}")
        else:
            lines.append("Không còn dòng rỗng.")
        lines.append("")

    manual_certain_names = sorted(
        {
            rec["ten_hoat_chat_van_ban"]: [c["hoat_chat_id"] for c in rec["thanh_phan"]]
            for rec in pl1.records
            if rec.get("do_tin_cay_anh_xa") == "chac_chan"
        }.items()
    )
    sample_size = min(30, len(manual_certain_names))
    sample = random.Random(1).sample(manual_certain_names, sample_size)  # noqa: S311
    lines.append(
        f"### Mẫu {sample_size} mục `chac_chan` thủ công để kiểm tay "
        f"(seed 1, từ {len(manual_certain_names)} tên Phụ lục I)"
    )
    lines.append("")
    lines.extend(["| Tên văn bản | Mã hoạt chất |", "|:--|:--|"])
    for sample_name, sample_ids in sorted(sample):
        lines.append(
            f"| {_md_escape(sample_name)} | {', '.join(f'`{hid}`' for hid in sample_ids)} |"
        )
    lines.append("")

    lines.append("### 20 tên không khớp đầu tiên (Phụ lục I)")
    lines.append("")
    if res_pl1.first_unmatched:
        lines.extend(
            [
                "| `dong_id` | STT | Tên hoạt chất | Lý do |",
                "|:--|--:|:--|:--|",
            ]
        )
        for item in res_pl1.first_unmatched[:20]:
            lines.append(
                f"| `{item['dong_id']}` | {item['stt']} | "
                f"{_md_escape(item['ten_hoat_chat_van_ban'])} | {_md_escape(item['ly_do'])} |"
            )
    else:
        lines.append("Không có tên không khớp.")
    lines.append("")

    if res_pl1.ambiguous_samples:
        lines.append("### Mẫu dòng khớp mơ hồ đầu tiên (Phụ lục I, tối đa 20)")
        lines.append("")
        lines.extend(
            [
                "| `dong_id` | STT | Tên hoạt chất | Lý do | Ứng viên |",
                "|:--|--:|:--|:--|:--|",
            ]
        )
        for item in res_pl1.ambiguous_samples[:20]:
            cands = ", ".join(f"`{c}`" for c in item["ung_vien"]) or "—"
            lines.append(
                f"| `{item['dong_id']}` | {item['stt']} | "
                f"{_md_escape(item['ten_hoat_chat_van_ban'])} | "
                f"{_md_escape(item['ly_do'])} | {cands} |"
            )
        lines.append("")

    # Mục 8: Các dòng mẫu in đủ trường để Claude đối chiếu (mục 3.4).
    lines.extend(["## 8. Các dòng mẫu in đủ trường để đối chiếu", ""])
    records_by_stt: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for rec in pl1.records:
        records_by_stt[rec["stt"]].append(rec)

    for stt, label in SAMPLE_STTS:
        matched_rows = records_by_stt.get(stt, [])
        lines.append(f"### STT {stt} – {label} ({len(matched_rows)} dòng)")
        lines.append("")
        if not matched_rows:
            lines.append("*(Không tìm thấy STT này trong Phụ lục I)*")
            lines.append("")
            continue
        for rec in matched_rows:
            lines.append("```json")
            lines.append(json.dumps(rec, ensure_ascii=False, indent=2))
            lines.append("```")
            lines.append("")

    return "\n".join(lines)


def write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    """Ghi danh sách đối tượng JSON ra tệp JSONL với kết thúc dòng LF tất định."""
    content = "\n".join(json.dumps(row, ensure_ascii=False) for row in rows)
    if content:
        content += "\n"
    path.write_text(content, encoding="utf-8", newline="\n")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Phân tích tham số dòng lệnh (--dau_vao, --thu_muc_ra)."""
    parser = argparse.ArgumentParser(
        description="Tách danh mục thuốc BHYT (TT 20/2022/TT-BYT) từ bản HTML đã lưu."
    )
    parser.add_argument(
        "--dau_vao",
        type=Path,
        default=DEFAULT_INPUT,
        help=f"Đường dẫn tệp HTML đầu vào (mặc định: {DEFAULT_INPUT.as_posix()}).",
    )
    parser.add_argument(
        "--thu_muc_ra",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
        help=f"Thư mục ghi tệp trung gian (mặc định: {DEFAULT_OUTPUT_DIR.as_posix()}).",
    )
    return parser.parse_args(argv)


def run_extraction(
    input_path: Path,
    output_dir: Path,
    index_path: Path,
    manual_path: Path = DEFAULT_MANUAL_MAP_PATH,
) -> int:
    """Chạy toàn bộ luồng tách, kiểm an toàn, ánh xạ và xuất báo cáo."""
    if not input_path.is_file():
        print(f"Lỗi: không tìm thấy tệp HTML nguồn tại {input_path}", file=sys.stderr)
        return 1
    if not index_path.is_file():
        print(f"Lỗi: không tìm thấy chỉ mục tra cứu tại {index_path}", file=sys.stderr)
        return 1

    raw_bytes = input_path.read_bytes()
    sha256_hex = hashlib.sha256(raw_bytes).hexdigest()
    sha256_prefix = sha256_hex[:8]
    html_text = raw_bytes.decode("utf-8")

    parser = HTMLTableParser()
    parser.feed(html_text)
    parser.close()

    try:
        pl1_table, pl2_table = find_target_tables(parser.tables)
    except ValueError as err:
        print(f"Lỗi tìm bảng mục tiêu: {err}", file=sys.stderr)
        return 1

    output_dir.mkdir(parents=True, exist_ok=True)

    safety = run_safety_checks(pl1_table, pl2_table)
    if safety.has_violations:
        halt_md = build_safety_halt_report(input_path, sha256_hex, len(raw_bytes), safety)
        (output_dir / "bao_cao_tach.md").write_text(halt_md, encoding="utf-8", newline="\n")
        print(
            f"DỪNG: kiểm an toàn văn bản không đạt ({len(safety.violations)} vi phạm). "
            f"Xem {output_dir / 'bao_cao_tach.md'}.",
            file=sys.stderr,
        )
        return 1

    pl1 = extract_pl1_rows(pl1_table, sha256_prefix)
    pl2 = extract_pl2_rows(pl2_table, sha256_prefix)
    heading_issues = audit_headings(pl1.headings)

    resolver = DrugResolver.from_index(index_path)
    manual: dict[str, ManualEntry] = {}
    ten_inn_by_id: dict[str, str] = {}
    if manual_path.is_file():
        try:
            manual, ten_inn_by_id = load_manual_mapping(manual_path, index_path)
        except ValueError as err:
            print(f"Lỗi tệp ánh xạ thủ công {manual_path}: {err}", file=sys.stderr)
            return 2
    review_queue: list[dict[str, Any]] = []
    res_pl1 = resolve_catalog_rows(resolver, pl1.records, review_queue, manual, ten_inn_by_id)
    res_pl2 = resolve_catalog_rows(resolver, pl2.records, review_queue, manual, ten_inn_by_id)

    counts_ok, count_failures = validate_structural_counts(pl1, pl2)

    write_jsonl(output_dir / "danh_muc_pl1.jsonl", pl1.records)
    write_jsonl(output_dir / "danh_muc_pl2.jsonl", pl2.records)
    write_jsonl(output_dir / "hang_duyet_hoat_chat.jsonl", review_queue)

    report_md = build_full_report(
        input_path=input_path,
        sha256_hex=sha256_hex,
        file_size=len(raw_bytes),
        safety=safety,
        pl1=pl1,
        pl2=pl2,
        heading_issues=heading_issues,
        res_pl1=res_pl1,
        res_pl2=res_pl2,
        counts_ok=counts_ok,
        count_failures=count_failures,
    )
    (output_dir / "bao_cao_tach.md").write_text(report_md, encoding="utf-8", newline="\n")

    if not counts_ok:
        print(
            "Lỗi: kiểm số dòng/cấu trúc không đạt:\n- " + "\n- ".join(count_failures),
            file=sys.stderr,
        )
        return 1

    print(
        f"Đã tách thành công: PL1={len(pl1.records)} dòng "
        f"({len(pl1.note_origin_cells)} ô ghi chú), "
        f"PL2={len(pl2.records)} dòng, hàng duyệt={len(review_queue)} dòng."
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    """Điểm vào CLI."""
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if isinstance(sys.stderr, io.TextIOWrapper):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    args = parse_args(argv)
    return run_extraction(args.dau_vao, args.thu_muc_ra, DEFAULT_INDEX_PATH)


if __name__ == "__main__":
    raise SystemExit(main())
