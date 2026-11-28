# FIX-PROD-28-11 – Lỗi phía mã khi kiểm production 28/11

Người làm: Codex `gpt-6.1-terra` xhigh. Được chạy ruff, pytest (`PYTHON_DOTENV_DISABLED=1`), vitest, tsc. Không đọc `.env`, không mạng, không cài gói, không commit. Bối cảnh: `plan/TRACKING.md` dòng `KIEM-PROD-28-11`.

## Yêu cầu

1. **Vẽ hình thất bại do đặc tả sai cột** (vết `8a2361dd`). Mô hình bỏ `tinh_chi_so`, đặc tả trỏ cột không tồn tại 2 lần (`cot_khong_ton_tai`) rồi `het_luot_ve`. Câu trả lời cho dược sĩ còn lộ "hệ thống đã đạt giới hạn gọi vẽ biểu đồ… (lượt vẽ trước bị từ chối do hết lượt vẽ)".
   - Lời `tu_choi` của `ve_bieu_do` gửi LLM phải kèm **danh sách cột hợp lệ của từng `ds-n` trong lượt** (tên + kiểu, gọn, ≤ 600 ký tự), và gợi ý tool tạo bộ dữ liệu còn thiếu. Ví dụ đặc tả trỏ cột lưới CrCl mà chưa có bộ của `tinh_chi_so` thì gợi ý "gọi tinh_chi_so (cockcroft_gault) để có lưới CrCl".
   - Không lộ lý do nội bộ cho dược sĩ: lọc câu chứa "giới hạn gọi vẽ", "hết lượt vẽ", "ve_bieu_do", tên tool, mã `ds-n`/`mh-n` khỏi câu trả lời cuối (cùng chỗ lọc câu nhắc hình hiện có). Khi người dùng đã xin vẽ mà không có hình thì giữ dòng cố định "Chưa dựng được hình cho câu hỏi này."
   - Test: đặc tả sai cột → lời từ chối có danh sách cột và gợi ý; câu trả lời có cụm nội bộ → bị lọc.
2. **Bảng xét nghiệm cắt chữ khi mở trợ lý.** Ở chế độ hẹp, cột "Đánh giá" hiện "Cao hơn tham chiế…", dòng hướng dẫn "Bấm vào một hàng để xem đồ thị diễn biến chỉ số" bị cắt mép phải. Theo plan 1.4 mục 4.1: chữ lâm sàng không bị cắt, phải xuống dòng; không có cuộn ngang. Sửa `LabsTabContent.tsx`/CSS `ui3-*`. Test vitest markup: các ô này không dùng `truncate`/`text-ellipsis`/`white-space: nowrap`.
3. **Số "16.0"** trong câu LLM. Số đi vào prompt từ dữ liệu ca hoặc kết quả tool (`app/llm/case_context.py`, văn bản tool, tóm tắt bộ dữ liệu) phải định dạng thống nhất: bỏ `.0` thừa, phần lẻ dùng dấu phẩy kiểu Việt. Dùng **một** hàm định dạng dùng chung. Không đổi giá trị trong dữ liệu cấu trúc. Bộ kiểm số vẫn khớp (test).
4. **"Mã y lệnh [đã che]"** trong câu trả lời chế độ chung. Mã y lệnh/chi tiết y lệnh giả lập (`YL-…`, `CT-…`) là mã nội bộ như mã ca. Khôi phục giống cách đã làm với mã ca ở `EVAL-GEMINI-fix-2`, chỉ cho mã thuộc các ca trong phạm vi. Họ tên, SĐT, `NB-…` vẫn che. Đồng thời, nếu còn token che không khôi phục được, đổi chuỗi hiển thị `[đã che]` thành bỏ hẳn cụm đó cho câu đọc tự nhiên (ghi cách làm). Test.
5. **Câu chào được trả lời "…hệ thống DEMO-01"** (chế độ chung, "xin chao, day la test tu dev"). Tìm vì sao mã ca chen vào: có thể ngữ cảnh chung đưa mã ca đầu tiên như tên hệ thống, hoặc tóm tắt ngữ cảnh. Sửa nếu do mã. Nếu do mô hình thì ghi trong báo cáo.
6. **Trang tra cứu thuốc** hiện "Nguồn: tri_thuc.tra_cuu_hoat_chat" (tên bảng nội bộ). Đổi thành nhãn người đọc được, ví dụ "Kho tra cứu hoạt chất (DDInter, RxNav, nhãn FDA)", lấy từ ánh xạ trong mã web. Không hiện tên bảng/lược đồ ở bất kỳ trang tra cứu nào (rà `DrugDetailPage`, `InteractionLookupPage`, trang công thức).
7. **Trợ năng:**
   - tab "Thẩm định" trong `[role=tablist]` chi tiết hồ sơ không có tên truy cập (nhãn chỉ là biểu tượng/số), thêm `aria-label`;
   - rà các `button` không có tên trong khung trợ lý (nút mở rộng nguồn, nút phản hồi…) và trong tabpanel thẩm định, thêm `aria-label`;
   - ô tìm hồ sơ trên máy tính có `aria-label="Tìm kiếm hồ sơ trên điện thoại"`: nhãn đúng theo bố cục ("Tìm kiếm hồ sơ").
   - Test vitest: mọi `button` và `[role=tab]` trong các component này có tên truy cập.
8. **Tra tương tác: gõ nhanh gộp 2 thuốc.** Gõ "warfarin", Enter ngay (gợi ý chưa về), gõ "fluconazol", Enter → một thẻ "warfarinfluconazol". Enter phải luôn chốt **chữ đang gõ** thành một thẻ, kể cả khi danh sách gợi ý chưa tải; gợi ý về trễ không được ghi đè ô. Test vitest mô phỏng gợi ý trả về chậm.

## Tệp

`app/agent/**`, `app/orchestration/ask.py`, `app/llm/case_context.py`, `app/deid/**` (chỉ đọc, trừ khi bắt buộc cho mục 4, ghi lý do), `config/prompts/**`, `web/src/features/order-detail/**`, `web/src/features/assistant/**`, `web/src/features/lookup/**`, `web/src/features/orders/**`, `web/src/features/findings/**`, `web/src/styles/globals.css`, test tương ứng. Báo cáo: `plan/briefs/FIX-PROD-28-11-bao-cao.md`.
**Cấm:** sửa `app/verify` (trừ test xác nhận khớp), đọc `.env`, mạng, cài gói, commit.

## Nghiệm thu (Claude chạy)

```
uv run ruff check app tests && uv run ruff format --check app
PYTHON_DOTENV_DISABLED=1 uv run pytest -q -p no:cacheprovider tests
cd web && npx tsc -b --noEmit && npx oxlint && npx vitest run && npx vite build
```

Claude kiểm lại trên 5173 + production sau deploy: bảng xét nghiệm khi mở trợ lý, vẽ thang liều, hỏi chung warfarin, tra tương tác gõ nhanh.
