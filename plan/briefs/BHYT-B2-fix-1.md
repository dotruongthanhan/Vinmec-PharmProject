# Brief BHYT-B2-fix-1 – Sửa nhóm đơn chất/phối hợp, thêm trường từ B1-fix-1, bật RLS

- **Ngày:** 02/12/2026.
- **Người làm:** agy `gemini-4-neon-xhigh`, một phiên. **KHÔNG gọi shell, không chạy lệnh.** Claude chạy test.
- **Đọc trước:** `AGENTS.md`, `plan/api-hop-dong-v1.11-bhyt.md` mục 1 (`DongDanhMuc` vừa thêm `dang_thay_the`, `thanh_phan_thieu`), `plan/briefs/BHYT-B2-tra-cuu-may-chu-va-web.md`.

## Lỗi Claude tìm thấy khi review (đã tái hiện bằng dữ liệu thật)

1. **Chia nhóm sai.** Trong `app/bhyt/store.py`, `_split_don_chat_phoi_hop` đưa dòng có từ 2 mã trở lên vào `phoi_hop`. Isosorbid (STT 490, `la_phoi_hop=false`, hai mã `isosorbide_dinitrate` và `isosorbide` là **dạng thay thế**) vì thế hiện "PHỐI HỢP (2)" kèm dòng "Thành phần: isosorbide dinitrate + isosorbide".
   - Quy tắc đúng: dòng có `la_phoi_hop=true` vào `phoi_hop`; còn lại vào `don_chat`.
   - Không so số mã. Dòng phối hợp chỉ khớp được một phần (ví dụ "Than hoạt + sorbitol" chỉ có `sorbitol`) vẫn có `la_phoi_hop=true` nên vẫn vào `phoi_hop`.
2. **Thiếu trường của B1-fix-1.** JSONL (`data/kb_staging/bhyt/danh_muc_pl1.jsonl`, `data/kb_curated/bhyt/danh_muc.jsonl`) đã có `dang_thay_the` (bool, chỉ có khi true) và `thanh_phan_thieu` (danh sách tên). Mô hình, bộ nạp, DDL, SQL đọc, kiểu TS và giao diện đều chưa mang hai trường này.
   - Ví dụ: dòng "Albumin + immuno globulin" chỉ ghi "Thành phần: albumin human, USP", người đọc tưởng đủ thành phần.
3. **Chưa bật RLS.** `db/bhyt.sql` chưa có `ALTER TABLE … ENABLE ROW LEVEL SECURITY` cho 5 bảng. `roles.sql` chỉ tạo policy, không bật RLS. Mẫu cần theo: `db/tu_dien.sql`.

## Phạm vi tệp

`app/bhyt/{models,store,nap}.py`, `app/api/schemas.py` (nếu xuất lại mô hình), `db/bhyt.sql`, `tests/bhyt/**`, `web/src/api/types.ts`, `web/src/api/mockBhyt.ts`, `web/src/features/lookup/BhytSection.tsx`, `web/src/features/lookup/__tests__/BhytSection.test.tsx`.

**Cấm:** tệp khác, `data/**`, `tools/**`, cài gói.

## Yêu cầu

1. **Sửa `_split_don_chat_phoi_hop`** theo quy tắc ở lỗi 1. Dòng `khop_theo_ten` không có mã vẫn vào nhóm theo `la_phoi_hop`.
2. **`DongDanhMuc`** thêm `dang_thay_the: bool = False` và `thanh_phan_thieu: list[str]` (mặc định rỗng, mỗi phần tử ≤ 200 ký tự, tối đa 20 phần tử).
   - Bộ nạp đọc hai trường, thiếu thì dùng mặc định.
   - DDL thêm cột `dang_thay_the boolean NOT NULL DEFAULT false`, `thanh_phan_thieu text[] NOT NULL DEFAULT '{}'`.
   - SQL của `PgBhytStore` đọc hai cột.
3. **`db/bhyt.sql`:** bật RLS cho `bhyt_van_ban`, `bhyt_danh_muc_dong`, `bhyt_danh_muc_hoat_chat`, `bhyt_tieu_chi`, `bhyt_quy_dinh_chung`.
4. **Web:**
   - `dang_thay_the=true`: dòng thành phần ghi "Một trong các dạng: A; B" thay cho "Thành phần: A + B".
   - `thanh_phan_thieu` không rỗng: thêm dòng "Thành phần chưa nhận diện: …" và nhãn trung tính "Ánh xạ hoạt chất chưa đủ".
   - Dữ liệu demo `mockBhyt.ts` cập nhật cho isosorbid (đơn chất, `dang_thay_the`) và một dòng phối hợp thiếu thành phần.
5. **Test:**
   - store: isosorbid ra `don_chat` 2 dòng, `phoi_hop` rỗng. "Than hoạt + sorbitol" (một mã) ra `phoi_hop` khi tra `sorbitol`. Hai trường mới đi ra API.
   - vitest: chữ "Một trong các dạng", "Thành phần chưa nhận diện".
   - Thêm dòng tương ứng vào `tests/bhyt/fixtures/danh_muc_mau.jsonl`.

## Nghiệm thu (Claude chạy)

- `pytest tests/bhyt tests/agent tests/api` đạt; ruff sạch; vitest, tsc, build đạt.
- Nạp lại file: tra `isosorbide` có 2 dòng đơn chất; tra `albumin_human_usp` thấy dòng phối hợp ghi thành phần chưa nhận diện "immuno globulin".
- `db/bhyt.sql` có 5 lệnh bật RLS.

## Trả về

Báo cáo ≤ 250 từ.
