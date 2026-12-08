# Brief BHYT-B7b – Bật vòng tác tử cho chế độ hỏi chung

- **Ngày:** 03/12/2026. **Người làm:** Codex `gpt-6.1-sol` xhigh. Được chạy `uv run ruff`, `uv run pytest`. Không kết nối DB thật, không gọi LLM thật, không mạng, không cài gói, không commit.
- **Chủ kho chốt 03/12:** chế độ chung dùng vòng tác tử có công cụ như chế độ ca (thay vì chuyển cho bộ hỏi chung cũ).
- **Đọc trước:** `AGENTS.md`; `plan/plan-1.9-agentic-rag-cong-cu-va-phan-quyen.md` (mục chính sách công cụ, chế độ chung); `plan/api-hop-dong-v1.9-gioi-han-bao-mat.md`; mã `app/agent/asker.py` (`ask`, `ask_global`), `app/agent/nodes.py` (các chỗ `assert ctx.ca is not None` ở ~282, ~753, ~889 và dòng ~199), `app/agent/graph*.py`, `app/agent/tools/{base,gateway,policy}.py`, `config/tool_policy.yaml` (đã có `che_do.chung.cam`), `app/orchestration/ask.py` (`ask_global`, `_build_global_summary` ~1876–2060: cách bộ cũ dựng tóm tắt nhiều ca và che định danh), `app/container.py` (~325–356), `config/prompts/tac_tu.v1.md`, `app/eval/hoi_dap.py`.

## Vấn đề

Đánh giá thật 03/12 (`plan/reports/danh-gia-hoi-dap/bhyt-2026-12-03-chung-lan2/`): câu chung "điều kiện BHYT albumin STT 463", "meropenem dùng ở hạng nào" trượt ở cả hai engine. `AgenticAsker.ask_global` chuyển thẳng cho bộ hỏi chung cũ (chỉ có tóm tắt danh sách y lệnh, công cụ ghi cứng `["danh_sach_y_lenh","bo_luat"]`), nên `tra_thuoc` (nhóm `bhyt`), `tra_tuong_tac`, `tim_doan_nguon` không bao giờ được gọi ở chế độ chung, dù `che_do_cho_phep` và `tool_policy.yaml` đã cho phép.

## Yêu cầu

1. `AgenticAsker.ask_global` chạy **cùng đồ thị tác tử** với `ToolContext(che_do="chung", ca=None, …)`. Công cụ lọc theo `che_do_cho_phep` + `tool_policy.yaml` (đã có: chung cấm `tinh_chi_so`, `lay_du_lieu_ca`, `ve_bieu_do`). Không thêm công cụ mới.
2. **Ngữ cảnh chế độ chung:** dùng lại tóm tắt nhiều ca mà bộ cũ dựng (`_build_global_summary`) và **đúng cách che định danh của bộ cũ** (phiên che với định danh đã biết của mọi ca trong danh sách). Tách hàm dùng chung nếu cần, không chép logic. Mã ca (`HS-…`, `DEMO-…`, `BHYT-…`) được phép hiện như bộ cũ; tên, ngày sinh, số BHYT, điện thoại… không được vào prompt.
3. Sửa các nút trong `nodes.py` đang `assert ctx.ca is not None` để có nhánh `che_do == "chung"`: không dựng gói ca, danh sách số/mã hợp lệ lấy từ tóm tắt chung và kết quả công cụ; kiểm chứng trích dẫn vẫn chạy (trích `bang`, `tai_lieu` từ công cụ). Không nới kiểm chứng ở chế độ ca.
4. **Đường lui:** cờ cấu hình (ví dụ `agent.che_do_chung: tac_tu | co_dinh`, mặc định `tac_tu`) để quay về bộ cũ không cần sửa mã. Lỗi đồ thị ở chế độ chung → trả `loi` như chế độ ca (không im lặng chuyển bộ cũ, để đánh giá thấy lỗi thật).
5. **Trần:** giữ trần số vòng và số lần gọi công cụ như chế độ ca (`max_turns`, `so_lan_goi_toi_da`), thời gian chờ như cũ; tóm tắt chung giữ trần độ dài hiện có.
6. Lời dặn `tac_tu.v1.md`: chỉ thêm (nếu cần) một câu nói ở chế độ chung không có ca đang mở, dùng công cụ tra cứu theo thuốc; không đổi câu khác.
7. `app/eval/hoi_dap.py`: `tools_called` của engine agentic ở chế độ chung phải là công cụ thật đã gọi (không còn chuỗi cứng).

**Được sửa:** `app/agent/*`, `app/orchestration/ask.py` (chỉ tách hàm dùng chung), `app/container.py`, `app/config/settings.py` + `config/settings.yaml` (cờ đường lui), `config/prompts/tac_tu.v1.md` (một câu), `app/eval/hoi_dap.py` (nếu cần), test liên quan. **Cấm:** sửa `web/`, `db/`, `data/`, `config/tool_policy.yaml` (trừ khi thiếu thật – báo trước trong báo cáo), luật, bộ chấm BHYT; gọi LLM thật.

## Test (LLM giả)

- Chế độ chung: LLM giả yêu cầu gọi `tra_thuoc` với `nhom_quy_tac=bhyt` cho albumin → công cụ chạy, câu trả lời có trích `bang` và qua kiểm chứng; `cong_cu_da_goi` có `tra_thuoc`.
- Chế độ chung: LLM giả gọi `lay_du_lieu_ca` / `tinh_chi_so` / `ve_bieu_do` → Gateway từ chối, không chạy.
- Prompt gửi LLM ở chế độ chung không chứa tên, ngày sinh, số BHYT giả của các ca (dùng định danh giả của bộ test hiện có); có mã ca.
- Cờ `co_dinh` → đi bộ cũ như trước.
- Test chế độ ca hiện có giữ xanh, không sửa khẳng định.

## Nghiệm thu

`uv run ruff check app tests` sạch; `uv run pytest -q` 0 lỗi (riêng `test_suggest_index_build_and_query_latency` có thể chậm khi máy bận). Sau đó Claude chạy đánh giá thật: 4 câu chung BHYT và 30 câu chung của `cau_hoi_v1.jsonl` (so với bộ cũ, không được tụt). Báo cáo ≤ 250 từ: tệp sửa, cách dựng ngữ cảnh chung, cờ đường lui.
