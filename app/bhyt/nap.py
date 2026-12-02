"""Lệnh nạp danh mục BHYT từ tệp JSONL của B1 ra tệp chuẩn hoá hoặc PostgreSQL."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sqlite3
import sys
from collections.abc import Collection, Mapping, Sequence
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any

import psycopg
from psycopg.types.json import Jsonb
from pydantic import ValidationError

from app.bhyt.models import BanGhiDanhMucBHYT
from app.bhyt.store import default_van_ban, load_quy_dinh_chung_yaml
from app.bhyt.tieu_chi import TieuChiError, load_tieu_chi_dir, merge_tieu_chi
from app.config.settings import get_secret, load_settings, loader_database_url
from app.core.errors import ConfigError

_ROOT = Path(__file__).resolve().parents[2]

_SQL_VALID_HOAT_CHAT_DB = "SELECT hoat_chat_id FROM tri_thuc.tra_cuu_hoat_chat"
_SQL_VALID_HOAT_CHAT_SQLITE = "SELECT hoat_chat_id FROM hoat_chat"

_SQL_UPSERT_VAN_BAN = (
    "INSERT INTO tri_thuc.bhyt_van_ban ("
    "van_ban_id, so_hieu, loai, ngay_ky, hieu_luc_tu, hieu_luc_den, "
    "nguon_lay, sha256, ngay_lay, dang_dung"
    ") VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
    "ON CONFLICT (van_ban_id) DO UPDATE SET "
    "so_hieu = EXCLUDED.so_hieu, "
    "loai = EXCLUDED.loai, "
    "ngay_ky = EXCLUDED.ngay_ky, "
    "hieu_luc_tu = EXCLUDED.hieu_luc_tu, "
    "hieu_luc_den = EXCLUDED.hieu_luc_den, "
    "nguon_lay = EXCLUDED.nguon_lay, "
    "sha256 = EXCLUDED.sha256, "
    "ngay_lay = EXCLUDED.ngay_lay, "
    "dang_dung = EXCLUDED.dang_dung, "
    "nap_luc = now()"
)
_SQL_DELETE_HOAT_CHAT = (
    "DELETE FROM tri_thuc.bhyt_danh_muc_hoat_chat "
    "WHERE dong_id IN ("
    "SELECT dong_id FROM tri_thuc.bhyt_danh_muc_dong WHERE van_ban_id = %s"
    ")"
)
_SQL_DELETE_TIEU_CHI = (
    "DELETE FROM tri_thuc.bhyt_tieu_chi "
    "WHERE dong_id IN ("
    "SELECT dong_id FROM tri_thuc.bhyt_danh_muc_dong WHERE van_ban_id = %s"
    ")"
)
_SQL_DELETE_DONG = "DELETE FROM tri_thuc.bhyt_danh_muc_dong WHERE van_ban_id = %s"
_SQL_INSERT_DONG = (
    "INSERT INTO tri_thuc.bhyt_danh_muc_dong ("
    "dong_id, van_ban_id, phu_luc, stt, thu_tu_dong, nhom_tac_dung, "
    "ten_hoat_chat_van_ban, la_phoi_hop, dang_thay_the, thanh_phan_thieu, "
    "duong_dung_van_ban, nhom_duong_dung, dang_dung, don_vi, noi_dung_cho_phep, "
    "ty_le_thanh_toan, co_ty_le_theo_nhanh, ty_le_cac_gia_tri, ghi_chu_nguyen_van, "
    "ghi_chu_dung_chung, can_hoi_chan, bieu_thuc_dieu_kien, ma_dung_chung, "
    "trang_pdf_vbhn15, do_tin_cay_trich, trang_thai, nguoi_duyet, "
    "nguon_ban_ghi_ids, phien_ban, nguon_tep"
    ") VALUES ("
    "%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, "
    "%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s"
    ")"
)
_SQL_INSERT_HOAT_CHAT = (
    "INSERT INTO tri_thuc.bhyt_danh_muc_hoat_chat ("
    "dong_id, hoat_chat_id, ten, cach_khop, do_tin_cay_anh_xa, thu_tu"
    ") VALUES (%s, %s, %s, %s, %s, %s)"
)
_SQL_INSERT_TIEU_CHI = (
    "INSERT INTO tri_thuc.bhyt_tieu_chi ("
    "tieu_chi_id, dong_id, loai, mo_ta, doan_nguyen_van, tham_so, "
    "may_kiem_duoc, nguon_bang_chung, trang_thai"
    ") VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)"
)
_SQL_DELETE_QUY_DINH = "DELETE FROM tri_thuc.bhyt_quy_dinh_chung"
_SQL_INSERT_QUY_DINH = (
    "INSERT INTO tri_thuc.bhyt_quy_dinh_chung ("
    "ma, thu_tu, noi_dung, can_cu, ap_dung, van_ban_id, nguon_tep"
    ") VALUES (%s, %s, %s, %s, %s, %s, %s)"
)


class NapBhytError(ValueError):
    """Lỗi dữ liệu đầu vào hoặc tham số khi nạp danh mục BHYT."""


@dataclass(frozen=True)
class SkippedRow:
    """Thông tin một dòng bị bỏ qua do chứa mã hoạt chất không có trong tra_cuu_hoat_chat."""

    dong_id: str
    nguon_tep: str
    ma_hoat_chat_la: tuple[str, ...]


@dataclass(frozen=True)
class PreparedBhytBatch:
    """Kết quả đọc, kiểm định dạng và lọc mã hoạt chất từ nguồn JSONL."""

    hop_le: list[BanGhiDanhMucBHYT]
    bi_bo: list[SkippedRow]
    tong_doc: int


def collect_source_files(nguon: Path) -> list[Path]:
    """Lấy danh sách tệp JSONL danh mục từ một tệp đơn hoặc thư mục staging."""
    if nguon.is_file():
        return [nguon]
    if nguon.is_dir():
        files = sorted(path for path in nguon.glob("danh_muc*.jsonl") if path.is_file())
        if not files:
            raise NapBhytError(f"Không tìm thấy tệp danh_muc*.jsonl trong thư mục: {nguon}")
        return files
    raise NapBhytError(f"Không tìm thấy nguồn danh mục BHYT: {nguon}")


def load_valid_hoat_chat_ids_from_sqlite(tra_cuu_path: Path) -> set[str]:
    """Đọc tập `hoat_chat_id` hợp lệ từ tệp `tra_cuu.sqlite` ở chế độ chỉ đọc."""
    if not tra_cuu_path.is_file():
        raise NapBhytError(f"Thiếu tệp chỉ mục tra cứu hoạt chất: {tra_cuu_path}")
    uri = f"{tra_cuu_path.resolve().as_uri()}?mode=ro"
    try:
        with closing(sqlite3.connect(uri, uri=True)) as db:
            return {str(row[0]) for row in db.execute(_SQL_VALID_HOAT_CHAT_SQLITE)}
    except sqlite3.Error as exc:
        raise NapBhytError(
            f"Không đọc được chỉ mục hoạt chất {tra_cuu_path.name}: {type(exc).__name__}"
        ) from exc


def load_valid_hoat_chat_ids_from_db(conn: Any) -> set[str]:
    """Đọc tập `hoat_chat_id` hợp lệ từ `tri_thuc.tra_cuu_hoat_chat` trên PostgreSQL."""
    rows = conn.execute(_SQL_VALID_HOAT_CHAT_DB).fetchall()
    result: set[str] = set()
    for row in rows:
        if isinstance(row, Mapping):
            result.add(str(row["hoat_chat_id"]))
        else:
            result.add(str(row[0]))
    return result


def prepare_bhyt_batch(
    nguon: Path,
    valid_hoat_chat_ids: Collection[str],
) -> PreparedBhytBatch:
    """Đọc JSONL của B1, kiểm Pydantic và loại dòng có `hoat_chat_id` lạ."""
    valid_set = set(valid_hoat_chat_ids)
    files = collect_source_files(nguon)
    accepted: list[BanGhiDanhMucBHYT] = []
    skipped: list[SkippedRow] = []
    seen_dong_ids: set[str] = set()
    total_read = 0

    for path in files:
        text = path.read_text(encoding="utf-8")
        for line_no, raw_line in enumerate(text.splitlines(), start=1):
            stripped = raw_line.strip()
            if not stripped:
                continue
            total_read += 1
            try:
                raw_obj = json.loads(stripped)
                record = BanGhiDanhMucBHYT.model_validate(raw_obj)
            except (json.JSONDecodeError, ValidationError) as exc:
                if isinstance(exc, ValidationError):
                    summary = "; ".join(
                        f"{'.'.join(str(part) for part in err['loc'])}: {err['msg']}"
                        for err in exc.errors(include_input=False, include_context=False)
                    )
                else:
                    summary = f"JSON không hợp lệ tại cột {exc.colno}"
                raise NapBhytError(f"Lỗi định dạng {path.name}:{line_no}: {summary}") from exc

            if record.dong_id in seen_dong_ids:
                raise NapBhytError(f"Trùng dong_id {record.dong_id} tại {path.name}:{line_no}")
            seen_dong_ids.add(record.dong_id)

            if record.nguon_tep is None:
                record = record.model_copy(update={"nguon_tep": path.name})

            unknown = tuple(
                dict.fromkeys(
                    tp.hoat_chat_id for tp in record.thanh_phan if tp.hoat_chat_id not in valid_set
                )
            )
            if unknown:
                skipped.append(
                    SkippedRow(
                        dong_id=record.dong_id,
                        nguon_tep=path.name,
                        ma_hoat_chat_la=unknown,
                    )
                )
                continue
            accepted.append(record)

    accepted.sort(
        key=lambda rec: (rec.van_ban_id, rec.phu_luc, rec.stt, rec.thu_tu_dong, rec.dong_id)
    )
    return PreparedBhytBatch(hop_le=accepted, bi_bo=skipped, tong_doc=total_read)


def write_curated_jsonl(records: Sequence[BanGhiDanhMucBHYT], output_path: Path) -> int:
    """Ghi danh sách bản ghi hợp lệ ra tệp JSONL chuẩn hoá theo kiểu nguyên tử."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path: Path | None = None
    try:
        with NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=output_path.parent,
            prefix=".bhyt_nap_",
            suffix=".tmp",
            delete=False,
        ) as handle:
            tmp_path = Path(handle.name)
            for rec in records:
                handle.write(rec.model_dump_json() + "\n")
        os.replace(tmp_path, output_path)
        tmp_path = None
    finally:
        if tmp_path is not None and tmp_path.exists():
            tmp_path.unlink()
    return len(records)


def _batch_sha256(records: Sequence[BanGhiDanhMucBHYT]) -> str:
    """Tính sha256 tất định cho lô bản ghi cùng văn bản."""
    hasher = hashlib.sha256()
    for rec in records:
        hasher.update(rec.model_dump_json().encode("utf-8"))
        hasher.update(b"\n")
    return hasher.hexdigest()


def load_bhyt_to_db(
    conn: Any,
    records: Sequence[BanGhiDanhMucBHYT],
    *,
    quy_dinh_chung_path: Path | None = None,
    tieu_chi_dir: Path | None = None,
    ignored_dong_ids: Collection[str] = (),
) -> int:
    """Nạp danh mục BHYT vào PostgreSQL trong một giao dịch, gộp tiêu chí nếu có."""
    if not records:
        raise NapBhytError("Không có dòng hợp lệ nào để nạp vào cơ sở dữ liệu.")

    effective_records: Sequence[BanGhiDanhMucBHYT] = records
    if tieu_chi_dir is not None:
        entries = load_tieu_chi_dir(tieu_chi_dir)
        if entries:
            effective_records = merge_tieu_chi(
                records,
                entries,
                ignored_dong_ids=ignored_dong_ids,
            )

    doc_ids = list(dict.fromkeys(rec.van_ban_id for rec in effective_records))
    quy_dinh, extra_doc = load_quy_dinh_chung_yaml(quy_dinh_chung_path)

    with conn.transaction(), conn.cursor() as cur:
        for index, doc_id in enumerate(doc_ids):
            doc_records = [rec for rec in effective_records if rec.van_ban_id == doc_id]
            doc_meta = default_van_ban(doc_id, sha256=_batch_sha256(doc_records))
            cur.execute(
                _SQL_UPSERT_VAN_BAN,
                (
                    doc_meta.van_ban_id,
                    doc_meta.so_hieu,
                    "danh_muc",
                    doc_meta.ngay_ky,
                    doc_meta.hieu_luc_tu,
                    doc_meta.hieu_luc_den,
                    doc_meta.nguon_lay,
                    doc_meta.sha256,
                    doc_meta.ngay_lay,
                    index == 0,
                ),
            )
            cur.execute(_SQL_DELETE_HOAT_CHAT, (doc_id,))
            cur.execute(_SQL_DELETE_TIEU_CHI, (doc_id,))
            cur.execute(_SQL_DELETE_DONG, (doc_id,))

        dong_params: list[tuple[Any, ...]] = []
        hc_params: list[tuple[Any, ...]] = []
        tc_params: list[tuple[Any, ...]] = []
        for rec in effective_records:
            allow_json = (
                Jsonb(rec.noi_dung_cho_phep.model_dump(mode="json"))
                if rec.noi_dung_cho_phep is not None
                else None
            )
            expr_json = (
                Jsonb(rec.bieu_thuc_dieu_kien) if rec.bieu_thuc_dieu_kien is not None else None
            )
            dong_params.append(
                (
                    rec.dong_id,
                    rec.van_ban_id,
                    rec.phu_luc,
                    rec.stt,
                    rec.thu_tu_dong,
                    rec.nhom_tac_dung,
                    rec.ten_hoat_chat_van_ban,
                    rec.la_phoi_hop,
                    rec.dang_thay_the,
                    list(rec.thanh_phan_thieu),
                    rec.duong_dung_van_ban,
                    list(rec.nhom_duong_dung),
                    rec.dang_dung,
                    rec.don_vi,
                    allow_json,
                    rec.ty_le_thanh_toan,
                    rec.co_ty_le_theo_nhanh,
                    list(rec.ty_le_cac_gia_tri),
                    rec.ghi_chu_nguyen_van,
                    list(rec.ghi_chu_dung_chung),
                    rec.can_hoi_chan,
                    expr_json,
                    rec.ma_dung_chung,
                    rec.trang_pdf_vbhn15,
                    rec.do_tin_cay_trich,
                    rec.trang_thai,
                    rec.nguoi_duyet,
                    list(rec.nguon_ban_ghi_ids),
                    rec.phien_ban,
                    rec.nguon_tep,
                )
            )
            seen_hc: set[str] = set()
            order_no = 0
            for tp in rec.thanh_phan:
                if tp.hoat_chat_id in seen_hc:
                    continue
                seen_hc.add(tp.hoat_chat_id)
                order_no += 1
                hc_params.append(
                    (
                        rec.dong_id,
                        tp.hoat_chat_id,
                        tp.ten,
                        tp.cach_khop or "tu_dong",
                        tp.do_tin_cay_anh_xa,
                        order_no,
                    )
                )
            for tc in rec.tieu_chi:
                tc_params.append(
                    (
                        tc.tieu_chi_id,
                        rec.dong_id,
                        tc.loai,
                        tc.mo_ta,
                        tc.doan_nguyen_van,
                        Jsonb(tc.tham_so),
                        tc.may_kiem_duoc,
                        tc.nguon_bang_chung,
                        tc.trang_thai,
                    )
                )

        cur.executemany(_SQL_INSERT_DONG, dong_params)
        if hc_params:
            cur.executemany(_SQL_INSERT_HOAT_CHAT, hc_params)
        if tc_params:
            cur.executemany(_SQL_INSERT_TIEU_CHI, tc_params)

        if quy_dinh:
            rule_doc_id: str | None = None
            if extra_doc is not None:
                rule_doc_id = extra_doc.van_ban_id
                cur.execute(
                    _SQL_UPSERT_VAN_BAN,
                    (
                        extra_doc.van_ban_id,
                        extra_doc.so_hieu,
                        "huong_dan",
                        extra_doc.ngay_ky,
                        extra_doc.hieu_luc_tu,
                        extra_doc.hieu_luc_den,
                        extra_doc.nguon_lay,
                        extra_doc.sha256,
                        extra_doc.ngay_lay,
                        False,
                    ),
                )
            cur.execute(_SQL_DELETE_QUY_DINH)
            rule_source = quy_dinh_chung_path.name if quy_dinh_chung_path is not None else None
            cur.executemany(
                _SQL_INSERT_QUY_DINH,
                [
                    (
                        item.ma,
                        idx,
                        item.noi_dung,
                        item.can_cu,
                        item.ap_dung,
                        rule_doc_id,
                        rule_source,
                    )
                    for idx, item in enumerate(quy_dinh, start=1)
                ],
            )
    return len(effective_records)


def _resolve_cli_path(raw: Path | None, default_rel: str) -> Path:
    if raw is not None:
        return raw if raw.is_absolute() else Path.cwd() / raw
    default = Path(default_rel)
    return default if default.is_absolute() else _ROOT / default


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Kiểm định dạng và nạp danh mục BHYT từ tệp JSONL ra tệp chuẩn hoá hoặc DB."
    )
    parser.add_argument(
        "--nguon",
        type=Path,
        required=True,
        help="Thư mục hoặc tệp JSONL đầu ra của bước tách danh mục B1.",
    )
    parser.add_argument(
        "--dich",
        choices=("file", "db"),
        required=True,
        help="Đích nạp: file (ghi data/kb_curated/bhyt/danh_muc.jsonl) hoặc db (PostgreSQL).",
    )
    parser.add_argument(
        "--tep-ra",
        type=Path,
        default=None,
        help="Đường dẫn tệp JSONL đầu ra khi --dich file.",
    )
    parser.add_argument(
        "--quy-dinh-chung",
        type=Path,
        default=None,
        help="Đường dẫn tệp quy_dinh_chung.yaml (nạp kèm khi --dich db).",
    )
    parser.add_argument(
        "--tra-cuu",
        type=Path,
        default=None,
        help="Đường dẫn tra_cuu.sqlite dùng để kiểm hoat_chat_id khi --dich file.",
    )
    parser.add_argument(
        "--tieu-chi",
        type=Path,
        default=None,
        help="Thư mục chứa phan_*.yaml tiêu chí BHYT (gộp trước khi nạp --dich db).",
    )
    return parser


def _print_skipped(skipped: Sequence[SkippedRow]) -> None:
    if not skipped:
        return
    print(f"Bỏ qua {len(skipped)} dòng có mã hoạt chất không có trong tra_cuu_hoat_chat:")
    for item in skipped:
        codes = ", ".join(item.ma_hoat_chat_la)
        print(f"  - {item.dong_id} ({item.nguon_tep}): {codes}")


def main(argv: list[str] | None = None) -> int:
    """Điểm vào CLI: `uv run python -m app.bhyt.nap --nguon ... --dich file|db`."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")
    args = _build_parser().parse_args(argv)
    try:
        settings = load_settings()
        source_path = args.nguon if args.nguon.is_absolute() else Path.cwd() / args.nguon
        if args.dich == "file":
            tra_cuu_path = _resolve_cli_path(args.tra_cuu, settings.app.tra_cuu)
            valid_ids = load_valid_hoat_chat_ids_from_sqlite(tra_cuu_path)
            batch = prepare_bhyt_batch(source_path, valid_ids)
            _print_skipped(batch.bi_bo)
            output_path = _resolve_cli_path(args.tep_ra, settings.bhyt.danh_muc_tep)
            loaded = write_curated_jsonl(batch.hop_le, output_path)
            print(f"Đã nạp {loaded}/{batch.tong_doc} dòng danh mục BHYT vào tệp: {output_path}")
            return 0

        url = loader_database_url(settings.database.url_env, secret_reader=get_secret)
        quy_dinh_path = _resolve_cli_path(args.quy_dinh_chung, settings.bhyt.quy_dinh_chung_tep)
        if args.tieu_chi is not None:
            tieu_chi_dir: Path | None = _resolve_cli_path(
                args.tieu_chi, settings.bhyt.thu_muc_tieu_chi
            )
            if not tieu_chi_dir.is_dir():
                raise NapBhytError(f"Không tìm thấy thư mục tiêu chí BHYT: {tieu_chi_dir}")
        else:
            default_tc_dir = _resolve_cli_path(None, settings.bhyt.thu_muc_tieu_chi)
            tieu_chi_dir = default_tc_dir if default_tc_dir.is_dir() else None
        with psycopg.connect(url, connect_timeout=10, autocommit=True) as conn:
            valid_ids = load_valid_hoat_chat_ids_from_db(conn)
            batch = prepare_bhyt_batch(source_path, valid_ids)
            _print_skipped(batch.bi_bo)
            loaded = load_bhyt_to_db(
                conn,
                batch.hop_le,
                quy_dinh_chung_path=quy_dinh_path,
                tieu_chi_dir=tieu_chi_dir,
                ignored_dong_ids={item.dong_id for item in batch.bi_bo},
            )
        print(f"Đã nạp {loaded}/{batch.tong_doc} dòng danh mục BHYT vào cơ sở dữ liệu.")
        return 0
    except (NapBhytError, TieuChiError, ConfigError) as exc:
        print(f"Lỗi nạp BHYT: {exc}", file=sys.stderr)
        return 1
    except Exception as exc:
        print(f"Lỗi nạp BHYT; máy chủ=***; loại={type(exc).__name__}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
