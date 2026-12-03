# Brief BHYT-B6b – AI tìm bằng chứng: giao diện

- **Ngày:** 03/12/2026. **Người làm:** Codex `gpt-6.1-sol` xhigh (sau B6a). Được chạy trong `web/`: `npx vitest run`, `npx tsc -b`, `npx oxlint`, `npm run build`. Không mạng, không cài gói, không commit.
- **Đọc trước:** `AGENTS.md`; `plan/plan-1.4-he-thong-thiet-ke.md`; `plan/api-hop-dong-v1.11-bhyt.md` **mục 6** (`KetQuaBHYTAI`); mã `web/src/features/bhyt/{CaseBhytView,caseBhyt,useCaseBhyt}.tsx|ts`, `web/src/features/order-detail/OrderLineExpandedPanel.tsx`, `web/src/api/{client,types,mock,mockBhyt,index}.ts`; cách nút "Phân tích AI" hiện có gọi `POST/GET /api/cases/{ca_id}/ai` và hỏi lại trạng thái (tìm trong `web/src/features/`), để làm theo cùng mẫu.

## Yêu cầu

1. **API web:** kiểu TS đúng hợp đồng 6.3; `client.startCaseBhytAi(caId, {chayLai})`, `client.getCaseBhytAi(caId)`; bản mock trả một kết quả có `co_bang_chung` cho một ca `DEMO-*` có nhãn BHYT `can_xem`/`khong_du_du_lieu`, một `khong_thay`, và trạng thái `tat` cho ca khác.
2. **Không tự chạy.** Trong đoạn "Điều kiện thanh toán BHYT" của ngăn mở rộng (chỉ khi dòng có lá `can_duoc_si_xem`/`khong_du_du_lieu`): nút **"AI tìm bằng chứng trong diễn biến"** (biểu tượng `lucide` Sparkles hoặc tương tự, kiểu nút phụ). Bấm → `POST`, rồi hỏi lại `GET` theo khoảng như nút AI hiện có, dừng khi `xong`/`loi`/`tat` hoặc rời ca. Một ca chỉ một việc; nút ở các dòng khác của cùng ca dùng chung kết quả (không gọi lại). Có "Chạy lại" khi đã xong.
3. **Hiển thị trong cây kết quả:** dưới lá có `tieu_chi_id` khớp:
   - `co_bang_chung`: khối trích nguyên văn `trich_doan` (in nghiêng hoặc khối trích), dòng phụ `loai_ban_ghi` + `ban_ghi_id` (`RecordId` sẵn có), nhãn tông **trung tính/thông tin** "AI tìm thấy, chờ dược sĩ xác nhận". **Không đổi** trạng thái lá, nhãn dòng, màu dòng, `ket_luan`.
   - `khong_thay`: một dòng chữ nhỏ `fg-subtle` "AI không thấy trong văn bản tự do".
4. **Trạng thái:** đang chạy (vòng quay nhỏ + "AI đang đọc diễn biến…"), lỗi ("AI chưa đọc được, kết quả theo bộ luật vẫn giữ nguyên" – không đỏ), `tat` (ẩn nút, có `title` lý do), 429 (thông báo thời gian chờ như nút AI hiện có), `canh_bao` (danh sách nhỏ thu gọn).
5. Không `innerHTML`; chuỗi dài cắt bằng CSS; không `console.log` nội dung ca.

**Được sửa:** `web/src/api/*`, `web/src/features/bhyt/*`, `web/src/features/order-detail/OrderLineExpandedPanel.tsx` (chỉ nếu cần truyền dữ liệu), test tương ứng. **Cấm:** sửa `app/`, `data/`, thêm thư viện, đổi hành vi phần khác.

## Test

- Bấm nút → gọi POST đúng một lần, hỏi lại GET tới `xong`; lá khớp hiện trích đoạn + nhãn "AI tìm thấy, chờ dược sĩ xác nhận"; nhãn dòng (`BHYT · …`) **không đổi**.
- `khong_thay` hiện câu phụ; `loi` hiện câu trung tính, cây kết quả vẫn đủ; `tat` không có nút.
- Dòng không có lá cần tìm → không có nút.
- Rời ca khi đang hỏi lại → dừng hỏi (không gọi tiếp).

## Nghiệm thu

vitest, tsc, oxlint (giữ cảnh báo cũ), build sạch. Claude chụp ảnh trên 5173 với API thật và LLM thật (ca BHYT-06, BHYT-14). Báo cáo ≤ 150 từ.
