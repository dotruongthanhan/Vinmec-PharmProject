# Brief BHYT-B6b-fix-1 – Làm nốt giao diện AI tìm bằng chứng (Codex hết quota giữa chừng)

- **Ngày:** 03/12/2026. **Người làm:** agy `gemini-4-neon-high`. **KHÔNG gọi công cụ shell** (không chạy lệnh, không cài gói, không mạng, không commit). Chỉ đọc và sửa tệp trong `web/`. Claude tự chạy vitest/tsc/oxlint/build và chụp ảnh.
- **Đọc trước:** `AGENTS.md`; `plan/briefs/BHYT-B6b-ai-bang-chung-giao-dien.md` (brief gốc – yêu cầu đầy đủ); `plan/api-hop-dong-v1.11-bhyt.md` mục 6; phần Codex đã làm (chưa commit): `web/src/api/{client,types,mock,mockBhyt,index}.ts`, `web/src/features/bhyt/{caseBhytAi.ts,useCaseBhytAi.ts,CaseBhytView.tsx,caseBhyt.ts,useCaseBhyt.ts}` và test `web/src/features/bhyt/__tests__/{CaseBhytAiView.test.tsx,caseBhytAi.test.ts,caseBhytAiApi.test.ts}`; nơi hiển thị đoạn BHYT trong ngăn mở rộng: `web/src/features/order-detail/OrderLineExpandedPanel.tsx`.

## Tình trạng (Claude kiểm)

- tsc sạch; vitest 539/540 qua.
- Test hỏng: `CaseBhytAiView.test.tsx` "bấm nút gọi POST một lần…" – thiếu danh sách cảnh báo thu gọn (`<details><summary>…`) hiển thị `canh_bao` (ví dụ "Bỏ trích dẫn không khớp nguyên văn").
- **Trên 5173 với API thật (ca BHYT-06, dòng Glucosamin, nhãn "BHYT · chưa đủ bằng chứng"): mở ngăn mở rộng, không có nút "AI tìm bằng chứng trong diễn biến".** Hook `useCaseBhytAi` đã được import trong `CaseBhytView.tsx` nhưng nút/khối chưa được hiển thị ở đoạn "Điều kiện thanh toán BHYT" trong ngăn mở rộng thật (kiểm `OrderLineExpandedPanel.tsx` truyền gì vào `CaseBhytView`, và điều kiện hiện nút: dòng có lá `can_duoc_si_xem` / `khong_du_du_lieu`).
- API thật chạy đúng: `POST /api/cases/BHYT-06/bhyt/ai` → `GET` trả `xong`, `dong[0].bang_chung_ai[0]` = `{tieu_chi_id: "TT-20-2022:PL1:80:1:TC2", nhan_dinh: "co_bang_chung", ban_ghi_id: "DB-BHYT-06-02", loai_ban_ghi: "dien_bien", trich_doan: "Khám khớp gối phải: … mức độ trung bình."}`.

## Việc

1. Hiện nút và kết quả AI trong ngăn mở rộng thật theo brief gốc mục 2–4 (nút chỉ khi dòng có lá cần tìm; một việc mỗi ca dùng chung cho các dòng; đang chạy / lỗi trung tính / `tat` ẩn nút / 429; "Chạy lại").
2. Trích đoạn hiện dưới đúng lá theo `tieu_chi_id` (+ `nhom`, `chi_tiet_y_lenh_id`), nhãn trung tính "AI tìm thấy, chờ dược sĩ xác nhận", `RecordId` cho `ban_ghi_id`; `khong_thay` một dòng chữ nhỏ. **Không đổi** trạng thái lá, nhãn dòng, màu.
3. `canh_bao`: danh sách thu gọn `<details><summary>Cảnh báo (n)</summary><ul>…</ul></details>` để test hiện có qua.
4. Không sửa test để cho qua trừ khi test sai so với brief gốc (nêu lý do trong báo cáo). Không `innerHTML`.

## Trả về

Báo cáo ≤ 150 từ: tệp sửa, chỗ nối nút vào ngăn mở rộng.
