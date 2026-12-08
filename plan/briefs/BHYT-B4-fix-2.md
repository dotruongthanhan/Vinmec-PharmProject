# Brief BHYT-B4-fix-2 – Dịch truyền ghi `loai_san_pham = "khac"` bị bỏ qua

- **Ngày:** 02/12/2026. **Người làm:** agy `gemini-4-neon-high`. Không gọi shell, không gọi mạng, không commit. Phạm vi tệp như brief B4.

## Vấn đề

Chạy `GET /api/cases/{ca_id}/bhyt` trên 77 hồ sơ: 53 dòng `khong_ap_dung`, trong đó 43 dòng là "Natri clorid 0,9% 500 mL", "Ringer lactat 500 mL" (dữ liệu ca ghi `loai_san_pham: "khac"`, `ten_tu_do`). Natri clorid có trong TT 20 (`TT-20-2022:PL1:666:1`…), nên dược sĩ sẽ thấy sai.

## Sửa (`app/bhyt/evaluator.py`, bước 1 của `_evaluate_line`)

- `loai_san_pham == "tpcn"`: giữ `khong_ap_dung`.
- `loai_san_pham in {"khac", "dinh_duong"}`: **không bỏ qua ngay**. Gọi `resolve(ca, line)`:
  - kết quả `trang_thai == "khong_ap_dung"` (bộ phân giải đã nhận ra xét nghiệm, theo dõi, dinh dưỡng không phải thuốc) hoặc không có thành phần nào → `khong_ap_dung`, giữ câu hiện có;
  - có thành phần hoạt chất → chấm như dòng thuốc bình thường (bước 2–5).
- `doi_tuong_thanh_toan in {"tu_tuc", "dich_vu"}` vẫn `khong_ap_dung` trước mọi bước.

## Test

- Natri clorid 0,9% 500 mL `ten_tu_do`, `loai_san_pham: "khac"`, đường "truyền tĩnh mạch" → không còn `khong_ap_dung`; `hoat_chat_ids` chứa `sodium_chloride`.
- "Xét nghiệm creatinin máu, CRP" `loai_san_pham: "khac"` → `khong_ap_dung`.
- TPCN → `khong_ap_dung`.
- Cập nhật `test_evaluate_all_demo_and_hoso_gia_lap_cases` nếu cần, vẫn giữ các khẳng định cũ.

Nghiệm thu: `uv run pytest tests/bhyt -q` xanh, ruff sạch.
