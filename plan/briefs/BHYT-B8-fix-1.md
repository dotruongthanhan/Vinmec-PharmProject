# Brief BHYT-B8-fix-1 – Sửa bố cục bảng BHYT theo góp ý chủ kho

- **Ngày:** 03/12/2026. **Người làm:** Codex `gpt-6.1-sol` xhigh (tiếp sau B8). Được chạy trong `web/`: `npx vitest run`, `npx tsc -b`, `npx oxlint`, `npm run build`. Không mạng, không cài gói, không commit.
- **Đọc trước:** `plan/briefs/BHYT-B8-bang-tra-cuu-va-loi-dan.md` (brief gốc, các yêu cầu còn hiệu lực trừ chỗ bị thay dưới đây); mã B8 vừa làm `web/src/features/lookup/BhytTable.tsx`, `BhytSection.tsx` và test.

## Chủ kho góp ý (xem trên 5173, paracetamol)

1. **Cột STT lỗi:** "PL I · 56" gãy thành hai dòng trong cột hẹp.
2. **Mô tả thuốc (nhóm tác dụng) chưa tách cột riêng:** đang dính dưới tên thuốc.
3. **Thuốc phối hợp gộp chung một ô** ("Paracetamol + chlorpheniramin"): muốn tách hoạt chất này với hoạt chất kia thành hai cột cho dễ nhìn. Dòng phụ "Thành phần: paracetamol + chlorpheniramine" lặp lại, thừa.
4. Nhóm phối hợp hiện đủ 14 dòng (chưa thu gọn còn 5 như brief gốc) – kiểm lại.

## Bố cục mới

**Bảng đơn chất** – cột: `Phụ lục` | `STT` | `Hoạt chất (tên trong danh mục)` | `Nhóm tác dụng` | `Đường dùng` | `Nơi được dùng` (4 dấu) | `Tỷ lệ` | `Điều kiện`.

**Bảng phối hợp** – cột: `Phụ lục` | `STT` | `Hoạt chất tra` | `Phối hợp với` | `Nhóm tác dụng` | `Đường dùng` | `Nơi được dùng` | `Tỷ lệ` | `Điều kiện`.
- `Hoạt chất tra`: tên của hoạt chất đang tra lấy từ tên trong danh mục (ví dụ "Paracetamol").
- `Phối hợp với`: các thành phần còn lại, mỗi thành phần một dòng trong ô (ví dụ "Chlorpheniramin"; "Codein phosphat"). Tách theo `ten_hoat_chat_van_ban` bằng dấu `+` (cắt khoảng trắng), xác định phần "hoạt chất tra" bằng `thanh_phan[].hoat_chat_id == hoat_chat_id` đang tra (thứ tự trong `thanh_phan` khớp thứ tự tên; nếu không khớp được thì phần đầu là hoạt chất tra và ghi nguyên tên ở `title`). Bỏ dòng "Thành phần: …".
- Nếu dòng có `thanh_phan_thieu` thì thêm dấu nhỏ có tooltip "Thành phần chưa ánh xạ: …".

**Chung cho hai bảng:**
- `Phụ lục` và `STT` là **hai cột hẹp riêng**, chữ số đều cột, không xuống dòng (`white-space: nowrap`). Nếu cả bảng cùng một phụ lục, vẫn giữ cột (ngắn: "I").
- `Nhóm tác dụng`: cột riêng, chữ nhỏ `fg-muted`, tối đa 2 dòng (cắt bằng CSS, `title` đủ chữ); **chỉ hiện ở dòng đầu của mỗi nhóm liên tiếp**, dòng sau cùng nhóm để trống (giảm lặp) – hoặc hiện nhóm làm **dòng tiêu đề nhóm** trải ngang bảng nếu đẹp hơn; chọn một và nêu trong báo cáo.
- Đầu cột không xuống dòng ("Đường dùng", "Nơi được dùng"); chú giải `ĐB–I · II · III–IV · PK` dưới đầu cột "Nơi được dùng" giữ.
- Bảng không cuộn ngang ở bề rộng đầy đủ (khung giữa ~1000 px); nếu không đủ chỗ thì `Nhóm tác dụng` là cột đầu tiên được ẩn vào ngăn mở dòng.
- **Chế độ gọn (< 720 px):** giữ như brief gốc (2 cột), nhưng dòng phụ đổi thành `PL I · STT 57 · Uống` và với phối hợp hiện "Phối hợp với: Chlorpheniramin".
- Thu gọn nhóm phối hợp > 5 dòng (5 dòng + "Xem thêm n dòng") – đảm bảo hoạt động thật.

**Được sửa:** `web/src/features/lookup/BhytTable.tsx`, `BhytSection.tsx`, test liên quan. **Cấm:** sửa `app/`, API, kiểu hợp đồng; thêm thư viện; `innerHTML`.

## Test

- Paracetamol giả: bảng đơn chất có cột "Phụ lục", "STT" (giá trị `56`, không chứa "PL I ·"), cột "Nhóm tác dụng" riêng.
- Phối hợp "Paracetamol + chlorpheniramin": ô "Hoạt chất tra" = "Paracetamol", ô "Phối hợp với" = "chlorpheniramin"; không còn chữ "Thành phần:".
- Ba thành phần "A + B + C" tra B → "Hoạt chất tra" B, "Phối hợp với" A và C.
- 14 dòng phối hợp → hiện 5 + "Xem thêm 9 dòng"; bấm → hiện 14.
- Chế độ gọn giữ đúng.

## Nghiệm thu

vitest, tsc, oxlint (giữ cảnh báo cũ), build sạch. Claude chụp ảnh lại trên 5173. Báo cáo ≤ 150 từ.
