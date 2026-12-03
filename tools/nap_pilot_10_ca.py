"""Nạp an toàn 10 hồ sơ pilot lên PostgreSQL có snapshot phiên bản & rollback nguyên tử.

Cơ chế bảo vệ:
- Đọc chuỗi kết nối từ biến môi trường (`DATABASE_URL_LOADER` hoặc `DATABASE_URL`),
  tuyệt đối không ghi hay in bí mật/mật khẩu ra màn hình.
- Trước mọi lệnh ghi (`apply`), tự động chụp snapshot toàn bộ `nghiep_vu.*` (kèm SHA-256
  và git commit) lưu vào `data/runtime/db_snapshots/` (đã nằm trong .gitignore).
- Mọi thao tác ghi (`apply`, `rollback-pilot`, `restore`) chạy trong ĐÚNG 1 giao dịch
  PostgreSQL nguyên tử: lỗi bất kỳ ở giữa sẽ tự động ROLLBACK toàn bộ.
- Hỗ trợ 2 chế độ nạp:
    * `--mode append` (mặc định): nạp thêm 10 ca PILOT-01..10 cạnh dữ liệu cũ.
    * `--mode pilot-only`: chụp snapshot bản cũ rồi thay `nghiep_vu.*` bằng đúng 10 ca pilot
      (sau buổi test chỉ cần 1 lệnh `restore <snapshot>` để hoàn nguyên 100%).

Ví dụ dùng:
  uv run python tools/nap_pilot_10_ca.py dry-run
  uv run python tools/nap_pilot_10_ca.py status
  uv run python tools/nap_pilot_10_ca.py backup --tag truoc-pilot
  uv run python tools/nap_pilot_10_ca.py apply --mode append --yes
  uv run python tools/nap_pilot_10_ca.py apply --mode pilot-only --yes
  uv run python tools/nap_pilot_10_ca.py rollback-pilot --yes
  uv run python tools/nap_pilot_10_ca.py restore data/runtime/db_snapshots/<ten_snapshot> --yes
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import psycopg
from psycopg import sql
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.db.engine import identifier, row_values, upsert_statement  # noqa: E402
from app.db.mapping import TABLES, normalize_ingredient  # noqa: E402
from app.db.sources import Batch, add_encounter, add_gold, read_json  # noqa: E402
from tools.kiem_pilot_10_ca import (  # noqa: E402
    PILOT_MOCK_DIR,
    _check_global_batch,
    check_one_case,
)

SNAPSHOT_ROOT = ROOT / "data" / "runtime" / "db_snapshots"
PILOT_SOURCE_PREFIX = "data/mock/pilot_10_ca_nang/"
PILOT_GOLD_PREFIX = "data/gold/pilot_10_ca_nang/"

# Thứ tự cha -> con của toàn bộ 24 bảng nghiệp vụ trong db/schema.sql.
NGHIEP_VU_TABLES: tuple[str, ...] = (
    "nghiep_vu.nguoi_benh",
    "nghiep_vu.dot_dieu_tri",
    "nghiep_vu.di_ung",
    "nghiep_vu.thuoc",
    "nghiep_vu.thuoc_hoat_chat",
    "nghiep_vu.chan_doan",
    "nghiep_vu.sinh_hieu",
    "nghiep_vu.ket_qua_xet_nghiem",
    "nghiep_vu.vi_sinh",
    "nghiep_vu.khang_sinh_do",
    "nghiep_vu.dien_bien",
    "nghiep_vu.y_lenh",
    "nghiep_vu.phieu_dieu_tri",
    "nghiep_vu.phieu_y_lenh",
    "nghiep_vu.chi_tiet_y_lenh",
    "nghiep_vu.lich_dung",
    "nghiep_vu.lan_tham_dinh",
    "nghiep_vu.nhan_dinh",
    "nghiep_vu.nhan_dinh_thuoc",
    "nghiep_vu.can_cu",
    "nghiep_vu.phan_hoi",
    "nghiep_vu.hoi_thoai",
    "nghiep_vu.ket_qua_tham_dinh",
    "nghiep_vu.ket_qua_nhan_dinh",
)


def _git_head_short() -> str:
    """Đọc mã commit hiện tại từ .git/HEAD mà không cần gọi tiến trình con."""
    head_file = ROOT / ".git" / "HEAD"
    if not head_file.is_file():
        return "unknown"
    head = head_file.read_text(encoding="utf-8").strip()
    if head.startswith("ref: "):
        ref_path = ROOT / ".git" / head.removeprefix("ref: ").strip()
        if ref_path.is_file():
            return ref_path.read_text(encoding="utf-8").strip()[:8]
        return "unknown"
    return head[:8] or "unknown"


def _resolve_database_url(url_env: str | None) -> str:
    """Đọc chuỗi kết nối từ biến môi trường; không bao giờ in chuỗi kết nối ra log."""
    candidates = [url_env] if url_env else ["DATABASE_URL_LOADER", "DATABASE_URL"]
    for name in candidates:
        if not name:
            continue
        value = os.environ.get(name, "").strip()
        if value:
            return value
    checked = ", ".join(c for c in candidates if c)
    raise RuntimeError(
        f"Thiếu biến môi trường kết nối DB ({checked}). "
        "Hãy export DATABASE_URL=... trong shell trước khi chạy lệnh."
    )


def _json_default(obj: Any) -> Any:
    if isinstance(obj, (datetime, date)):
        return obj.isoformat()
    raise TypeError(f"Không thể mã hóa JSON kiểu {type(obj).__name__}")


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def build_pilot_batch() -> tuple[Batch, list[str], list[str]]:
    """Kiểm định 10 ca pilot và dựng Batch sẵn sàng nạp (chưa kết nối DB)."""
    scenarios = read_json(PILOT_MOCK_DIR / "_kich_ban.json")["kich_ban"]
    by_id = {s["id"]: s for s in scenarios}
    seen_pdt: set[str] = set()
    loaded: list[tuple[Path, dict[str, Any]]] = []
    errors: list[str] = []

    for pid in sorted(by_id):
        case_errs, data = check_one_case(pid, by_id[pid], seen_pdt)
        if case_errs:
            errors.extend(f"{pid}: {e}" for e in case_errs)
        if data is not None:
            loaded.append((PILOT_MOCK_DIR / f"{pid}.json", data))

    if loaded:
        errors.extend(_check_global_batch(loaded))

    batch = Batch(tuple(name for name in TABLES if name.startswith("nghiep_vu.")))
    batch.tables.add("tri_thuc.hoat_chat")
    seen_hc: set[str] = set()
    seen_drugs: set[str] = set()
    pilot_case_ids: list[str] = []

    for path, case in loaded:
        src = path.relative_to(ROOT).as_posix()
        pilot_case_ids.append(case["ho_so_id"])
        for hc in case.get("danh_muc_hoat_chat", []):
            hid = normalize_ingredient(hc["hoat_chat_id"])
            if hid not in seen_hc:
                batch.add(
                    "tri_thuc.hoat_chat",
                    {**hc, "hoat_chat_id": hid, "can_duyet": True},
                    src,
                )
                seen_hc.add(hid)
        patient = case["nguoi_benh"]
        pid = patient["nguoi_benh_id"]
        batch.add(
            "nghiep_vu.nguoi_benh",
            {
                **patient,
                **case.get("hanh_chinh", {}),
                "tinh_trang_di_ung": case["tinh_trang_di_ung"],
            },
            src,
        )
        for du in case.get("di_ung", []):
            batch.add("nghiep_vu.di_ung", {**du, "nguoi_benh_id": pid}, src)
        for drug in case.get("danh_muc_thuoc", []):
            tid = drug["thuoc_id"]
            if tid not in seen_drugs:
                seen_drugs.add(tid)
                batch.add("nghiep_vu.thuoc", drug, src)
                for tp in drug.get("thanh_phan", []):
                    batch.add(
                        "nghiep_vu.thuoc_hoat_chat",
                        {
                            **tp,
                            "hoat_chat_id": normalize_ingredient(tp["hoat_chat_id"]),
                            "thuoc_id": tid,
                        },
                        src,
                    )
        focus_id = case["y_lenh_trong_tam"]
        summary = (case["dot_dieu_tri"][-1].get("tom_tat") or "")[:200]
        for dot in case["dot_dieu_tri"]:
            enc = {
                **dot,
                "y_lenh": [
                    {
                        **yl,
                        "ca_id": case["ho_so_id"] if yl["y_lenh_id"] == focus_id else None,
                        "mo_ta_ngan": summary if yl["y_lenh_id"] == focus_id else None,
                    }
                    for yl in dot["y_lenh"]
                ],
            }
            add_encounter(batch, enc, pid, src, new_format=True)
        add_gold(batch, path, ROOT, focus_id)

    if batch.rejected:
        errors.extend(f"reject {r.bang}: {r.ly_do}" for r in batch.rejected)
    if batch.orphans():
        errors.extend(f"orphan: {o}" for o in batch.orphans())
    return batch, pilot_case_ids, errors


def _table_column_types(
    cursor: psycopg.Cursor[Any],
    full_table: str,
) -> dict[str, str]:
    schema, table = full_table.split(".", 1)
    cursor.execute(
        """
        SELECT column_name, data_type
        FROM information_schema.columns
        WHERE table_schema = %s AND table_name = %s
        ORDER BY ordinal_position
        """,
        (schema, table),
    )
    return {row["column_name"]: row["data_type"] for row in cursor.fetchall()}


def take_snapshot(
    connection: psycopg.Connection[Any],
    tag: str,
) -> tuple[Path, dict[str, Any]]:
    """Chụp snapshot toàn bộ 24 bảng nghiep_vu.* + dòng pilot của tri_thuc.hoat_chat."""
    ts = datetime.now(UTC).strftime("%Y%m%d-%H%M%SZ")
    safe_tag = "".join(ch if (ch.isalnum() or ch in "-_") else "-" for ch in tag).strip("-")
    snap_name = f"snap-{ts}-{safe_tag}" if safe_tag else f"snap-{ts}"
    snap_dir = SNAPSHOT_ROOT / snap_name
    snap_dir.mkdir(parents=True, exist_ok=False)

    manifest: dict[str, Any] = {
        "version": 1,
        "snapshot_name": snap_name,
        "created_at_utc": ts,
        "git_head": _git_head_short(),
        "tag": tag,
        "tables": {},
    }

    with connection.transaction(), connection.cursor(row_factory=dict_row) as cursor:
        cursor.execute("SET TRANSACTION READ ONLY")
        for full_table in NGHIEP_VU_TABLES:
            cursor.execute(sql.SQL("SELECT * FROM {}").format(identifier(full_table)))
            rows = cursor.fetchall()
            out_file = snap_dir / f"{full_table}.jsonl"
            with out_file.open("w", encoding="utf-8") as fh:
                for row in rows:
                    fh.write(json.dumps(row, ensure_ascii=False, default=_json_default) + "\n")
            manifest["tables"][full_table] = {
                "file": out_file.name,
                "row_count": len(rows),
                "sha256": _sha256_file(out_file),
            }

        # Lưu thêm các hoạt chất ngoài KB do pilot thêm (nếu có)
        cursor.execute(
            "SELECT * FROM tri_thuc.hoat_chat WHERE nguon_tep LIKE %s",
            (f"{PILOT_SOURCE_PREFIX}%",),
        )
        hc_rows = cursor.fetchall()
        hc_file = snap_dir / "tri_thuc.hoat_chat.pilot.jsonl"
        with hc_file.open("w", encoding="utf-8") as fh:
            for row in hc_rows:
                fh.write(json.dumps(row, ensure_ascii=False, default=_json_default) + "\n")
        manifest["pilot_extra_hoat_chat"] = {
            "file": hc_file.name,
            "row_count": len(hc_rows),
            "sha256": _sha256_file(hc_file),
        }

    manifest_path = snap_dir / "manifest.json"
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return snap_dir, manifest


def verify_snapshot_integrity(snap_dir: Path) -> dict[str, Any]:
    """Xác minh toàn bộ SHA-256 và số dòng trong snapshot trước khi khôi phục."""
    manifest_path = snap_dir / "manifest.json"
    if not manifest_path.is_file():
        raise FileNotFoundError(f"Không tìm thấy manifest.json trong {snap_dir}")
    manifest = read_json(manifest_path)
    for full_table, meta in manifest["tables"].items():
        fpath = snap_dir / meta["file"]
        if not fpath.is_file():
            raise FileNotFoundError(f"Thiếu tệp snapshot {fpath}")
        actual_sha = _sha256_file(fpath)
        if actual_sha != meta["sha256"]:
            raise ValueError(f"Sai SHA-256 cho {full_table} ({fpath.name})")
        line_count = sum(1 for line in fpath.open(encoding="utf-8") if line.strip())
        if line_count != meta["row_count"]:
            raise ValueError(
                f"Lệch số dòng cho {full_table}: file={line_count}, manifest={meta['row_count']}"
            )
    return manifest


def restore_snapshot(connection: psycopg.Connection[Any], snap_dir: Path) -> dict[str, int]:
    """Khôi phục nguyên tử toàn bộ 24 bảng nghiep_vu.* từ snapshot đã xác minh SHA-256."""
    manifest = verify_snapshot_integrity(snap_dir)
    restored_counts: dict[str, int] = {}

    with connection.transaction(), connection.cursor(row_factory=dict_row) as cursor:
        cursor.execute("SET CONSTRAINTS ALL DEFERRED")

        # Nếu snapshot có hoạt chất pilot mở rộng, đảm bảo tồn tại trong tri_thuc.hoat_chat trước
        extra_hc = manifest.get("pilot_extra_hoat_chat")
        if extra_hc and extra_hc.get("row_count", 0) > 0:
            hc_path = snap_dir / extra_hc["file"]
            col_types = _table_column_types(cursor, "tri_thuc.hoat_chat")
            for line in hc_path.open(encoding="utf-8"):
                if not line.strip():
                    continue
                row = json.loads(line)
                cols = [c for c in row if c in col_types]
                vals = [
                    Jsonb(row[c]) if col_types[c] == "jsonb" and row[c] is not None else row[c]
                    for c in cols
                ]
                stmt = sql.SQL("INSERT INTO {} ({}) VALUES ({}) ON CONFLICT DO NOTHING").format(
                    identifier("tri_thuc.hoat_chat"),
                    sql.SQL(", ").join(map(sql.Identifier, cols)),
                    sql.SQL(", ").join(sql.Placeholder() for _ in cols),
                )
                cursor.execute(stmt, vals)

        # Xóa toàn bộ dữ liệu nghiep_vu.* theo thứ tự con -> cha
        for full_table in reversed(NGHIEP_VU_TABLES):
            cursor.execute(sql.SQL("DELETE FROM {}").format(identifier(full_table)))

        # Nạp lại dữ liệu từ snapshot theo thứ tự cha -> con
        for full_table in NGHIEP_VU_TABLES:
            meta = manifest["tables"][full_table]
            fpath = snap_dir / meta["file"]
            col_types = _table_column_types(cursor, full_table)
            inserted = 0
            for line in fpath.open(encoding="utf-8"):
                if not line.strip():
                    continue
                row = json.loads(line)
                cols = [c for c in row if c in col_types]
                vals = [
                    Jsonb(row[c]) if col_types[c] == "jsonb" and row[c] is not None else row[c]
                    for c in cols
                ]
                stmt = sql.SQL("INSERT INTO {} ({}) VALUES ({})").format(
                    identifier(full_table),
                    sql.SQL(", ").join(map(sql.Identifier, cols)),
                    sql.SQL(", ").join(sql.Placeholder() for _ in cols),
                )
                cursor.execute(stmt, vals)
                inserted += 1
            if inserted != meta["row_count"]:
                raise RuntimeError(
                    f"Lệch số dòng khi khôi phục {full_table}: {inserted} != {meta['row_count']}"
                )
            restored_counts[full_table] = inserted

        # Đồng bộ lại sequence cho nghiep_vu.hoi_thoai(id)
        cursor.execute(
            """
            SELECT setval(
                pg_get_serial_sequence('nghiep_vu.hoi_thoai', 'id'),
                COALESCE((SELECT MAX(id) FROM nghiep_vu.hoi_thoai), 1),
                (SELECT COUNT(*) > 0 FROM nghiep_vu.hoi_thoai)
            )
            """
        )

    return restored_counts


def apply_pilot(
    connection: psycopg.Connection[Any],
    batch: Batch,
    mode: str,
) -> dict[str, int]:
    """Nạp 10 ca pilot trong 1 giao dịch nguyên tử (append hoặc pilot-only)."""
    written: dict[str, int] = {}
    with connection.transaction(), connection.cursor() as cursor:
        cursor.execute("SET CONSTRAINTS ALL DEFERRED")

        if mode == "pilot-only":
            for full_table in reversed(NGHIEP_VU_TABLES):
                cursor.execute(sql.SQL("DELETE FROM {}").format(identifier(full_table)))

        # 1. Nạp hoạt chất bổ sung (chỉ thêm nếu chưa có, KHÔNG ghi đè KB 54 hoạt chất chuẩn)
        hc_table = TABLES["tri_thuc.hoat_chat"]
        hc_cols = hc_table.column_names
        hc_stmt = sql.SQL(
            "INSERT INTO {} ({}) VALUES ({}) ON CONFLICT (hoat_chat_id) DO NOTHING"
        ).format(
            identifier(hc_table.name),
            sql.SQL(", ").join(map(sql.Identifier, hc_cols)),
            sql.SQL(", ").join(sql.Placeholder() for _ in hc_cols),
        )
        hc_rows = batch.rows["tri_thuc.hoat_chat"]
        if hc_rows:
            cursor.executemany(hc_stmt, (row_values(hc_table, r) for r in hc_rows))
        written["tri_thuc.hoat_chat"] = len(hc_rows)

        # 2. Upsert toàn bộ bảng nghiep_vu.* theo đúng thứ tự TABLES
        for name, table in TABLES.items():
            if not name.startswith("nghiep_vu."):
                continue
            rows = batch.rows[name]
            if not rows:
                continue
            cursor.executemany(upsert_statement(table), (row_values(table, r) for r in rows))
            written[name] = len(rows)

    return written


def rollback_pilot_only(
    connection: psycopg.Connection[Any],
    dry_run: bool,
) -> dict[str, int]:
    """Gỡ sạch riêng dữ liệu PILOT-01..10 khỏi DB, giữ nguyên các ca cũ."""
    deleted: dict[str, int] = {}
    like_mock = f"{PILOT_SOURCE_PREFIX}%"
    like_gold = f"{PILOT_GOLD_PREFIX}%"

    with connection.transaction(), connection.cursor() as cursor:
        if dry_run:
            cursor.execute("SET TRANSACTION READ ONLY")

        # Tập khóa chính của các ca pilot
        cursor.execute(
            "SELECT DISTINCT ca_id FROM nghiep_vu.y_lenh "
            "WHERE ca_id LIKE 'PILOT-%' OR nguon_tep LIKE %s",
            (like_mock,),
        )
        pilot_ca_ids = [r[0] for r in cursor.fetchall() if r[0]]

        # 1. Bảng vận hành phát sinh theo ca_id
        op_queries: list[tuple[str, sql.SQL, tuple[Any, ...]]] = [
            (
                "nghiep_vu.ket_qua_nhan_dinh",
                sql.SQL(
                    "ket_qua_id IN (SELECT ket_qua_id FROM nghiep_vu.ket_qua_tham_dinh "
                    "WHERE ca_id = ANY(%s))"
                ),
                (pilot_ca_ids,),
            ),
            ("nghiep_vu.ket_qua_tham_dinh", sql.SQL("ca_id = ANY(%s)"), (pilot_ca_ids,)),
            ("nghiep_vu.hoi_thoai", sql.SQL("ca_id = ANY(%s)"), (pilot_ca_ids,)),
            (
                "nghiep_vu.phan_hoi",
                sql.SQL("ca_id = ANY(%s) OR nguon_tep LIKE %s"),
                (pilot_ca_ids, like_mock),
            ),
        ]
        for tbl, where_expr, params in op_queries:
            verb = (
                sql.SQL("SELECT COUNT(*) FROM {} WHERE ")
                if dry_run
                else sql.SQL("DELETE FROM {} WHERE ")
            )
            cursor.execute(verb.format(identifier(tbl)) + where_expr, params)
            deleted[tbl] = int(cursor.fetchone()[0]) if dry_run else cursor.rowcount

        # 2. Các bảng dữ liệu nguồn & gold có cột nguon_tep theo thứ tự con -> cha
        source_tables = [
            t
            for t in reversed(NGHIEP_VU_TABLES)
            if t
            not in {
                "nghiep_vu.ket_qua_nhan_dinh",
                "nghiep_vu.ket_qua_tham_dinh",
                "nghiep_vu.hoi_thoai",
                "nghiep_vu.phan_hoi",
            }
        ]
        src_where = sql.SQL("nguon_tep LIKE %s OR nguon_tep LIKE %s")
        for tbl in source_tables:
            params = (like_mock, like_gold)
            verb = (
                sql.SQL("SELECT COUNT(*) FROM {} WHERE ")
                if dry_run
                else sql.SQL("DELETE FROM {} WHERE ")
            )
            cursor.execute(verb.format(identifier(tbl)) + src_where, params)
            deleted[tbl] = int(cursor.fetchone()[0]) if dry_run else cursor.rowcount

        # 3. Xóa hoạt chất bổ sung của pilot nếu không còn bảng nào tham chiếu
        hc_where = sql.SQL(
            "nguon_tep LIKE %s "
            "AND hoat_chat_id NOT IN (SELECT hoat_chat_id FROM nghiep_vu.thuoc_hoat_chat) "
            "AND hoat_chat_id NOT IN ("
            "  SELECT hoat_chat_id FROM nghiep_vu.di_ung WHERE hoat_chat_id IS NOT NULL"
            ") "
            "AND hoat_chat_id NOT IN (SELECT hoat_chat_id FROM nghiep_vu.khang_sinh_do)"
        )
        hc_verb = (
            sql.SQL("SELECT COUNT(*) FROM tri_thuc.hoat_chat WHERE ")
            if dry_run
            else sql.SQL("DELETE FROM tri_thuc.hoat_chat WHERE ")
        )
        cursor.execute(hc_verb + hc_where, (like_mock,))
        deleted["tri_thuc.hoat_chat"] = int(cursor.fetchone()[0]) if dry_run else cursor.rowcount

    return deleted


def show_status(connection: psycopg.Connection[Any]) -> None:
    """In trạng thái chỉ đọc của DB hiện tại và các snapshot cục bộ sẵn có."""
    with connection.transaction(), connection.cursor() as cursor:
        cursor.execute("SET TRANSACTION READ ONLY")
        cursor.execute("SELECT COUNT(*) FROM nghiep_vu.y_lenh WHERE ca_id IS NOT NULL")
        total_cases = int(cursor.fetchone()[0])
        cursor.execute("SELECT COUNT(*) FROM nghiep_vu.y_lenh WHERE ca_id LIKE 'PILOT-%'")
        pilot_cases = int(cursor.fetchone()[0])
        cursor.execute("SELECT COUNT(*) FROM nghiep_vu.nguoi_benh")
        patients = int(cursor.fetchone()[0])
        cursor.execute("SELECT COUNT(*) FROM nghiep_vu.phan_hoi")
        feedbacks = int(cursor.fetchone()[0])
        cursor.execute("SELECT COUNT(*) FROM nghiep_vu.hoi_thoai")
        chats = int(cursor.fetchone()[0])

    print("=== TRẠNG THÁI CSDL HIỆN TẠI (CHỈ ĐỌC) ===")
    print(f"- Tổng ca bệnh (y_lenh có ca_id): {total_cases} (trong đó PILOT: {pilot_cases})")
    print(f"- Người bệnh: {patients} | Phản hồi: {feedbacks} | Hội thoại: {chats}")
    if patients == 0:
        print("CẢNH BÁO: Đọc được 0 người bệnh — kiểm tra xem tài khoản DB đã có RLS policy chưa!")
    print("\n=== DANH SÁCH SNAPSHOT CỤC BỘ ===")
    if not SNAPSHOT_ROOT.exists():
        print("(Chưa có snapshot nào trong data/runtime/db_snapshots/)")
        return
    snaps = sorted(p for p in SNAPSHOT_ROOT.iterdir() if p.is_dir())
    if not snaps:
        print("(Chưa có snapshot nào)")
        return
    for snap in snaps:
        mpath = snap / "manifest.json"
        if mpath.is_file():
            m = read_json(mpath)
            nb = m["tables"].get("nghiep_vu.nguoi_benh", {}).get("row_count", "?")
            print(f"- {snap.relative_to(ROOT)} | git={m.get('git_head')} | nguoi_benh={nb}")
        else:
            print(f"- {snap.relative_to(ROOT)} (thiếu manifest.json)")


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        description="Nạp an toàn 10 hồ sơ pilot lên PostgreSQL có snapshot & rollback nguyên tử"
    )
    ap.add_argument(
        "--url-env",
        default=None,
        help="Tên biến môi trường chuỗi kết nối (mặc định DATABASE_URL_LOADER rồi DATABASE_URL)",
    )
    sub = ap.add_subparsers(dest="command", required=True)

    sub.add_parser("dry-run", help="Kiểm tra 10 ca và đếm số dòng sẽ nạp (không kết nối DB)")
    sub.add_parser("status", help="Xem trạng thái DB (chỉ đọc) và danh sách snapshot cục bộ")

    bkp = sub.add_parser("backup", help="Chụp snapshot toàn bộ nghiep_vu.* (chỉ đọc)")
    bkp.add_argument("--tag", default="manual", help="Nhãn gợi nhớ cho snapshot")

    app_cmd = sub.add_parser("apply", help="Tự động backup rồi nạp 10 ca pilot trong 1 giao dịch")
    app_cmd.add_argument(
        "--mode",
        choices=("append", "pilot-only"),
        default="append",
        help="append: thêm 10 ca cạnh bản cũ; pilot-only: thay toàn bộ bằng đúng 10 ca pilot",
    )
    app_cmd.add_argument("--tag", default="pre-pilot", help="Nhãn cho snapshot tự động trước nạp")
    app_cmd.add_argument("--yes", action="store_true", help="Xác nhận thực thi ghi lên DB")
    app_cmd.add_argument(
        "--allow-empty-backup",
        action="store_true",
        help="Cho phép pilot-only ngay cả khi snapshot đọc được 0 người bệnh",
    )

    rb = sub.add_parser("rollback-pilot", help="Gỡ sạch riêng 10 ca PILOT-01..10, giữ nguyên ca cũ")
    rb.add_argument("--dry-run", action="store_true", help="Chỉ đếm dòng sẽ xóa, không xóa thật")
    rb.add_argument("--yes", action="store_true", help="Xác nhận thực thi xóa riêng 10 ca pilot")

    rst = sub.add_parser("restore", help="Khôi phục nguyên trạng nghiep_vu.* từ 1 thư mục snapshot")
    rst.add_argument("snapshot_dir", type=Path, help="Đường dẫn thư mục snapshot cần khôi phục")
    rst.add_argument("--yes", action="store_true", help="Xác nhận ghi đè khôi phục từ snapshot")
    return ap


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")
    args = build_parser().parse_args(argv)

    if args.command == "dry-run":
        batch, case_ids, errors = build_pilot_batch()
        if errors:
            print("LỖI kiểm định trước khi nạp:")
            for e in errors:
                print(f"  - {e}")
            return 1
        print(f"Đã kiểm định {len(case_ids)} ca pilot ({', '.join(case_ids)}): 0 lỗi.")
        print("Số dòng sẽ nạp theo bảng:")
        for name in ("tri_thuc.hoat_chat", *NGHIEP_VU_TABLES):
            count = len(batch.rows.get(name, []))
            if count:
                print(f"  - {name}: {count}")
        print("DRY-RUN: không mở kết nối cơ sở dữ liệu.")
        return 0

    if args.command == "apply" and not args.yes:
        print(
            f"Từ chối: cần truyền --yes để thực thi `apply --mode {args.mode}`. "
            "Hãy chạy `dry-run` trước để xem chi tiết."
        )
        return 2
    if args.command == "rollback-pilot" and not args.dry_run and not args.yes:
        print("Từ chối: cần --yes (hoặc chạy --dry-run để xem trước số dòng sẽ xóa).")
        return 2
    if args.command == "restore" and not args.yes:
        print("Từ chối: cần --yes để khôi phục snapshot lên DB.")
        return 2

    url = _resolve_database_url(args.url_env)

    if args.command == "status":
        with psycopg.connect(
            url,
            connect_timeout=10,
            autocommit=True,
            options="-c default_transaction_read_only=on",
        ) as conn:
            show_status(conn)
        return 0

    if args.command == "backup":
        with psycopg.connect(
            url,
            connect_timeout=10,
            autocommit=True,
            options="-c default_transaction_read_only=on",
        ) as conn:
            snap_dir, manifest = take_snapshot(conn, args.tag)
        nb = manifest["tables"]["nghiep_vu.nguoi_benh"]["row_count"]
        print(f"Đã tạo snapshot tại: {snap_dir.relative_to(ROOT)} (nguoi_benh={nb})")
        if nb == 0:
            print("CẢNH BÁO: Snapshot có 0 người bệnh — kiểm tra lại RLS policy của tài khoản DB!")
        return 0

    if args.command == "apply":
        batch, case_ids, errors = build_pilot_batch()
        if errors:
            print("Dừng trước khi kết nối DB vì nguồn pilot có lỗi:")
            for e in errors:
                print(f"  - {e}")
            return 1
        with psycopg.connect(url, connect_timeout=10, autocommit=True) as conn:
            snap_dir, manifest = take_snapshot(conn, f"{args.tag}-{args.mode}")
            nb_before = manifest["tables"]["nghiep_vu.nguoi_benh"]["row_count"]
            rel_snap = snap_dir.relative_to(ROOT)
            print(f"[1/2] Đã tự động chụp snapshot: {rel_snap} (nguoi_benh={nb_before})")
            if args.mode == "pilot-only" and nb_before == 0 and not args.allow_empty_backup:
                print(
                    "DỪNG AN TOÀN: Chế độ pilot-only nhưng đọc được 0 người bệnh khi backup "
                    "(nghi thiếu RLS policy). Không ghi DB. Truyền --allow-empty-backup nếu cố ý."
                )
                return 2
            written = apply_pilot(conn, batch, args.mode)
            print(f"[2/2] Đã nạp xong {len(case_ids)} ca pilot (chế độ: {args.mode}):")
            for tbl, cnt in written.items():
                print(f"  - {tbl}: {cnt}")
            print("\nĐể hoàn nguyên về bản cũ trước lúc nạp, chạy:")
            print(f"  uv run python tools/nap_pilot_10_ca.py restore {rel_snap} --yes")
        return 0

    if args.command == "rollback-pilot":
        with psycopg.connect(url, connect_timeout=10, autocommit=True) as conn:
            deleted = rollback_pilot_only(conn, dry_run=args.dry_run)
        action = "Sẽ xóa (DRY-RUN)" if args.dry_run else "Đã xóa"
        print(f"{action} dữ liệu PILOT-01..10:")
        for tbl, cnt in deleted.items():
            if cnt:
                print(f"  - {tbl}: {cnt}")
        return 0

    if args.command == "restore":
        snap_dir = args.snapshot_dir
        if not snap_dir.is_absolute():
            snap_dir = ROOT / snap_dir
        verify_snapshot_integrity(snap_dir)
        with psycopg.connect(url, connect_timeout=10, autocommit=True) as conn:
            safety_dir, _ = take_snapshot(conn, "pre-restore")
            rel_safety = safety_dir.relative_to(ROOT)
            print(f"[1/2] Đã chụp snapshot an toàn trước khi khôi phục: {rel_safety}")
            restored = restore_snapshot(conn, snap_dir)
        print(f"[2/2] Đã khôi phục thành công từ {snap_dir.relative_to(ROOT)}:")
        for tbl, cnt in restored.items():
            if cnt:
                print(f"  - {tbl}: {cnt}")
        return 0

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
