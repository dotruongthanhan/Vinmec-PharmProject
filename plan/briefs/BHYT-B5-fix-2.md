# Brief BHYT-B5-fix-2 – Trạng thái dòng chờ duyệt và chữ trong cây kết quả BHYT

- **Ngày:** 03/12/2026. **Người làm:** Codex `gpt-6.1-sol` xhigh. Được chạy trong `web/`: `npx vitest run`, `npx tsc -b`, `npx oxlint`; ở gốc: `uv run ruff check app tests`, `uv run pytest -q tests/bhyt`. Không mạng, không cài gói, không commit.
- **Bối cảnh:** sau B5-fix-1, API gửi `dong_meta` (mã gốc `trang_thai_dong`). Claude kiểm trên 5173 với API thật thấy 4 lỗi dưới.

## Lỗi và cách sửa

1. **Dòng của y lệnh chờ duyệt hiện "Đang dùng".** Dữ liệu ca ghi dòng y lệnh chờ duyệt là `trang_thai_dong: "active"` (mọi ca demo, BHYT). Trước đây không có `dong_meta` nên web rơi về trạng thái y lệnh (`cho_duyet`); giờ `normalizeLineStatus` (`web/src/lib/unifiedOrderLines.ts`) gặp `active` trước và trả `dang_dung`.
   Sửa: khi trạng thái **y lệnh** là chờ duyệt (`cho_duyet`/`cho duyet`) và trạng thái dòng là `active`/`dang dung`/rỗng thì trả `cho_duyet`. Các trạng thái dòng khác (`discontinued`, `completed`, `pending`, …) giữ như cũ. Không đổi hành vi với y lệnh khác `cho_duyet`.
   Kiểm lại `findLineBhyt` (`web/src/features/bhyt/caseBhyt.ts`) vẫn ghép đúng nhóm `cho_duyet` cho dòng trọng tâm và `dang_dung` cho dòng đang dùng.
2. **"Phải có Có biên bản hội chẩn…, trừ khi Trường hợp cấp cứu"** (`CaseBhytView.tsx`, nhãn nút `mien_khi`). `mo_ta` của tiêu chí thường đã bắt đầu bằng "Có". Đổi câu thành: `Bắt buộc: {mo_ta điều kiện}; được miễn khi: {mo_ta căn cứ miễn}` (không lặp chữ, viết thường chữ đầu của `mo_ta` sau dấu hai chấm là không cần). Cập nhật test đang khẳng định chuỗi cũ.
3. **Mã thô `lao_benh_phoi` ở "Loại bệnh viện"** (`BranchScope`). Bảng tên hiện thiếu mã. Bổ sung đủ các mã đang có trong dữ liệu: `da_khoa` Đa khoa, `ung_buou` Ung bướu, `tam_than` Tâm thần, `lao_benh_phoi` Lao và bệnh phổi, `lao_khoa` Lao, `nhi` Nhi, `phu_san` Phụ sản. Mã lạ: hiện "Loại khác" kèm mã trong `title`, không in mã thô ra chữ chính. Đổi tiêu đề "Phạm vi nơi dùng của nhánh" thành "Nhánh này chỉ áp dụng tại".
4. **Câu tóm tắt có ".;"** ("…theo mức ưu tiên y lệnh.; Chưa có phiếu…"). Ở `app/bhyt/evaluator.py` (hàm ghép `snippets` bằng `"; "`, ~dòng 1490–1503): bỏ dấu chấm cuối của từng đoạn trước khi ghép bằng `"; "`, giữ một dấu chấm cuối câu. Thêm test trong `tests/bhyt/`.

**Được sửa:** `web/src/lib/unifiedOrderLines.ts`, `web/src/features/bhyt/*`, test web liên quan, `app/bhyt/evaluator.py`, `tests/bhyt/*`. **Cấm:** sửa `data/`, `db/`, `plan/`, giao diện ngoài các điểm trên; thêm thư viện; `innerHTML`/`dangerouslySetInnerHTML`.

## Test

- `normalizeLineStatus('active', 'cho_duyet')` → `cho_duyet`; `('active','dang_thuc_hien')` → `dang_dung`; `('discontinued','cho_duyet')` → `da_huy`. Một test `flattenOrderLines` với `dong_meta` của y lệnh trọng tâm có `active` → nhãn "Chờ duyệt".
- Nhãn nút `mien_khi` không chứa "Phải có Có"; có "Bắt buộc:" và "được miễn khi:".
- `BranchScope` với `lao_benh_phoi` hiện "Lao và bệnh phổi"; mã lạ không hiện ra chữ chính.
- Tóm tắt không chứa ".;".

## Nghiệm thu

Trong `web/`: `npx vitest run`, `npx tsc -b`, `npx oxlint` đều sạch (cảnh báo cũ được giữ). Ở gốc: `uv run ruff check app tests` sạch; `uv run pytest -q tests/bhyt` 0 lỗi. Báo cáo ≤ 200 từ.
