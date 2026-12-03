# Brief BHYT-B4b – Phiếu hội chẩn, đối tượng thanh toán và 16 ca BHYT lên DB; khớp theo tên gọi (Ringer lactat, Oresol)

- **Ngày:** 02/12/2026.
- **Người làm:** agy `gemini-4-neon-xhigh`. **Không gọi shell, không gọi mạng, không cài gói, không commit.** Claude chạy test, DDL trên RDS và lệnh nạp.
- **Đọc trước:** `AGENTS.md`; `plan/briefs/BHYT-B4-bo-cham-theo-ca.md` và các bản fix-1..3; `plan/plan-1.12-tra-cuu-dieu-kien-bhyt-thuoc.md` mục 7.3, 13; mã `app/domain/models.py` (`PhieuHoiChan`, `doi_tuong_thanh_toan` đã thêm ở B4), `app/db/{mapping,reader,sources,engine,cli}.py`, `db/schema.sql`, `db/roles.sql`, `app/bhyt/evaluator.py`, `app/bhyt/store.py`, `tests/bhyt/fixtures/ca/*.json`, `data/mock/demo/*.json` (định dạng ca).

## 1. Bối cảnh

B4 xong: bộ chấm chạy được trên 77 hồ sơ ở chế độ DB. Còn hai chỗ hở:
1. `PhieuHoiChan` và `ChiTietYLenh.doi_tuong_thanh_toan` mới có ở mô hình và ca dạng tệp. Ca đọc từ DB luôn rỗng hai trường này, nên bản demo chạy DB không có ca nào "đạt nhờ phiếu hội chẩn". 16 ca BHYT (17 tệp) mới nằm trong `tests/bhyt/fixtures/ca/`, chưa có trong hàng đợi.
2. "Ringer lactat 500 mL" và "Oresol (gói pha 200 mL)" (ca HS-039, HS-040) ra `khong_ap_dung` vì bộ phân giải không ra hoạt chất. Trong TT 20 có dòng `TT-20-2022:PL1:1001:1` "Ringer lactat" (tiêm truyền, `thanh_phan` rỗng vì tên ghép) và `985:1` "Natri clorid + kali clorid + natri citrat + glucose khan" (uống, chính là oresol).

## 2. Phạm vi tệp

**Được tạo hoặc sửa:**
- `db/bhyt_b4b.sql` (mới): DDL idempotent (mục 3.1);
- `db/schema.sql`, `db/roles.sql`: thêm đúng phần của mục 3.1 để dựng mới từ đầu cũng có;
- `app/db/mapping.py`, `app/db/reader.py`, `app/db/sources.py`, `app/db/cli.py`, `app/db/engine.py` (chỉ nếu cần): đọc/ghi hai trường mới và thư mục ca mới;
- `data/mock/bhyt/BHYT-01.json` … `BHYT-16b.json` (mới, mục 3.2);
- `app/bhyt/evaluator.py`, `app/bhyt/store.py`, `app/bhyt/models.py`, `app/config/settings.py`, `config/settings.yaml`: khớp theo tên gọi (mục 3.3);
- test trong `tests/bhyt/`, `tests/db/`.

**Cấm:** sửa `data/mock/demo/*`, `data/mock/hoso_gia_lap/*`, `data/kb_curated/**` (Claude tự tạo tệp tên gọi ở mục 3.3), `web/`, `app/rules/`, `app/agent/`, `plan/`.

## 3. Yêu cầu

### 3.1. DB

`db/bhyt_b4b.sql`, idempotent, trong một giao dịch:
- `ALTER TABLE nghiep_vu.chi_tiet_y_lenh ADD COLUMN IF NOT EXISTS doi_tuong_thanh_toan text CHECK (doi_tuong_thanh_toan IS NULL OR doi_tuong_thanh_toan IN ('bhyt','dich_vu','tu_tuc'))` (đặt tên ràng buộc, kiểm tồn tại trước khi thêm).
- `CREATE TABLE IF NOT EXISTS nghiep_vu.phieu_hoi_chan`: `phieu_hoi_chan_id text PK`, `dot_dieu_tri_id text NOT NULL REFERENCES nghiep_vu.dot_dieu_tri`, `thoi_diem timestamptz NOT NULL`, `ly_do text CHECK (length ≤ 500)`, `thanh_phan_vai_tro text[] NOT NULL DEFAULT '{}'`, `ket_luan text CHECK (length ≤ 1000)`, `hoat_chat_ids text[] NOT NULL DEFAULT '{}'`, `nap_luc`, `nguon_tep`. Chỉ mục theo `dot_dieu_tri_id`.
- `ENABLE ROW LEVEL SECURITY`; GRANT và chính sách giống các bảng `nghiep_vu` khác trong `db/roles.sql` (app đọc; loader ghi). Viết rõ GRANT/POLICY trong tệp vì `roles.sql` không chạy nguyên được trên RDS.
- Bỏ `doi_tuong_thanh_toan` khỏi danh sách loại trừ trong `app/db/mapping.py` (Claude đã thêm tạm ở B4) và thêm bảng `phieu_hoi_chan` vào mapping, bộ đọc (`build_case` điền `CaBenh.phieu_hoi_chan`), bộ nạp, `verify`.
- Bộ đọc phải chạy được cả khi bảng `phieu_hoi_chan` **chưa tồn tại** (DB cũ): bắt lỗi "undefined table" một lần, trả rỗng, không làm hỏng việc đọc ca. Có test.

### 3.2. 16 ca BHYT vào hàng đợi

- Tạo `data/mock/bhyt/` chứa 17 ca từ `tests/bhyt/fixtures/ca/`, **đúng định dạng `data/mock/demo/*.json`** mà bộ nạp và chế độ tệp đọc được (bổ sung trường còn thiếu để giao diện hiện ổn: khoa, mô tả ngắn, sinh hiệu cân nặng/chiều cao, chẩn đoán, diễn biến ngắn). Tên người bệnh và mã đều giả; không có dữ liệu thật. Kết quả chấm BHYT của từng ca **phải giữ nguyên** như đáp án B4 (test so).
- `app/db/sources.py`: thêm `"bhyt"` vào danh sách thư mục ca (thư mục không có thì bỏ qua, không báo lỗi). Chế độ tệp (`CASE_SOURCE=file`) cũng phải đọc thêm thư mục này nếu cách đọc hiện tại dựa vào `case_dir` – xem `config/settings.yaml` `case_dir` và bộ đọc tệp, thêm cấu hình `case_dirs_bo_sung: ["data/mock/bhyt"]` nếu cần.
- `app/db/cli.py`: thêm tuỳ chọn `load cases --chi-thu-muc bhyt` để **chỉ** upsert ca của thư mục đó (không chạm ca khác, không `--replace`). Claude sẽ dùng lệnh này trên RDS.
- Test: đọc 17 ca từ `data/mock/bhyt` → `CaBenh` hợp lệ; chấm BHYT ra đúng bảng đáp án B4; ánh xạ ca → hàng DB → đọc lại (`comparison_dump`) giữ nguyên `phieu_hoi_chan` và `doi_tuong_thanh_toan`.

### 3.3. Khớp theo tên gọi

Claude sẽ tạo `data/kb_curated/bhyt/ten_goi_khac.yaml`:

```yaml
- ten_goi: "ringer lactat"          # khoá đã bỏ dấu, chữ thường
  dong_ids: ["TT-20-2022:PL1:1001:1"]
  ghi_chu: "Ringer lactat (natri clorid + natri lactat + kali clorid + calci clorid)"
  trang_thai: cho_duoc_si_duyet
- ten_goi: "oresol"
  dong_ids: ["TT-20-2022:PL1:985:1"]
  ghi_chu: "Oresol = natri clorid + kali clorid + natri citrat + glucose khan"
  trang_thai: cho_duoc_si_duyet
```

- Cấu hình `bhyt.ten_goi_khac_tep` (mặc định đường dẫn trên). Thiếu tệp → không có tên gọi, không lỗi.
- `BhytStore` thêm `dong_theo_id(dong_ids) -> list[DongDanhMuc]` (tệp và DB; DB dùng truy vấn tham số, có đệm như `tra_cuu`).
- Bộ chấm: khi `resolve` **không ra thành phần nào** (kể cả dòng `khac`/`dinh_duong` mà bộ phân giải trả `khong_ap_dung`), lấy tên hiển thị của dòng (ưu tiên `ten_tu_do`, rồi tên thuốc), bỏ dấu, chữ thường; nếu **bắt đầu bằng** một `ten_goi` (theo ranh giới từ) → lấy các dòng danh mục đó làm ứng viên, lọc đường dùng như thường, chấm bước 4–5. Gắn `luu_y` "Khớp theo tên gọi \"Ringer lactat\", chờ dược sĩ duyệt." và `du_lieu_chua_duyet = true`. `hoat_chat_ids` lấy từ `thanh_phan` của dòng danh mục (có thể rỗng).
- Không khớp tên gọi → giữ hành vi cũ.
- Test: "Ringer lactat 500 mL" truyền tĩnh mạch (`khac`) → `dat`, `dong_danh_muc.dong_id = 1001:1`; "Oresol (gói pha 200 mL)" uống → `dat`, `985:1`; "Xét nghiệm creatinin" vẫn `khong_ap_dung`; "Ringer" đứng giữa câu không khớp.

## 4. Nghiệm thu (Claude chạy)

```
uv run ruff check app tests
uv run ruff format --check <tệp đã sửa>
uv run pytest -q
uv run python -m app.db load cases --chi-thu-muc bhyt --dry-run
```

Sau đó Claude chạy `db/bhyt_b4b.sql` trên RDS, nạp 17 ca, và e2e `GET /api/cases/BHYT-08/bhyt` ra `dat` nhờ phiếu hội chẩn đọc từ DB.

## 5. Trả về

Báo cáo ≤ 300 từ: tệp đã tạo/sửa, quyết định ngoài brief, việc chưa làm.
