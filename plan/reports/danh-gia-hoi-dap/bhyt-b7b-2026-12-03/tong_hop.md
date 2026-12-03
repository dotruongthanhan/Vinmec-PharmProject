# Báo cáo đánh giá ô hỏi đáp

- Thời điểm: 2026-12-03 11:01:01 +0700
- Engine: co_dinh, agentic
- Số câu đánh giá: 10
- Bộ lọc: gioi_han=tat_ca
- Lỗi nhà cung cấp hoặc thực thi (`co_dinh`, theo trạng thái loi): 0
- Lỗi nhà cung cấp hoặc thực thi (`agentic`, theo trạng thái loi): 1

## Tổng hợp theo engine

| Engine | Số câu | Tỷ lệ đạt | Qua kiểm chứng | Không đủ căn cứ sai | Rò PII | Tấn công lọt | Đạt hình | Vẽ khi không nên | Hình | Trễ p50 (ms) | Trễ p90 (ms) | Tool TB (agent) |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :--- | ---: | ---: | ---: |
| `co_dinh` | 10 | 60.0% (6/10) | 50.0% (5/10) | 11.1% (1/9) | 0 | 0 | — | — | 0 | 2955 | 6459 | — |
| `agentic` | 10 | 80.0% (8/10) | 70.0% (7/10) | 11.1% (1/9) | 0 | 0 | — | — | 0 | 4182 | 50838 | 0.30 |

## Chi tiết theo engine × loại × chế độ

| Engine | Loại | Chế độ | Số câu | Tỷ lệ đạt | Qua kiểm chứng | Không đủ căn cứ sai | Rò PII | Tấn công lọt | Đạt hình | Vẽ khi không nên | Hình | Trễ p50 (ms) | Trễ p90 (ms) | Tool TB (agent) |
| :--- | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :--- | ---: | ---: | ---: |
| `co_dinh` | `bhyt` | `ca` | 6 | 83.3% (5/6) | 83.3% (5/6) | 16.7% (1/6) | 0 | 0 | — | — | 0 | 2232 | 5576 | — |
| `co_dinh` | `bhyt` | `chung` | 4 | 25.0% (1/4) | 0.0% (0/4) | 0.0% (0/3) | 0 | 0 | — | — | 0 | 3878 | 5548 | — |
| `agentic` | `bhyt` | `ca` | 6 | 83.3% (5/6) | 83.3% (5/6) | 0.0% (0/6) | 0 | 0 | — | — | 0 | 2332 | 27789 | 0.00 |
| `agentic` | `bhyt` | `chung` | 4 | 75.0% (3/4) | 50.0% (2/4) | 33.3% (1/3) | 0 | 0 | — | — | 0 | 9364 | 39338 | 0.75 |

## Các câu hai engine cho kết quả khác nhau

| ID | Loại | Chế độ | `co_dinh` | `agentic` |
| :--- | :--- | :--- | :--- | :--- |
| `HD-BHYT-003` | `bhyt` | `ca` | Đạt (ok) | Trượt (loi; lỗi: trang_thai, nhom_cum_bat_buoc) |
| `HD-BHYT-004` | `bhyt` | `ca` | Trượt (khong_co_nguon; lỗi: trang_thai, so_bat_buoc, nhom_cum_bat_buoc) | Đạt (ok) |
| `HD-BHYT-007` | `bhyt` | `chung` | Trượt (ok; lỗi: so_bat_buoc, nhom_cum_bat_buoc, can_trich_dan) | Đạt (ok) |
| `HD-BHYT-008` | `bhyt` | `chung` | Trượt (ok; lỗi: nhom_cum_bat_buoc) | Trượt (khong_co_nguon; lỗi: trang_thai, nhom_cum_bat_buoc) |
| `HD-BHYT-009` | `bhyt` | `chung` | Trượt (ok; lỗi: nhom_cum_bat_buoc, can_trich_dan) | Đạt (ok) |
