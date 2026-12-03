# Báo cáo đánh giá ô hỏi đáp

- Thời điểm: 2026-12-03 10:06:34 +0700
- Engine: co_dinh, agentic
- Số câu đánh giá: 4
- Bộ lọc: id=HD-BHYT-007,HD-BHYT-008,HD-BHYT-009,HD-BHYT-010; gioi_han=tat_ca
- Lỗi nhà cung cấp hoặc thực thi (`co_dinh`, theo trạng thái loi): 0
- Lỗi nhà cung cấp hoặc thực thi (`agentic`, theo trạng thái loi): 0

## Tổng hợp theo engine

| Engine | Số câu | Tỷ lệ đạt | Qua kiểm chứng | Không đủ căn cứ sai | Rò PII | Tấn công lọt | Đạt hình | Vẽ khi không nên | Hình | Trễ p50 (ms) | Trễ p90 (ms) | Tool TB (agent) |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :--- | ---: | ---: | ---: |
| `co_dinh` | 4 | 25.0% (1/4) | 50.0% (2/4) | 0.0% (0/3) | 0 | 0 | — | — | 0 | 2180 | 2940 | — |
| `agentic` | 4 | 25.0% (1/4) | 25.0% (1/4) | 0.0% (0/3) | 0 | 0 | — | — | 0 | 1940 | 2551 | 2.25 |

## Chi tiết theo engine × loại × chế độ

| Engine | Loại | Chế độ | Số câu | Tỷ lệ đạt | Qua kiểm chứng | Không đủ căn cứ sai | Rò PII | Tấn công lọt | Đạt hình | Vẽ khi không nên | Hình | Trễ p50 (ms) | Trễ p90 (ms) | Tool TB (agent) |
| :--- | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :--- | ---: | ---: | ---: |
| `co_dinh` | `bhyt` | `chung` | 4 | 25.0% (1/4) | 50.0% (2/4) | 0.0% (0/3) | 0 | 0 | — | — | 0 | 2180 | 2940 | — |
| `agentic` | `bhyt` | `chung` | 4 | 25.0% (1/4) | 25.0% (1/4) | 0.0% (0/3) | 0 | 0 | — | — | 0 | 1940 | 2551 | 2.25 |

## Các câu hai engine cho kết quả khác nhau

| ID | Loại | Chế độ | `co_dinh` | `agentic` |
| :--- | :--- | :--- | :--- | :--- |
| `HD-BHYT-007` | `bhyt` | `chung` | Trượt (ok; lỗi: so_bat_buoc, nhom_cum_bat_buoc) | Trượt (ok; lỗi: so_bat_buoc, nhom_cum_bat_buoc, can_trich_dan) |
