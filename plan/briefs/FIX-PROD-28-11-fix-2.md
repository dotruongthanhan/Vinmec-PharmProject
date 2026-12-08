# FIX-PROD-28-11-fix-2 – Định dạng số mất làm tròn; gợi ý CrCl gắn vô điều kiện

Người làm: Codex `gpt-6.1-terra` xhigh. Đọc `plan/briefs/FIX-PROD-28-11.md` và `-bao-cao.md`.

## Claude review

1. `app/llm/case_context.py::_format_num` đổi từ `f"{value:.6f}".rstrip(...)` sang `str(number)`. Mất làm tròn: số dấu phẩy động như `0.1+0.2` ra `0,30000000000000004`, số rất nhỏ ra `1e-05`. Sửa: làm tròn tối đa 6 chữ số thập phân, không ký hiệu khoa học, bỏ số 0 thừa, dấu phẩy thập phân. Giữ `16.0 → 16`, `2.5 → 2,5`. Test với `0.1+0.2`, `1e-5`, `16.0`, `2.5`, `-0.75`, số nguyên lớn. Bộ kiểm số vẫn khớp (test có sẵn).
2. `app/agent/tools/gateway.py` (~dòng 606): gợi ý "gọi tinh_chi_so (cockcroft_gault) để có lưới CrCl" đang thêm vào **mọi** lời từ chối `cot_khong_ton_tai`. Chỉ thêm khi đặc tả trỏ tới cột liên quan CrCl/lưới liều (tên cột chứa `crcl`, `clcr`, `luoi`, `do_thanh_thai`…) **và** trong lượt chưa có bộ dữ liệu từ `tinh_chi_so`. Test cả hai nhánh.
3. Phần cắt 600 ký tự: cắt ở ranh giới mục (`; `), không cắt giữa tên cột.
4. `gateway.py` import hàm riêng `_format_num` từ `case_context`: đổi thành tên công khai (ví dụ `format_num`) và dùng ở `ask.py`, `gateway.py`, `case_context.py`, các tool.

## Tệp

`app/llm/case_context.py`, `app/agent/tools/**`, `app/orchestration/ask.py`, `tests/llm/**`, `tests/agent/**`, `tests/verify/test_number.py`. Báo cáo: mục "fix-2" trong `plan/briefs/FIX-PROD-28-11-bao-cao.md`.
**Cấm:** sửa `app/verify`, `web/`, đọc `.env`, mạng, cài gói, commit.

## Nghiệm thu

```
uv run ruff check app tests && uv run ruff format --check app
PYTHON_DOTENV_DISABLED=1 uv run pytest -q -p no:cacheprovider tests
```
