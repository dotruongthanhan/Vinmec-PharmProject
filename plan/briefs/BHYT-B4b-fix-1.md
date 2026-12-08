# Brief BHYT-B4b-fix-1 – Giữ bộ 66 ca mặc định, ca BHYT nạp riêng

- **Ngày:** 02/12/2026. **Người làm:** Codex `gpt-6.1-sol` xhigh. Được chạy `uv run ruff`, `uv run pytest`. Không kết nối DB thật, không mạng, không cài gói, không commit.

## Vấn đề

Sau B4b, `app/db/sources.py` thêm `"bhyt"` vào danh sách thư mục ca mặc định, nên `read_cases()` trả 83 ca. 20 test cũ hỏng (`assert 83 == 66`, các test `test_d4_d7_api`, `test_allergy_runtime`, `test_duplicate_runtime`, `test_case_source`, `test_resolver_d3`, `test_t79_db_speed`, `test_administrative`, `test_case_context_deid`). Bộ 66 ca là chuẩn của nhiều bảng đăng ký luật và đáp án; không đổi.

## Sửa

1. `read_cases(root)` mặc định **chỉ** `demo`, `hoso_gia_lap` như trước B4b. Thêm tham số `thu_muc: Sequence[str] | None = None` để chọn thư mục; `load cases --chi-thu-muc bhyt` gọi với `("bhyt",)`. `load cases` không cờ giữ nguyên hành vi cũ (66 ca).
2. Mọi chỗ khác dùng danh sách mặc định (bộ dò định danh `app/deid/known.py`, `verify`, chế độ tệp) **giữ nguyên** 66 ca. Không cần nối `data/mock/bhyt` vào chế độ `CASE_SOURCE=file` ở đợt này.
3. Nhưng khi app chạy chế độ DB, ca BHYT đọc từ DB phải che định danh được: kiểm `app/deid` lấy định danh từ đâu ở chế độ DB; nếu chỉ lấy từ tệp `demo`/`hoso_gia_lap` thì thêm `data/mock/bhyt` vào **riêng** nguồn định danh của bộ che (được sửa `app/deid/known.py`), và cập nhật test `test_no_administrative_value_reaches_the_prompt_for_every_mock_case` cho đúng (vẫn phải đạt với mọi ca, kể cả 17 ca BHYT).
4. Test riêng của B4b (`tests/db/test_bhyt_b4b.py`, `tests/bhyt/*`) đọc `data/mock/bhyt` trực tiếp, không qua danh sách mặc định.
5. Dọn `tests/db/.tmp-b4b-*` nếu xoá được; không được thì để lại và báo.

**Được sửa thêm:** `app/db/sources.py`, `app/db/cli.py`, `app/deid/known.py`, test liên quan. Không sửa đáp án/bảng đăng ký luật, không sửa ca cũ.

## Nghiệm thu

`uv run ruff check app tests` sạch; `uv run pytest -q` **0 lỗi** (riêng `tests/api/test_tra_cuu.py::test_suggest_index_build_and_query_latency` có thể chậm khi máy bận, báo riêng nếu hỏng); `uv run python -m app.db load cases --chi-thu-muc bhyt --dry-run` ra 17 ca, 1 phiếu; `uv run python -m app.db load cases --dry-run` ra số ca như trước B4b.
