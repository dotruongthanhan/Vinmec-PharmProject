# Brief BHYT-B5 – Giao diện BHYT: nhãn trong y lệnh, chi tiết trong ngăn mở rộng, mục "Tra cứu BHYT"

- **Ngày:** 03/12/2026.
- **Người làm:** agy `gemini-4-neon-xhigh` (hết quota thì Codex `gpt-6.1-sol` xhigh). **Không gọi shell (agy), không gọi mạng, không cài gói, không commit.** Claude chạy vitest, tsc, oxlint, build và chụp ảnh trên 5173.
- **Đọc trước (bắt buộc):**
  - `AGENTS.md`; `plan/plan-1.4-he-thong-thiet-ke.md` (màu theo nghĩa, thang chữ, thành phần; **bắt buộc theo**);
  - `plan/plan-1.12-tra-cuu-dieu-kien-bhyt-thuoc.md` mục 9.2 (nhãn kết luận, **không bao giờ "Đạt" xanh trơn**), 11, 14, và mục 18 Q1–Q2 (chủ kho chốt);
  - `plan/api-hop-dong-v1.11-bhyt.md` mục 1, **4** (`KetQuaBHYTCa`, `KetQuaDongBHYT`, `NutKetQua`), 5;
  - mã: `web/src/features/order-detail/{OrderDetailView,UnifiedOrderLinesTable,OrderLineExpandedPanel}.tsx`, `web/src/lib/unifiedOrderLines.ts`, `web/src/features/lookup/{BhytSection,DrugSearchPage,DrugDetailPage,DrugNameCombobox}.tsx`, `web/src/features/sidebar/SidebarNav.tsx`, `web/src/app/router.tsx`, `web/src/api/{client,types,mock,mockBhyt,index}.ts` và test sẵn có cạnh các tệp này.

## 1. Chủ kho chốt (02/12)

- **Ai cũng tra được** (mọi người dùng đăng nhập).
- **Trong y lệnh, tình trạng BHYT của từng dòng thuốc hiện trực tiếp**, giống cách chẩn đoán đang hiện cho người bệnh: không bắt bấm sang thẻ khác mới thấy.
- **Thêm mục "Tra cứu BHYT" ở thanh bên, ngay dưới "Tính toán"**, để dược sĩ tự tra lại theo thuốc.
- Cơ sở: **"Bệnh viện X giả lập hạng I"** – phải hiện đúng chuỗi `co_so.ten_hien_thi` ở chỗ nhắc cơ sở.

## 2. Phạm vi tệp

**Được tạo hoặc sửa:** `web/src/api/{types,client,mock,mockBhyt,index}.ts`; `web/src/features/order-detail/{OrderDetailView,UnifiedOrderLinesTable,OrderLineExpandedPanel}.tsx`; tệp mới `web/src/features/bhyt/*` (thành phần BHYT theo ca, trang tra cứu BHYT); `web/src/features/lookup/BhytSection.tsx` (chỉ để dùng lại, không đổi hành vi trang thuốc); `web/src/features/sidebar/SidebarNav.tsx`; `web/src/app/router.tsx`; test `__tests__` tương ứng.

**Cấm:** sửa `app/`, `db/`, `data/`, `tests/` (Python), `plan/`; thêm thư viện; dùng `innerHTML`/`dangerouslySetInnerHTML`; đổi hành vi các thẻ, bảng hiện có ngoài phần nêu dưới.

## 3. Yêu cầu

### 3.1. API phía web

- Kiểu TS cho `KetQuaBHYTCa`, `KetQuaDongBHYT`, `NutKetQua`, `BangChungBHYT`, `TieuChiTomTat`, `CoSoBHYT` đúng hợp đồng v1.11 mục 4 (tên trường y hệt).
- `client.getCaseBhyt(caId, {signal})` gọi `GET /api/cases/{ca_id}/bhyt`; 503 `{"ma_loi":"bhyt_chua_nap"}` → trạng thái "Chưa có dữ liệu BHYT" (không coi là lỗi đỏ); 404 → như ca không có.
- Bản mock (chế độ demo không máy chủ): trả kết quả cho các ca mock hiện có (`DEMO-*`) dựng từ dữ liệu mock tra cứu đang có, có đủ các kết luận để xem giao diện: ít nhất một `dat` 70%, một `can_xem` (hội chẩn), một `khong_du_du_lieu`, một `ngoai_danh_muc`, một `khong_ap_dung`.
- Gọi **một lần mỗi ca** khi mở chi tiết ca, song song với tải ca, không chặn hiển thị bảng; lỗi thì bảng vẫn hiện, nhãn BHYT hiện "—" kèm tooltip lý do.

### 3.2. Nhãn BHYT ngay trong bảng y lệnh (`UnifiedOrderLinesTable`)

- **Không thêm cột** (bảng đã 9 cột, khung giữa có lúc chỉ ~632 px). Đặt một **nhãn nhỏ dưới tên thuốc** trong ô "Tên thuốc", cùng dòng chữ phụ. Ghép theo `chi_tiet_y_lenh_id` (và `nhom` cho dòng đang dùng).
- Nội dung nhãn (luôn có chữ, không chỉ màu; tông theo plan 1.4, **trung tính khi `du_lieu_chua_duyet`**, không dùng xanh thành công khi chưa duyệt):

| `ket_luan` | Nhãn |
| :--- | :--- |
| `dat` | `BHYT 70% · đủ điều kiện ghi trong DM` |
| `can_xem` | `BHYT · chưa đạt điều kiện` |
| `khong_du_du_lieu` | `BHYT · chưa đủ bằng chứng` (có `ty_le_neu_dat` thì thêm ` · nếu đạt 70%`) |
| `ngoai_danh_muc` | `Ngoài danh mục BHYT` |
| `khong_ap_dung` | không hiện nhãn |

  Khi `du_lieu_chua_duyet` thêm dấu hiệu nhỏ (biểu tượng `lucide-react` + `aria-label`/tooltip "Dữ liệu chưa được dược sĩ duyệt"). Nhãn **không làm đổi màu nền dòng** (màu dòng vẫn theo mức lâm sàng).
- Nhãn có `title`/tooltip là `tom_tat`. Nhãn là phần tử tĩnh; bấm dòng vẫn mở ngăn như cũ.

### 3.3. Chi tiết trong ngăn mở rộng (`OrderLineExpandedPanel`)

Thêm đoạn **"Điều kiện thanh toán BHYT"** (đặt sau phần nhận định hiện có), gồm:
- dòng tiêu đề: `nhan_hien_thi`, tỷ lệ (chỉ khi `dat`) kèm "chưa tính mức hưởng của thẻ", nhãn "dữ liệu chưa duyệt" nếu có;
- `tom_tat`;
- dòng danh mục: "Phụ lục I · STT 463 · Tiêm truyền" và **nguyên văn ghi chú** (`dong_danh_muc.ghi_chu_nguyen_van`) trong khối trích, có nút thu gọn nếu dài;
- **cây kết quả** dạng danh sách lồng: mỗi nút ghi phép bằng chữ ("Cần tất cả", "Chỉ cần một", "Phải có …, trừ khi …", "Chỉ áp dụng tại …"), trạng thái bằng chữ + biểu tượng (`Đạt`, `Không đạt`, `Chưa có dữ liệu`, `Cần dược sĩ xem` – ở cấp **tiêu chí** được dùng chữ "Đạt"), `mo_ta`, `giai_thich`, và bằng chứng (`bang_chung[].mo_ta`, nhãn "có sau khi dùng" nếu `sau_khi_dung`). Nhánh `ngoai_pham_vi` thu gọn mặc định, ghi "Không áp dụng tại cơ sở này";
- `dong_ung_vien` (nếu có): liệt kê mã dòng;
- `luu_y` dạng danh sách;
- câu miễn trừ `mien_tru` và tên cơ sở `co_so.ten_hien_thi`;
- liên kết "Tra cứu BHYT của hoạt chất" → `/app/bhyt/{hoat_chat_id}` (hoạt chất đầu tiên), không mở tab mới.
- Dòng `khong_ap_dung`: đoạn này chỉ một câu `tom_tat`.

### 3.4. Mục "Tra cứu BHYT" (thanh bên + trang)

- `SidebarNav`: thêm mục `{ section: 'bhyt', to: '/app/bhyt', label: 'Tra cứu BHYT', icon: <lucide phù hợp, ví dụ ShieldCheck hoặc BadgePercent> }` **ngay dưới "Tính toán"**; trạng thái `aria-current` đúng; chế độ thu gọn có tooltip.
- `router.tsx`: `/app/bhyt` và `/app/bhyt/:hoat_chat_id`.
- Trang: ô tìm thuốc dùng lại `DrugNameCombobox` (gợi ý hoạt chất như trang tra cứu thuốc); chọn xong điều hướng `/app/bhyt/{id}` và hiện `BhytSection` (dùng lại nguyên khối mốc 1) cho hoạt chất đó; đầu trang ghi văn bản căn cứ (`GET /api/bhyt/van-ban`), tên cơ sở giả lập, câu miễn trừ. Có trạng thái rỗng (chưa chọn thuốc), đang tải, lỗi, 404 hoạt chất, 503 chưa nạp.
- Bố cục theo các trang tra cứu hiện có (`LookupWorkspace`), có breadcrumb "Tra cứu BHYT".

### 3.5. Trợ năng và bảo mật

- Mọi trạng thái có chữ; biểu tượng có `aria-hidden` hoặc nhãn; vùng cây kết quả có tiêu đề; điều hướng bàn phím mở/thu nhánh được.
- Không render HTML từ dữ liệu; chuỗi dài cắt hiển thị bằng CSS, không cắt dữ liệu.
- Không ghi `console.log` nội dung ca.

## 4. Test (vitest)

- Nhãn trong bảng: đủ 5 kết luận (bảng trên), không nhãn với `khong_ap_dung`, dấu chưa duyệt, không có chữ "Đạt" trơn ở cấp dòng.
- Ngăn mở rộng: hiện nguyên văn, cây có các phép, bằng chứng, nhánh ngoài phạm vi thu gọn, liên kết tra cứu.
- Lỗi/503: bảng vẫn hiện, nhãn "—".
- Thanh bên có "Tra cứu BHYT" ngay sau "Tính toán" (cả thu gọn và mở).
- Trang tra cứu BHYT: rỗng → chọn thuốc → hiện khối; 404; 503.
- Test cũ của bảng y lệnh, thanh bên, trang thuốc vẫn xanh (cập nhật khẳng định số mục thanh bên nếu có).

## 5. Nghiệm thu (Claude chạy, trong `web/`)

```
npx vitest run
npx tsc -b
npx oxlint
npm run build
```

Claude chụp ảnh trên 5173 + API thật: một ca có nhãn `dat`, `can_xem`, `khong_du_du_lieu`, ngăn mở rộng của BHYT-01 và BHYT-10, trang `/app/bhyt/albumin_human_usp`, ở bề rộng đầy đủ và khung giữa ~632 px (mở trợ lý), cả nền sáng và tối.

## 6. Trả về

Báo cáo ≤ 300 từ: tệp đã tạo/sửa, quyết định giao diện ngoài brief, việc chưa làm.
