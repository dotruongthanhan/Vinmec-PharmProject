# Brief BHYT-B2 – Tra cứu BHYT theo thuốc (mốc 1): phần A máy chủ, phần B web

- **Ngày:** 02/12/2026.
- **Người làm:** agy `/swarm`, **hai worker** `gemini-4-neon-xhigh`, mỗi worker một phần. Hai phần **không đụng chung tệp nào**.
- **Không chạy lệnh:** mọi agent **KHÔNG gọi shell, không chạy lệnh nào**; chỉ đọc và ghi tệp. Claude chạy test, lint, build khi review.
- **Đọc trước:**
  - `AGENTS.md`;
  - `plan/plan-1.12-tra-cuu-dieu-kien-bhyt-thuoc.md` (mục 3.3–3.5a, 7.1, 11.1, 12, 14);
  - **`plan/api-hop-dong-v1.11-bhyt.md` (nguồn sự thật cho tên trường)**.
- **Định dạng dữ liệu đầu vào:** `plan/briefs/BHYT-B1-tach-danh-muc.md` mục 3.2–3.3. B1 đang chạy song song, **chưa có tệp thật**: dùng dữ liệu mẫu tự viết theo đúng định dạng đó.

## 0. Trạng thái khi giao lại (02/12, lượt 2)

Lượt 1 bị dừng giữa chừng:
- worker B đã sửa dở `web/src/api/{client,index,mock,mockLookup,types}.ts` (khoảng +135 dòng), chưa có `BhytSection.tsx`. Đọc `git diff -- web/src/api` (bằng cách đọc tệp) để làm tiếp, **không làm lại từ đầu**; sửa chỗ nào chưa khớp hợp đồng;
- worker A chưa ghi tệp nào.

Hợp đồng v1.11 vừa bổ sung `so_dong_chua_anh_xa`, `khop_theo_ten`, `do_tin_cay_anh_xa`.

## Phần A – Máy chủ (worker A)

### A.1. Tệp được tạo hoặc sửa

- Tạo:
  - `db/bhyt.sql`;
  - `app/bhyt/__init__.py`, `app/bhyt/models.py`, `app/bhyt/store.py`, `app/bhyt/nap.py`;
  - `data/kb_curated/bhyt/quy_dinh_chung.yaml`;
  - `tests/bhyt/` (test và tệp mẫu `tests/bhyt/fixtures/danh_muc_mau.jsonl`).
- Sửa:
  - `db/roles.sql`, chỉ nếu vòng lặp bật RLS và cấp quyền chưa tự phủ bảng mới;
  - `app/api/routes.py` và `app/api/schemas.py`, chỉ thêm, không đổi điểm cuối cũ;
  - `app/config/settings.py`, `config/settings.yaml`, chỉ thêm khối `bhyt`;
  - `app/container.py`, nếu cần dựng store;
  - `app/agent/tools/tra_thuoc.py`, thêm nhóm `bhyt`, cùng test liên quan trong `tests/agent/`.
- **Cấm:**
  - mọi tệp trong `web/`;
  - `data/kb_sources/`, `data/kb_staging/`, `tools/`;
  - các bảng và luật 7 yếu tố;
  - chạy DDL lên DB;
  - cài gói.

### A.2. Yêu cầu

1. **`db/bhyt.sql`** (lược đồ `tri_thuc`, theo plan mục 7.1):
   - Bảng `bhyt_van_ban`, `bhyt_danh_muc_dong` (khoá `dong_id`, có `thu_tu_dong`, `noi_dung_cho_phep jsonb`, `ty_le_thanh_toan int NULL`, `co_ty_le_theo_nhanh bool`, `ty_le_cac_gia_tri int[]`, `ghi_chu_nguyen_van`, `ghi_chu_dung_chung text[]`, `can_hoi_chan`, `trang_pdf_vbhn15`, `do_tin_cay_trich`, `trang_thai`, `nguon_ban_ghi_ids text[]`, `phien_ban`, `nguon_tep`, `nap_luc`).
   - Bảng nối `bhyt_danh_muc_hoat_chat (dong_id, hoat_chat_id, cach_khop)` có khoá ngoại sang `tri_thuc.tra_cuu_hoat_chat`.
   - Bảng `bhyt_tieu_chi` (để sẵn, mốc 1 chưa có dòng) và `bhyt_quy_dinh_chung`.
   - Có `CHECK` cho các giá trị liệt kê; chỉ mục theo `hoat_chat_id`.
   - Bật RLS, kiểm `db/roles.sql` cấp SELECT cho `bvienx_app` và quyền nạp cho `bvienx_loader`. Nếu `roles.sql` có test (`tests/**/test_roles_sql*`) thì cập nhật cho bảng mới.
2. **`app/bhyt/models.py`:** pydantic cho `DongDanhMuc`, `TieuChi`, `QuyDinhChung`, `VanBanBHYT`, `TraCuuBHYT`, đúng tên trường hợp đồng v1.11 mục 1–2.
3. **`app/bhyt/store.py`:** giao diện `BhytStore` với `tra_cuu(hoat_chat_id) -> TraCuuBHYT` và `van_ban() -> DanhSachVanBanBHYT`. Hai bản cài:
   - `FileBhytStore`: đọc `data/kb_curated/bhyt/danh_muc.jsonl` và `quy_dinh_chung.yaml`;
   - `PgBhytStore`: SQL tham số hoá, **không f-string trong SQL**; dùng lớp đọc DB sẵn có như `app/api/lookup.py`.

   Chọn store theo `bhyt.nguon` (`auto` / `file` / `db`), cùng cách `KB_SOURCE` đang làm. Quy tắc:
   - tách `don_chat` (tập hoạt chất = {id}) và `phoi_hop` (chứa id, `la_phoi_hop`), mỗi mảng tối đa 50;
   - hoạt chất có trong danh mục gốc nhưng không có dòng khớp mã: so tên theo hợp đồng v1.11 mục 1 (bằng nhau, chỉ với dòng chưa có mã, `khop_theo_ten`). Vẫn không có thì `thuoc_danh_muc=false` kèm `so_dong_chua_anh_xa`;
   - mang `do_tin_cay_anh_xa` của từng thành phần ra đầu ra. Một phiên khác (B1-fix-1) đang thêm trường này vào JSONL; dòng cũ không có trường thì coi là `tu_dong`;
   - chưa nạp danh mục: ném lỗi riêng để API trả 503 `bhyt_chua_nap`;
   - `ghi_chu_nguyen_van` cắt ở 4.000 ký tự;
   - **không** làm `khop_qua_muoi` ở đợt này (trục hoạt chất đã quy muối về gốc).
4. **`app/bhyt/nap.py`** (lệnh `uv run python -m app.bhyt.nap --nguon data/kb_staging/bhyt --dich file|db`):
   - đọc JSONL của B1, kiểm định dạng (pydantic);
   - kiểm mọi `hoat_chat_id` có trong `tra_cuu_hoat_chat`; dòng có mã lạ thì bỏ và liệt kê;
   - ghi `data/kb_curated/bhyt/danh_muc.jsonl` (đích `file`) hoặc nạp DB (đích `db`) qua `bvienx_loader`, trong một giao dịch, xoá rồi chèn lại theo `van_ban_id`;
   - in số dòng đã nạp.

   Không tự chạy.
5. **`data/kb_curated/bhyt/quy_dinh_chung.yaml`:** các quy định ở plan mục 3.5a. Mỗi mục có `ma`, `noi_dung` (viết lại ngắn, không chép dài), `can_cu` (TT 37/2024, Điều …, khoản …), `ap_dung` (`luu_y` / `kiem_duoc`). Gồm: `chi_dinh_bon_nguon`, `cap_cuu_khong_thay_the`, `khong_thanh_toan_rieng`, `muoi_dong_phan`, `dau_sao_hoi_chan`, `dieu_kien_co_so_cot_ghi_chu`, `thuoc_ung_thu`.
6. **API**, thêm vào `app/api/routes.py`, đặt cạnh `/thuoc/{hoat_chat_id}`:
   - `GET /api/bhyt/thuoc/{hoat_chat_id}` → `TraCuuBHYT`;
   - `GET /api/bhyt/van-ban` → `DanhSachVanBanBHYT`;
   - cùng phụ thuộc xác thực `Caller` như `/thuoc`; `Cache-Control: private, no-store`;
   - `hoat_chat_id`: `Path(max_length=80, pattern="^[a-z0-9_]+$")`;
   - lỗi: 404 (hoạt chất không có), 422 (sai mẫu), 503 `{"ma_loi":"bhyt_chua_nap"}`;
   - không ghi `hoat_chat_id` kèm thông tin người dùng vào log ở mức info.
7. **Trợ lý chat:** thêm `"bhyt"` vào `NhomQuyTac` trong `app/agent/tools/tra_thuoc.py`.
   - Mỗi dòng danh mục là một dòng căn cứ có mã `bang:bhyt_danh_muc_dong:<dong_id>` (dùng hàm tạo mã sẵn có, ≤ 120 ký tự).
   - Nội dung gồm đường dùng, hạng, tỷ lệ kèm "chưa tính mức hưởng của thẻ", dấu sao, ghi chú nguyên văn.
   - Giữ trần `_MAX_DONG`, `_MAX_KY_TU_NOI_DUNG`.
   - Store không có dữ liệu thì trả "chưa có dữ liệu BHYT", không lỗi.
8. **Test** `tests/bhyt/`, dùng `danh_muc_mau.jsonl` tự viết 8–10 dòng theo định dạng B1:
   - albumin (STT 463, 70%, ghi chú ≤ 2,5 g/dl);
   - isosorbid (STT 490, 2 dòng, không ghi chú);
   - levetiracetam (STT 151, dòng uống không ghi chú, dòng tiêm có ghi chú nơi dùng);
   - trastuzumab (STT 402, `co_ty_le_theo_nhanh`, tỷ lệ 60 và 50);
   - một dòng phối hợp có chứa một hoạt chất đơn đã có;
   - một dòng có dấu sao (meropenem).

   Kiểm:
   - store file trả đúng nhóm đơn chất và phối hợp;
   - hoạt chất không có dòng trả `thuoc_danh_muc=false`;
   - chưa nạp trả 503;
   - sai mẫu trả 422; không đăng nhập trả 401 (theo cách các test `/thuoc` hiện có làm);
   - header `no-store`;
   - nạp file chạy được trên tệp mẫu và bỏ dòng có mã hoạt chất lạ;
   - `tra_thuoc` nhóm `bhyt` trả dòng căn cứ đúng mã.

   Test DB (nếu viết) đánh dấu bỏ qua khi không có DB, như các test DB hiện có.

## Phần B – Web (worker B)

### B.1. Tệp được tạo hoặc sửa

- Tạo:
  - `web/src/features/lookup/BhytSection.tsx`;
  - test `web/src/features/lookup/__tests__/BhytSection.test.tsx`;
  - dữ liệu mẫu cho chế độ demo, trong `web/src/api/` (ví dụ `mockBhyt.ts`).
- Sửa:
  - `web/src/api/types.ts` (kiểu theo hợp đồng v1.11);
  - `web/src/api/client.ts` và lớp mock (`mock.ts` / `mockLookup.ts`): thêm hàm `getBhytThuoc(hoat_chat_id)` vào giao diện client và cả hai bản cài, để chế độ demo vẫn chạy;
  - `web/src/features/lookup/DrugDetailPage.tsx`: gắn khối, chỉ thêm.
- **Cấm:**
  - mọi tệp ngoài `web/`;
  - thêm gói npm;
  - `innerHTML` / `dangerouslySetInnerHTML`;
  - import tệp ngoài `web/` (Docker chỉ build trong `web/`).

### B.2. Yêu cầu (plan mục 11.1, 11.4; plan 1.4)

1. Khối "BHYT" đặt sau phần chế phẩm trong `DrugDetailPage`. Gọi `GET /api/bhyt/thuoc/{id}` riêng; lỗi ở khối này **không làm hỏng** cả trang.
2. Với mỗi dòng danh mục (nhóm **Đơn chất** trước, **Phối hợp** sau, có tiêu đề nhóm, mỗi dòng phối hợp ghi rõ thành phần), hiển thị:
   - Phụ lục, STT, trang (nếu có); đường dùng nguyên chữ.
   - "Cơ sở được dùng": 4 nhãn hạng (Hạng ĐB, I · Hạng II · Hạng III, IV · PK, trạm); có hay không thể hiện bằng **biểu tượng `lucide-react` kèm chữ**, không chỉ màu. Phụ lục II không hiện phần này.
   - "Tỷ lệ thanh toán của thuốc: 70 %" kèm dòng nhỏ "chưa tính mức hưởng của thẻ". Khi `co_ty_le_theo_nhanh`: "Tỷ lệ theo chỉ định: 60 %, 50 % – xem điều kiện".
   - Dấu sao: nhãn "Phải hội chẩn trước khi dùng (trừ cấp cứu)".
   - Điều kiện: **nguyên văn** trong khung trích dẫn; không có thì "Không có điều kiện riêng".
   - `trang_thai = cho_duoc_si_duyet` hoặc `do_tin_cay_trich` chưa đối chiếu: nhãn trung tính "Dữ liệu chưa được dược sĩ duyệt".
3. **Trạng thái:**
   - đang tải: khung xương;
   - 503 `bhyt_chua_nap`: "Chưa có dữ liệu BHYT";
   - `thuoc_danh_muc=false` và `so_dong_chua_anh_xa = 0`: "Không thuộc danh mục BHYT (TT 20/2022). Người bệnh tự chi trả." Màu trung tính, không đỏ;
   - `thuoc_danh_muc=false` và `so_dong_chua_anh_xa > 0`: "Không tìm thấy trong danh mục. Còn N dòng chưa nhận diện được hoạt chất; cần tra bảng gốc." Không khẳng định là không thuộc danh mục;
   - thành phần có `do_tin_cay_anh_xa = can_duyet` hoặc dòng `khop_theo_ten`: nhãn trung tính "Ánh xạ hoạt chất chờ duyệt";
   - lỗi khác: thông báo kèm nút thử lại.
4. **Chân khối:** "Căn cứ: Thông tư 20/2022/TT-BYT" kèm "Thông tin tham khảo theo văn bản, không thay giám định của BHXH."
5. **Không dùng chữ "Đạt"** ở bất kỳ đâu trong khối.
6. Dùng token màu và thành phần sẵn có của plan 1.4. Không màu cứng nội tuyến (có kiểm style-guard). Không ký tự ✓ ⚠ ✗.
7. Khung giữa hẹp 632 px: không cuộn ngang, chữ xuống dòng.
8. Dữ liệu mẫu cho chế độ demo gồm albumin, isosorbid, trastuzumab, levetiracetam, và một hoạt chất không thuộc danh mục.
9. **Test vitest:**
   - đơn chất và phối hợp hiện đúng nhóm;
   - tỷ lệ kèm câu "chưa tính mức hưởng";
   - nguyên văn ghi chú hiện đủ;
   - nhãn dấu sao;
   - trạng thái 503 và không thuộc danh mục;
   - không có chữ "Đạt".

## Nghiệm thu (Claude chạy)

- `uv run ruff check .`, `uv run ruff format --check` cho tệp mới; `uv run pytest tests/bhyt tests/agent tests/api -q` không trượt mới.
- `npm --prefix web run test`, `tsc`, `oxlint`, `vite build` đạt; grep `innerHTML|dangerouslySetInnerHTML` trong tệp mới rỗng.
- Sau khi B1 xong, Claude chạy nạp `--dich file`, mở 5173 với API thật: albumin, isosorbid, trastuzumab, levetiracetam hiện đúng như bảng HTML gốc.

## Trả về

Mỗi worker một báo cáo ngắn (≤ 300 từ): tệp đã sửa, giả định, việc chưa làm được, câu hỏi.
