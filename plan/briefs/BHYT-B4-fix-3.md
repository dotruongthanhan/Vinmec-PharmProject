# Brief BHYT-B4-fix-3 – Nhiều dòng danh mục cho cùng một kết quả; bộ đệm tra cứu ở chế độ DB

- **Ngày:** 02/12/2026. **Người làm:** agy `gemini-4-neon-high`. Không gọi shell, không gọi mạng, không commit. Phạm vi tệp như brief B4.

## 1. Nhiều dòng ứng viên

E2E trên 77 hồ sơ: 50 dòng `khong_du_du_lieu`, phần lớn là "Natri clorid 0,9% 500 mL" (truyền tĩnh mạch) khớp `TT-20-2022:PL1:997:1` "Tiêm truyền" và `997:2` "Tiêm"; "Acid valproic 500 mg" uống khớp `157:1`, `158:1`, `159:1`. Các dòng này đều không có điều kiện, cùng tỷ lệ, cùng cột hạng, nên kết luận phải ra được.

Sửa `_evaluate_line` khi `len(candidates) > 1`:
1. **Thu hẹp theo dạng dùng (tuỳ chọn, chỉ khi chắc):** nếu `duong_dung` của dòng y lệnh bỏ dấu chứa "truyen" và có đúng một ứng viên mà `duong_dung_van_ban` bỏ dấu chứa "truyen" → chọn ứng viên đó.
2. Nếu vẫn > 1: **chấm từng ứng viên** (bước 4–5 như một dòng đơn). Nếu mọi ứng viên cho cùng `ket_luan`, cùng `ty_le_thanh_toan`, cùng `ty_le_neu_dat` và cùng `cac_ty_le_co_the` → trả kết quả đó, `dong_danh_muc` là ứng viên đầu (theo thứ tự hiện có), `dong_ung_vien` liệt kê đủ, thêm `luu_y` "Khớp N dòng danh mục cho cùng kết quả." Ngược lại giữ hành vi cũ (`khong_du_du_lieu`, "cần dược sĩ chọn dòng áp dụng").
3. Trần: chấm tối đa `MAX_DONG_UNG_VIEN` ứng viên.

Test: Natri clorid 0,9% truyền tĩnh mạch → `dat` (chọn 997:1 nhờ "truyền"); valproic acid uống (3 dòng không điều kiện) → `dat`, `dong_ung_vien` có 3 mã; hai ứng viên khác kết luận (dựng trong test) → vẫn `khong_du_du_lieu`.

## 2. Bộ đệm `PgBhytStore.tra_cuu`

Ở chế độ DB, một lần `tra_cuu` mất ~1,7 s qua đường hầm; một ca mất 3–11 s. Danh mục ít đổi.

- Thêm bộ đệm trong tiến trình cho `PgBhytStore.tra_cuu(hoat_chat_id)` và `van_ban()`: khoá theo `hoat_chat_id`, TTL lấy từ cấu hình `bhyt.bo_dem_giay` (mặc định 600), tối đa 2.000 mục, an toàn luồng (dùng `Lock` như `FileBhytStore`). Lỗi (`HoatChatKhongTonTaiError`, lỗi DB) **không** được đệm.
- `clear_cache()` xoá bộ đệm (đã được `register_cache_clear` gọi khi nạp lại).
- Trong `evaluate_case`, ghi nhớ kết quả `store.tra_cuu` theo `hoat_chat_id` trong phạm vi một lần chấm (tránh gọi lặp cho cùng hoạt chất ở nhiều dòng).

Test: gọi `tra_cuu` hai lần cùng mã → kết nối giả chỉ bị gọi một lần; sau `clear_cache()` gọi lại; lỗi không bị đệm; hết TTL (giả đồng hồ) thì đọc lại.

Nghiệm thu: `uv run pytest tests/bhyt -q` xanh, ruff sạch.
