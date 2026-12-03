# Brief BHYT-B5-fix-1 – Máy chủ gửi `dong_meta` cho bảng y lệnh

- **Ngày:** 03/12/2026. **Người làm:** Codex `gpt-6.1-sol` xhigh. Được chạy `uv run ruff`, `uv run pytest`. Không kết nối DB thật, không mạng, không cài gói, không commit.
- **Đọc trước:** `AGENTS.md`; `web/src/api/types.ts` (kiểu `OrderLineMeta`, `BangYLenh`, `MedicalOrder`); `web/src/lib/unifiedOrderLines.ts` (cách web dùng `dong_meta`); `app/api/schemas.py` (`BangYLenh`, `MedicalOrder`); `app/api/presenter.py` (`_present_order_table`); `app/api/service.py` (~dòng 600–635, nhánh chế độ tệp); `app/db/medical_record.py` (`_order_lines`, `build_medical_record`).

## Vấn đề

Web (B5) ghép nhãn BHYT và nhận định vào từng dòng thuốc qua `dong_meta[i].chi_tiet_y_lenh_id`, song song với `dong[i]`. Chỉ bản mock web có `dong_meta`; API thật (cả chế độ DB và tệp) không gửi, nên mọi dòng hiện "Chưa có kết quả BHYT". Lỗ này đã ghi từ 27/11 (TRACKING, MERGE-UI-AN).

## Sửa

1. `app/api/schemas.py`: thêm lớp `OrderLineMeta(ApiModel)` với `chi_tiet_y_lenh_id: str`, `trang_thai_dong: str | None = None`, `bat_dau: datetime | None = None`, `ket_thuc: datetime | None = None`, `cach_dung: str | None = None` (giới hạn `cach_dung` ≤ 500 ký tự khi xuất, cắt bằng code nếu dài hơn). Thêm `dong_meta: list[OrderLineMeta] = Field(default_factory=list)` vào **`BangYLenh`** và **`MedicalOrder`**.
2. **Bất biến:** `len(dong_meta) == len(dong)` và `dong_meta[i]` mô tả đúng dòng `dong[i]` (cùng thứ tự). `trang_thai_dong` là mã gốc (`active`/`pending`/`discontinued`/`completed`), không phải nhãn tiếng Việt.
3. Điền ở mọi nơi sinh bảng:
   - `presenter._present_order_table` (chi tiết ca, `y_lenh.cho_duyet`/`dang_dung`), dựng từ cùng `lines` đưa vào `order_table_rows`; nếu `order_table_rows` lọc/sắp lại dòng thì meta phải theo đúng thứ tự đó.
   - `service.py` nhánh chế độ tệp: `MedicalOrder(**...model_dump())` sẽ tự mang `dong_meta` từ `BangYLenh` – kiểm lại.
   - `medical_record._order_lines` / `build_medical_record` (chế độ DB): trả kèm meta theo cùng thứ tự sắp xếp.
   - Nơi khác dựng `BangYLenh`/`MedicalOrder` (tìm bằng grep, ví dụ `app/api/lookup.py`): điền nếu có dữ liệu dòng, không thì để danh sách rỗng.
4. Không đổi tên/thứ tự cột, nội dung `dong`, hay bất cứ trường nào khác. Không đưa vào `dong_meta` trường nào ngoài 5 trường trên (không tên người bệnh, không định danh).
5. Cập nhật mục "Bảng y lệnh" trong `plan/api-hop-dong-v1.4-ho-so-y-lenh-phieu.md` **chỉ bằng một đoạn ngắn** mô tả `dong_meta` (được sửa riêng tệp này trong `plan/`).

**Được sửa:** `app/api/schemas.py`, `app/api/presenter.py`, `app/api/service.py`, `app/db/medical_record.py`, nơi khác dựng hai lớp trên trong `app/`, test Python liên quan, tệp hợp đồng nêu ở mục 5. **Cấm:** sửa `web/`, `data/`, `db/`, luật, đáp án.

## Test

- Chi tiết ca chế độ tệp (một ca `DEMO-*` có cả `cho_duyet` và `dang_dung`): `len(dong_meta)==len(dong)`, mã dòng trùng `chi_tiet_y_lenh_id` của ca theo đúng thứ tự, `trang_thai_dong` là mã gốc.
- `build_medical_record` dựng từ hàng giả: meta đúng thứ tự sắp theo `bat_dau`, mỗi `MedicalOrder` có meta đủ.
- Lược đồ: `MedicalOrder`/`BangYLenh` không có trường lạ ngoài hợp đồng; `dong_meta` không chứa khoá ngoài 5 khoá.

## Nghiệm thu

`uv run ruff check app tests` sạch; `uv run pytest -q` 0 lỗi (riêng `tests/api/test_tra_cuu.py::test_suggest_index_build_and_query_latency` có thể chậm khi máy bận, báo riêng). Báo cáo ≤ 200 từ: tệp sửa, nơi đã điền meta.
