"""Sinh đề xuất ứng viên hoạt chất cho các dòng danh mục BHYT chưa khớp.

Chỉ đọc: hang_duyet_hoat_chat.jsonl và tra_cuu.sqlite. In ra console; không ghi tệp.
Con người (hoặc Claude) xem rồi mới điền data/kb_curated/bhyt/anh_xa_thu_cong.yaml.
"""

import difflib
import io
import json
import re
import sqlite3
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INDEX = ROOT / "data/kb_curated/tra_cuu/tra_cuu.sqlite"
QUEUE = ROOT / "data/kb_staging/bhyt/hang_duyet_hoat_chat.jsonl"


def fold(text: str) -> str:
    """Bỏ dấu, hạ chữ thường, chỉ giữ chữ và số."""
    text = text.replace("đ", "d").replace("Đ", "D")
    text = unicodedata.normalize("NFKD", text)
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return re.sub(r"[^a-z0-9]", "", text.lower())


def segments(name: str) -> list[str]:
    """Tách theo '+' rồi bỏ phần trong ngoặc."""
    out = []
    for part in name.split("+"):
        base = re.sub(r"\(.*?\)", "", part).strip()
        out.append(base or part.strip())
    return out


def main() -> int:
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    con = sqlite3.connect(INDEX)
    keys: dict[str, set[str]] = {}
    for hid, inn, viet in con.execute("select hoat_chat_id, ten_inn, ten_viet from hoat_chat"):
        for label in (hid, inn, viet):
            if label:
                keys.setdefault(fold(label), set()).add(hid)
    for key, hid in con.execute("select khoa_chuan_hoa, hoat_chat_id from dong_nghia"):
        keys.setdefault(fold(key), set()).add(hid)
    key_list = list(keys)
    seen: set[str] = set()
    for line in QUEUE.read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        name = row["ten_hoat_chat_van_ban"]
        if name in seen:
            continue
        seen.add(name)
        print(f"## {name}")
        for seg in segments(name):
            folded = fold(seg)
            if not folded:
                continue
            scored = difflib.get_close_matches(folded, key_list, n=3, cutoff=0.72)
            shown = [f"{k}->{sorted(keys[k])}" for k in scored]
            print(f"   - {seg!r}: {shown}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
