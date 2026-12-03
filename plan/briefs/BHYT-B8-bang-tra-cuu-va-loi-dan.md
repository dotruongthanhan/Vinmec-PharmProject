# Brief BHYT-B8 – Khối tra cứu BHYT dạng bảng; lời dặn tác tử phải tra công cụ trước khi nói "không có nguồn"

- **Ngày:** 03/12/2026. **Người làm:** Codex `gpt-6.1-sol` xhigh. Được chạy trong `web/`: `npx vitest run`, `npx tsc -b`, `npx oxlint`, `npm run build`; ở gốc: `uv run ruff check app tests`, `uv run pytest -q tests/agent tests/orchestration`. Không mạng, không cài gói, không gọi LLM thật, không commit.
- **Đọc trước:** `AGENTS.md`; `plan/plan-1.4-he-thong-thiet-ke.md` (mục `DataTable` dòng ~172, bảng nhiều cột chế độ gọn ~148, màu theo nghĩa, thang chữ); `plan/api-hop-dong-v1.11-bhyt.md` mục 1 (`TraCuuBHYT`, `DongDanhMuc`); mã `web/src/features/lookup/BhytSection.tsx` (505 dòng, `BhytRowCard`, `BhytSectionView`), `web/src/components/ui/data-table.tsx`, `expand-button.tsx`, `badge.tsx`, `tooltip.tsx`; nơi dùng: `web/src/features/bhyt/BhytLookupPage.tsx`, `web/src/features/lookup/DrugDetailPage.tsx`; test sẵn có của hai trang.

## Phần A – Khối BHYT theo hoạt chất: từ thẻ sang bảng

**Chủ kho phản ánh (ảnh 03/12):** tra paracetamol ra 16 thẻ lớn, mỗi thẻ lặp lại cùng nội dung (nhóm tác dụng, cơ sở, tỷ lệ, "Không có điều kiện riêng", nhãn "Dữ liệu chưa được dược sĩ duyệt"), chỉ khác nhau một chút (thẻ 1 tiêm, thẻ 2 uống/đặt). Khó nhìn. Muốn **một bảng** bố cục hợp lý.

Dữ liệu paracetamol (`GET /api/bhyt/thuoc/acetaminophen`): `don_chat` 2 dòng (STT 56: tiêm – hạng ĐB/I, II, III/IV; uống, đặt – thêm PK/trạm; đều 100%, không ghi chú), `phoi_hop` 14 dòng.

### Bố cục mới (thay `BhytRowCard` bằng bảng; giữ đầu khối, trạng thái tải/lỗi/404/503 như cũ)

1. **Đầu khối** (giữ): tên hoạt chất, số dòng danh mục. Nhãn **"Dữ liệu chưa được dược sĩ duyệt" hiện một lần** ở đầu khối nếu có ít nhất một dòng `trang_thai != da_duyet` (không lặp từng dòng). Câu "Tỷ lệ chưa tính mức hưởng của thẻ" một lần ở đầu bảng hoặc chân bảng.
2. **Hai nhóm bảng**: "Đơn chất (n)" và "Phối hợp (n)". Nhóm phối hợp **thu gọn mặc định nếu > 5 dòng** (hiện 5 dòng đầu + nút "Xem thêm n dòng"); đơn chất luôn mở.
3. **Cột (bề rộng đầy đủ)**, theo `DataTable` của plan 1.4 (đầu bảng `surface-muted`, chữ nhỏ hoa, dòng 36 px, không sọc, số canh phải):

| Cột | Nội dung |
| :--- | :--- |
| STT | `PL I · 56` (chữ đơn cách nhỏ) |
| Thuốc trong danh mục | `ten_hoat_chat_van_ban`; dòng phụ `fg-subtle`: nhóm tác dụng **chỉ hiện khi khác dòng trước** (tránh lặp). Dấu nhỏ có tooltip khi ánh xạ hoạt chất chờ duyệt / khớp theo tên |
| Đường dùng | `duong_dung_van_ban` |
| Nơi được dùng | Bốn ô nhỏ cố định thứ tự **ĐB–I · II · III–IV · PK** dạng dấu ✓ / — (biểu tượng `lucide` + `aria-label` "Hạng II: được dùng" / "không dùng"); đầu cột có chú giải ngắn. Thay bốn viên chip dài hiện tại |
| Tỷ lệ | `100%`, `70%`, hoặc "50–100% theo nhánh" (dùng lại `formatRateText`); canh phải |
| Điều kiện | "—" nếu không có ghi chú; có ghi chú → một dòng cắt bằng CSS (không cắt dữ liệu) + biểu tượng hội chẩn nếu `can_hoi_chan` + nút mở dòng |

4. **Mở dòng** (chỉ dòng có ghi chú, tiêu chí, ghi chú dùng chung, hoặc khớp theo tên): ngăn bên dưới, rộng bằng bảng, chứa **nguyên văn ghi chú** (khối trích), danh sách tiêu chí đã tách (như cũ), ghi chú dùng chung, mã dòng (`dong_id`, chữ đơn cách nhỏ), độ tin cậy trích. Dùng lại phần hiển thị chi tiết của `BhytRowCard` nếu được; bàn phím mở/thu được, `aria-expanded`.
5. **Gộp dòng trùng:** hai dòng cùng STT, cùng tên, cùng tỷ lệ, cùng ghi chú, cùng tiêu chí **và** cùng tập hạng thì gộp một dòng với đường dùng nối bằng "; ". Paracetamol STT 56 **không** gộp (khác hạng PK) – vẫn 2 dòng nhưng chỉ khác ở cột Đường dùng và Nơi được dùng, dễ so.
6. **Khung hẹp** (< 720 px, ví dụ khung giữa 632 px khi mở trợ lý; và trang thuốc): **chế độ gọn** theo plan 1.4 mục bảng nhiều cột: mỗi dòng còn 2 cột – "Thuốc" (tên; dòng phụ: `PL I · 56 · Tiêm`) và cột phải (tỷ lệ + bốn dấu hạng nhỏ); điều kiện vào ngăn mở. Không cuộn ngang trang.
7. Đường dẫn "Tra cứu BHYT của hoạt chất" và các nơi khác dùng `BhytSectionView` vẫn chạy (trang thuốc `DrugDetailPage` cũng đổi sang bảng – chấp nhận).
8. Không `innerHTML`/`dangerouslySetInnerHTML`; mọi trạng thái có chữ; biểu tượng có nhãn hoặc `aria-hidden`.

## Phần B – Lời dặn tác tử (một câu)

Đánh giá thật 03/12 (`plan/reports/danh-gia-hoi-dap/chung-b7b-2026-12-03/`): 5/30 câu chung tác tử trả "không có nguồn" **mà không gọi công cụ nào** (HD-CH-019, 021, 022, 023, 025; 3 câu kháng sinh lẽ ra tra `tra_thuoc` nhóm kháng sinh quản lý). Thêm **một câu** vào `config/prompts/tac_tu.v1.md` (mục quy tắc chung, gần câu về chế độ chung): trước khi kết luận không có dữ liệu hoặc không có nguồn cho câu hỏi về một thuốc hay hoạt chất, phải gọi ít nhất một công cụ tra cứu phù hợp (`tra_thuoc`, `tra_tuong_tac`, `tim_doan_nguon`); chỉ được nói không có nguồn khi công cụ không trả kết quả. Không đổi câu khác, không đổi mã. Nếu có test khoá nội dung lời dặn, cập nhật.

**Được sửa:** `web/src/features/lookup/BhytSection.tsx` (và tách tệp con trong `web/src/features/lookup/` hoặc `web/src/features/bhyt/` nếu cần), test web liên quan, `config/prompts/tac_tu.v1.md`. **Cấm:** sửa `app/`, `db/`, `data/`, API, kiểu dữ liệu hợp đồng; thêm thư viện.

## Test (vitest)

- Paracetamol giả (2 đơn chất như trên + 7 phối hợp): một bảng đơn chất 2 dòng, một bảng phối hợp hiện 5 dòng + "Xem thêm 2 dòng"; nhãn "chưa được dược sĩ duyệt" xuất hiện **đúng một lần**; dòng tiêm có dấu PK "không dùng", dòng uống có "được dùng" (theo `aria-label`).
- Gộp dòng trùng: hai dòng chỉ khác đường dùng và cùng hạng → một dòng "Uống; Tiêm".
- Dòng có ghi chú: nút mở → hiện nguyên văn và tiêu chí; dòng không ghi chú hiện "—", không có nút mở.
- Chế độ gọn: dựng ở bề rộng hẹp (hoặc qua prop/hook đo bề rộng có thể giả) → 2 cột, có `PL I · 56 · Tiêm`.
- Test cũ của trang thuốc, trang tra cứu BHYT, trạng thái 404/503 vẫn xanh (sửa khẳng định chỉ nơi phụ thuộc cấu trúc thẻ cũ, nêu trong báo cáo).

## Nghiệm thu

Trong `web/`: vitest, tsc, oxlint (giữ cảnh báo cũ), build sạch. Ở gốc: ruff sạch, `pytest -q tests/agent tests/orchestration` 0 lỗi. Claude chụp ảnh trên 5173 (paracetamol, albumin, meropenem; rộng đầy đủ và 632 px; sáng và tối) và chạy lại đánh giá thật 30 câu chung. Báo cáo ≤ 250 từ.
