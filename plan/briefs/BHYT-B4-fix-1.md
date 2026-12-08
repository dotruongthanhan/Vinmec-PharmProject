# Brief BHYT-B4-fix-1 – Sửa 3 điểm sau review B4

- **Ngày:** 02/12/2026. **Người làm:** agy `gemini-4-neon-high`. Không gọi shell, không gọi mạng, không commit.
- Đọc `plan/briefs/BHYT-B4-bo-cham-theo-ca.md` (phạm vi tệp giữ nguyên) và `app/bhyt/evaluator.py`, `app/bhyt/duong_dung.py`, các test liên quan.

## 1. Có hoạt chất trong danh mục nhưng sai đường dùng

Ca `data/mock/hoso_gia_lap/HS-021.json`, dòng `CT-HS-021-04-01`: vancomycin **uống**. TT 20 chỉ có vancomycin **tiêm** (`TT-20-2022:PL1:259:1`). Kết luận `ngoai_danh_muc` là đúng, nhưng câu "Không có dòng thuốc phù hợp trong danh mục BHYT hiện hành" làm người đọc tưởng vancomycin không có trong danh mục.

Sửa `_evaluate_line` / `_find_matching_rows`: khi có dòng khớp **tập hoạt chất** nhưng không dòng nào khớp **nhóm đường dùng**:
- giữ `ket_luan = "ngoai_danh_muc"`;
- `tom_tat`: "Hoạt chất có trong danh mục BHYT nhưng chỉ cho đường dùng: Tiêm (dòng thuốc này dùng đường uống)." Liệt kê `duong_dung_van_ban` của các dòng khớp hoạt chất (khử trùng lặp, tối đa 5), và tên nhóm đường dùng của dòng y lệnh bằng tiếng Việt;
- điền `dong_ung_vien` bằng các `dong_id` đó (tối đa trần hiện có).

Sửa test `test_evaluate_all_demo_and_hoso_gia_lap_cases`: cho phép `ngoai_danh_muc` khi `tom_tat` bắt đầu bằng "Hoạt chất có trong danh mục BHYT nhưng chỉ cho đường dùng"; vẫn cấm mọi `ngoai_danh_muc` khác ngoài aprepitant. Thêm test riêng cho trường hợp vancomycin uống (dùng tệp mẫu nhỏ hoặc ca dựng trong test).

## 2. Đường dùng

`test_nhom_duong_dung_covers_all_mock_cases` hỏng với `"đường thở"` và `"không áp dụng"`:
- `"đường thở"` → `ho_hap` (thêm từ khoá, có test);
- `"không áp dụng"` → `None` có chủ đích: thêm vào danh sách loại trừ tường minh trong test, kèm chú thích (dòng không phải thuốc, ví dụ oxy, xét nghiệm).

## 3. Test SQL

`test_bhyt_b4_sql_is_transactional_idempotent_and_covers_all_types` báo có "GRANT" vì chú thích đầu `db/bhyt_b4.sql` viết "không GRANT". Sửa test: bỏ các dòng chú thích `--` trước khi tìm `GRANT`. Không sửa tệp SQL.

## 3b. Câu tóm tắt dễ đọc nhầm (`_build_tom_tat`, các hàm `_eval_*`)

Claude chạy bộ chấm trên 17 ca mẫu, cả 17 ra đúng kết luận, nhưng có hai lỗi câu chữ:

1. **Lá `khong_dat` viết như đạt.** Ca BHYT-03: "Albumin máu 3,1 g/dl lúc 10/11 06:00 (≤ 2,5 g/dl)"; ca BHYT-16b: "HbA1c 8,5 % lúc 09/11 08:00 (> 9 %)". Người đọc hiểu là đã thoả. Sửa giải thích của lá xét nghiệm/chỉ số: `dat` → "… (đạt ngưỡng ≤ 2,5 g/dl)"; `khong_dat` → "… (chưa đạt: cần ≤ 2,5 g/dl)". Áp cho `xet_nghiem_nguong`, `chi_so_nguoi_benh`, `doi_tuong_nguoi_benh`, CrCl.
2. **Tóm tắt chọn lá không quyết định.** Ca BHYT-16: `tom_tat` mở đầu bằng TC4 "bệnh lý tim mạch… cần dược sĩ xem", trong khi TC4 nằm trong `mot_trong` đã `dat` nhờ TC5 (tăng huyết áp). Lá quyết định thật là TC7 ("sau 3 tháng"). Sửa: khi chọn lá cho `tom_tat`, bỏ qua mọi nhánh con của nút `mot_trong`/`mien_khi` đã `dat` (và nhánh `ngoai_pham_vi`); với kết luận `dat`, ưu tiên lá `dat` trên nhánh đã làm nút gốc đạt. Thêm test khẳng định `tom_tat` của BHYT-16 nhắc "3 tháng" và không nhắc "tim mạch"; BHYT-03 chứa "chưa đạt".

## 4. Hợp đồng

Ghi lại quyết định 503: thân `{"ma_loi": "bhyt_chua_nap"}` giống mục 1. (Claude tự sửa văn bản hợp đồng, agent không sửa `plan/`.)

## Nghiệm thu (Claude chạy)

`uv run pytest tests/bhyt -q` xanh; `uv run ruff check app tests`; `uv run ruff format --check` các tệp đã sửa.
