# FIX-PROD-28-11-fix-5 – Câu chào chen "DEMO-01"; mã ca ngoài mẫu HS/DEMO bị lược

Người làm: Codex `gpt-6.1-terra` xhigh. Đọc báo cáo `FIX-PROD-28-11-bao-cao.md` (mục 4, 5).

## Claude kiểm production (sau deploy `0461f4a`, chế độ hỏi đáp chung)

1. "xin chao, day la test tu dev" → "…dữ liệu của 67 ca bệnh **trên hệ thống DEMO-01**". Câu thêm vào prompt `hoi_them.v1.md` không đủ. Lặp lại 2/2 lần kiểm, nên nhiều khả năng do cấu trúc ngữ cảnh: tìm chỗ khối tổng quan chung (`ask.py`, hàm dựng ngữ cảnh chung / `_format_global_order_line` và phần đầu khối) đặt mã ca đầu tiên ngay cạnh chữ "hệ thống" hoặc trong tiêu đề, khiến mô hình đọc như tên hệ thống. In thử (test, LLM giả) khối ngữ cảnh chung thật sự gửi cho LLM và dán 15 dòng đầu vào báo cáo. Sửa cấu trúc: tiêu đề khối trung tính ("Danh sách y lệnh chờ duyệt, N ca"), mã ca chỉ nằm trong từng dòng có nhãn "Mã ca:". Test: khối ngữ cảnh không có mã ca nào trong 2 dòng đầu.
   Đồng thời, câu chào (không hỏi về dữ liệu) có thể không cần gửi khối danh sách y lệnh: nếu có bộ phân loại ý định sẵn, dùng; không thì giữ.
2. "Những ca nào đang có y lệnh warfarin? Ghi mã y lệnh." → dòng "Ca : Mã y lệnh YL-TEST-CLAUDE-02". Mã ca `TEST-CLAUDE-02` không khớp regex `(?:HS|DEMO)-…` ở `ask.py` (~2313) nên bị lược, còn mã y lệnh thì khôi phục được. Sửa: khôi phục **mọi mã ca thuộc tập ca trong phạm vi** (lấy từ `cases`, không lọc theo tiền tố), vì đó là mã nội bộ. Họ tên, SĐT, `NB-…` vẫn không khôi phục. Sau khi lược token, nếu còn nhãn mồ côi ("Ca :", "Mã ca :") thì bỏ cả nhãn. Test với mã ca `TEST-CLAUDE-02`.

## Tệp

`app/orchestration/ask.py`, `app/llm/case_context.py`, `config/prompts/**`, `tests/orchestration/**`, `tests/api/**` (chỉ test). Báo cáo: mục "fix-5".
**Cấm:** sửa `app/deid`, `app/verify`, đọc `.env`, mạng, cài gói, commit.

## Nghiệm thu

```
uv run ruff check app tests && uv run ruff format --check app
PYTHON_DOTENV_DISABLED=1 uv run pytest -q -p no:cacheprovider tests
```
