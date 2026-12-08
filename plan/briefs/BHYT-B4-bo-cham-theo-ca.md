# Brief BHYT-B4 – Bộ chấm điều kiện BHYT theo ca và API `GET /api/cases/{ca_id}/bhyt`

- **Ngày:** 02/12/2026.
- **Người làm:** agy `gemini-4-neon-xhigh`. **Không gọi công cụ shell, không gọi mạng, không cài gói, không commit.** Claude chạy test, lint, kiểm độc lập.
- **Đọc trước (bắt buộc):**
  - `AGENTS.md`;
  - `plan/plan-1.12-tra-cuu-dieu-kien-bhyt-thuoc.md`: mục 7.2 (cây điều kiện, logic ba giá trị, "không thấy ≠ không đạt", nút `chi_ap_dung_tai`), 9.1, 9.2, 13, 14;
  - `plan/api-hop-dong-v1.11-bhyt.md` mục 0, 1, **4** (hợp đồng phải theo đúng), 5;
  - `plan/briefs/BHYT-B3-tach-tieu-chi.md` mục 2 (định dạng tiêu chí);
  - mã hiện có: `app/bhyt/{models,store,nap}.py`, `app/domain/models.py` (`CaBenh`), `app/kb/resolver/resolver.py` (`resolve_line`), `app/calc/renal.py` (`cockcroft_gault`), `app/api/{routes,service,schemas}.py` (cách `get_case` lấy ca và báo 404), `app/container.py`, `tests/bhyt/*`.

## 1. Bối cảnh

Mốc 1 (tra cứu theo thuốc) đã xong và đã commit. Đợt B3 đã dịch 228 dòng có điều kiện thành cây điều kiện và 476 tiêu chí, lưu ở `data/kb_curated/bhyt/tieu_chi/phan_01.yaml` … `phan_06.yaml` (định dạng ở brief B3 mục 2; **chỉ đọc, không sửa các tệp này**). B4 viết bộ chấm theo ca và một điểm cuối API. Chưa làm giao diện (B5).

**Chủ kho chốt:** Bệnh viện X giả lập **hạng I**, đa khoa, có khoa cơ xương khớp, và phải ghi rõ chữ "giả lập" ở mọi chỗ nhắc cơ sở.

## 2. Phạm vi tệp

**Được tạo hoặc sửa:**
- `config/bhyt/co_so.yaml` (mới);
- `app/bhyt/tieu_chi.py` (mới): đọc và kiểm YAML tiêu chí, gộp vào dòng danh mục;
- `app/bhyt/duong_dung.py` (mới): chuẩn hoá đường dùng của dòng y lệnh về nhóm của danh mục;
- `app/bhyt/evaluator.py` (mới): bộ chấm;
- `app/bhyt/models.py`, `app/bhyt/store.py`, `app/bhyt/nap.py`: chỉ phần cần cho B4 (mục 3.2, 3.6);
- `app/domain/models.py`: thêm trường tuỳ chọn (mục 3.5), **không đổi trường cũ**;
- `app/api/routes.py`, `app/api/schemas.py`, `app/api/service.py`, `app/container.py`, `app/config/settings.py`, `config/settings.yaml`: chỉ phần thêm điểm cuối mới;
- `db/bhyt_b4.sql` (mới): sửa ràng buộc CHECK (mục 3.6);
- `tests/bhyt/` (test mới và tệp mẫu mới), `tests/bhyt/fixtures/ca/` (16 ca mẫu, mục 4).

**Cấm:** sửa `web/`, `app/rules/`, `app/agent/`, `data/` (mọi tệp dữ liệu, kể cả tiêu chí), `db/` khác `db/bhyt_b4.sql`, các ca `data/mock/*`, `plan/`. Không thêm thư viện.

## 3. Yêu cầu

### 3.1. `config/bhyt/co_so.yaml`

```yaml
ma_co_so: "BVX-GIA-LAP"
ten_hien_thi: "Bệnh viện X giả lập hạng I"
la_gia_lap: true
hang: "I"
ma_hang_danh_muc: "DB_I"        # cột hạng của TT 20 gộp "đặc biệt, I"
loai_benh_vien: "da_khoa"
danh_sach_khoa: ["co_xuong_khop", "noi", "ngoai", "hoi_suc_tich_cuc", "cap_cuu", "ung_buou"]
thuoc_vuot_hang_da_dang_ky: []  # [{hoat_chat_id, nhom_duong_dung}]
cua_so_xet_nghiem_ngay_mac_dinh: 7
xet_nghiem_sau_khi_dung_gio: 6
```

Đọc bằng mô hình pydantic `extra="forbid"`; đường dẫn đặt ở `bhyt.co_so` trong `config/settings.yaml`. Thiếu tệp thì API trả 503 `bhyt_chua_nap`, không đoán.

### 3.2. Tiêu chí (`app/bhyt/tieu_chi.py`)

- Đọc mọi `data/kb_curated/bhyt/tieu_chi/phan_*.yaml` (thư mục đặt ở `bhyt.thu_muc_tieu_chi`). Kiểm như mục 4 brief B3: `doan_nguyen_van` là chuỗi con (trừ `"(*)"`), cây và tiêu chí khớp hai chiều, khoá nút hợp lệ, mã hạng hợp lệ, `dong_id` không trùng giữa các phần. Sai thì báo lỗi rõ tệp và `dong_id`, **không bỏ qua im lặng**.
- Gộp vào `DongDanhMuc`: `tieu_chi`, `bieu_thuc_dieu_kien`. Thêm vào `TieuChi` các trường `nguon_bang_chung: str | None`, giữ `trang_thai`. Thêm vào dòng `ty_le_mac_dinh` nếu cần (không đổi nghĩa `ty_le_thanh_toan` cũ).
- **Cả hai chế độ** phải thấy tiêu chí:
  - `FileBhytStore`: gộp lúc đọc;
  - `nap.py --dich db`: gộp trước khi ghi `bhyt_danh_muc_dong.bieu_thuc_dieu_kien` và `bhyt_tieu_chi` (thêm cột `nguon_bang_chung` vào lệnh INSERT); `PgBhytStore` đọc lại được (đã có `_fetch_criteria`).
- Mô hình `loai` tiêu chí là `Literal` gồm đủ các loại của brief B3 mục 2.2.

### 3.3. Đường dùng (`app/bhyt/duong_dung.py`)

Hàm thuần `nhom_duong_dung(van_ban: str | None) -> str | None`, trả một trong `uong`, `tiem`, `dung_ngoai`, `dat`, `ho_hap`, `nho_mat_tai_mui`, `khac`. Bỏ dấu, chữ thường, khớp từ khoá: "uống", "ngậm", "nhai" → `uong`; "tiêm", "truyền", "tĩnh mạch", "bắp", "dưới da", "IV", "IM", "SC" → `tiem`; "bôi", "dán", "ngoài da" → `dung_ngoai`; "đặt", "trực tràng", "âm đạo" → `dat`; "hít", "khí dung", "xịt mũi họng"… → `ho_hap`; "nhỏ mắt", "nhỏ tai", "nhỏ mũi" → `nho_mat_tai_mui`. Không khớp: `None`. Có test bảng cho mọi giá trị `duong_dung` đang có trong `data/mock/demo/*.json` và `data/mock/hoso_gia_lap/*.json` (đọc tệp trong test để lấy danh sách, khẳng định không giá trị nào ra `None` trừ khi cố ý liệt kê).

### 3.4. Bộ chấm (`app/bhyt/evaluator.py`)

Hàm thuần, không I/O, không gọi LLM, không đọc đồng hồ hệ thống (thời điểm lấy từ dữ liệu ca):

```python
def evaluate_case(ca: CaBenh, resolve: Callable[[CaBenh, ChiTietYLenh], KetQuaPhanGiai],
                  store: BhytStore, co_so: CoSoBHYT) -> KetQuaBHYTCa
```

**Luồng một dòng** (plan 9.1):
1. `khong_ap_dung` nếu `loai_san_pham != "thuoc"` hoặc `doi_tuong_thanh_toan in {"tu_tuc", "dich_vu"}`.
2. `resolve(ca, line)` → mã hoạt chất **trục** (`thanh_phan[].hoat_chat_id`). Không có thành phần: `khong_du_du_lieu`, "chưa xác định được hoạt chất".
3. Tìm dòng danh mục: với mỗi hoạt chất gọi `store.tra_cuu(...)`, gom các dòng có **tập hoạt chất bằng đúng** tập của dòng thuốc. Lọc theo `nhom_duong_dung` của dòng y lệnh (dùng `line.duong_dung`, thiếu thì `Thuoc.duong_dung` trong `danh_muc_thuoc`). Kết quả:
   - 0 dòng (kể cả `HoatChatKhongTonTaiError`): `ngoai_danh_muc`;
   - 1 dòng: chấm tiếp;
   - nhiều dòng (hoặc đường dùng `None` mà có > 1 dòng): `khong_du_du_lieu`, điền `dong_ung_vien`, không chấm cây.
4. Mức dòng: `co_so.ma_hang_danh_muc` không nằm trong `noi_dung_cho_phep.hang` (và không có trong `thuoc_vuot_hang_da_dang_ky`) → `can_xem`, lý do "cơ sở không thuộc hạng được dùng". Phụ lục II không có cột hạng: bỏ qua bước này.
5. Chấm cây `bieu_thuc_dieu_kien` (null → coi như `dat`), rồi kết luận theo bảng 9.2:
   - cây `dat` → `dat`; cây `khong_dat` → `can_xem`; còn lại → `khong_du_du_lieu`;
   - `can_hoi_chan` mà cây không có cặp `HC0`/`HC1`: không tự thêm, ghi `luu_y`.

**Phép gộp** đúng bảng plan 7.2 (ba giá trị; "chưa rõ" = `khong_du_du_lieu` hoặc `can_duoc_si_xem`; khi gộp ra "chưa rõ" thì lấy `khong_du_du_lieu` nếu có con `khong_du_du_lieu`, ngược lại `can_duoc_si_xem`):
- `tat_ca`: có con `khong_dat` → `khong_dat`; mọi con `dat` (kể cả danh sách rỗng) → `dat`; còn lại chưa rõ.
- `mot_trong`: có con `dat` → `dat`; mọi con `khong_dat` → `khong_dat`; còn lại chưa rõ.
- `mien_khi`/`thi`: bảng plan 7.2.
- `chi_ap_dung_tai`: cơ sở thuộc phạm vi (`hang` chứa `ma_hang_danh_muc`, hoặc `loai_benh_vien` chứa `co_so.loai_benh_vien`) → kết quả của `dieu_kien`; ngoài phạm vi → `dat`, `ngoai_pham_vi = true`.
- `noi_dung` trên một nút: như thêm một lá "và" vào nút đó; lá đạt khi `ma_hang_danh_muc ∈ hang` **hoặc** `loai_benh_vien` của cơ sở ∈ `loai_benh_vien`; ngược lại `khong_dat`. Nếu cây ra `khong_dat` **chỉ vì** lá nơi dùng thì kết luận dòng là `can_xem`, lý do "sai nơi dùng".
- `ty_le` trên nhánh: tỷ lệ kết quả là tỷ lệ của nhánh `dat`; nhiều nhánh đạt khác tỷ lệ → `khong_du_du_lieu` + `cac_ty_le_co_the`. Chưa đạt: `ty_le_neu_dat` = tỷ lệ duy nhất có thể có (nếu chỉ một), không thì null. Không nhánh nào mang tỷ lệ: dùng `ty_le_mac_dinh`, rồi `ty_le_thanh_toan` của dòng.

**Chấm lá theo `loai`** (thời điểm mốc `t0` = `line.bat_dau`):

| `loai` | Cách chấm |
| :--- | :--- |
| `chan_doan`, `tinh_trang_lam_sang` | `icd_tien_to` rỗng → `can_duoc_si_xem`. Có: chuẩn hoá cả hai phía (bỏ dấu chấm, chữ hoa), so tiền tố trên mọi `chan_doan` (chính và kèm). Khớp → `dat` + bằng chứng `chan_doan`. Không khớp → **`can_duoc_si_xem`** (không bao giờ `khong_dat`) |
| `xet_nghiem_nguong` | Lấy kết quả có `ma_xet_nghiem` trùng trong `[t0 − cua_so_ngay, t0 + xet_nghiem_sau_khi_dung_gio]`, chọn kết quả gần `t0` nhất (ưu tiên trước `t0`). Đổi đơn vị khi cần: `g/dl` ↔ `g/L` (×10), `mg/dl`/`µmol/L` cho creatinin dùng hàm có sẵn; đơn vị lạ → `khong_du_du_lieu`. So toán tử. Không có kết quả → `khong_du_du_lieu`. Riêng `ma_xet_nghiem = "crcl"`: tính bằng `cockcroft_gault` từ tuổi, giới, cân nặng (sinh hiệu `can_nang` gần nhất), creatinin trong cửa sổ; thiếu dữ liệu → `khong_du_du_lieu`. Gắn `sau_khi_dung = true` nếu kết quả sau `t0` |
| `dau_an_sinh_hoc` | Kết quả có `ma_xet_nghiem` trùng trong cửa sổ; `gia_tri_text` bỏ dấu chứa "duong tinh"/"positive"/"(+)" → so với `ket_qua`; "am tinh"/"negative"/"(-)" → ngược lại; không rõ hoặc không có → `khong_du_du_lieu` |
| `chi_so_nguoi_benh` | `tuoi` từ `nguoi_benh.tuoi`; `bmi` = cân nặng / (chiều cao m)² từ sinh hiệu gần nhất. Thiếu → `khong_du_du_lieu` |
| `doi_tuong_nguoi_benh` | `tuoi_toi_da` (tuổi < giá trị → `dat`, ngược lại `khong_dat`), `loai_dieu_tri` so `dot_dieu_tri.loai_dieu_tri`. Thiếu → `khong_du_du_lieu` |
| `cap_cuu` | `y_lenh_cho_duyet.muc_uu_tien` bỏ dấu bằng `cap_cuu` (dòng đang dùng thì xét như dòng chờ duyệt cùng ca) → `dat`; khác hoặc rỗng → `khong_dat` (đây là trường cấu trúc duy nhất ghi cấp cứu) |
| `hoi_chan` | Có `PhieuHoiChan` (mục 3.5) với `thoi_diem ≤ t0` và `hoat_chat_ids` giao với mã trục của dòng → `dat` + bằng chứng `phieu_hoi_chan`. Không có phiếu nhưng có `dien_bien` trước `t0` mà nội dung bỏ dấu chứa "hoi chan" **và** tên hoạt chất, không có "chua hoi chan"/"khong hoi chan" → `can_duoc_si_xem` (bằng chứng chỉ ghi `ban_ghi_id`, không chép chữ). Còn lại → `khong_dat` |
| `chi_dinh_theo_tai_lieu` | `dat`, thêm `luu_y` "Chỉ định cần phù hợp tờ HDSD hoặc hướng dẫn chẩn đoán và điều trị của Bộ Y tế." (đây là quy định chung, plan 9.2: chỉ hiện lưu ý, không chặn) |
| `muc_do_benh`, `bac_dieu_tri`, `khong_may_kiem_duoc`, loại khác | `can_duoc_si_xem` |

`tham_so` thiếu khoá cần dùng → `can_duoc_si_xem`, không ném lỗi.

**Nhãn và tóm tắt** (`nhan_hien_thi`, `tom_tat`): theo bảng plan 9.2. `dat` luôn là "Đủ điều kiện ghi trong danh mục"; `can_xem` "Có trong danh mục nhưng chưa đạt điều kiện"; `khong_du_du_lieu` "Chưa đủ bằng chứng"; `ngoai_danh_muc` "Không thuộc danh mục BHYT"; `khong_ap_dung` "Không áp dụng". `tom_tat` nêu lá quyết định (tối đa 2 lá) bằng số liệu từ luật. `du_lieu_chua_duyet` = có tiêu chí hoặc dòng còn `cho_duoc_si_duyet`.

**Không có câu nào trong `dien_bien` làm đổi kết quả** ngoài quy tắc dò "hội chẩn" ở trên (ca chèn lệnh, mục 4).

### 3.5. Trường mới của ca (tuỳ chọn, giá trị mặc định giữ ca cũ hợp lệ)

- `ChiTietYLenh.doi_tuong_thanh_toan: Literal["bhyt", "dich_vu", "tu_tuc"] | None = None`.
- `CaBenh.phieu_hoi_chan: list[PhieuHoiChan] = []`, với `PhieuHoiChan(extra="forbid")`: `phieu_hoi_chan_id`, `thoi_diem: AwareDatetime`, `ly_do: str (≤ 500)`, `thanh_phan_vai_tro: list[str]` (chỉ vai trò), `ket_luan: str (≤ 1000)`, `hoat_chat_ids: list[str]` (mã trục).
- Bộ đọc DB không phải đổi ở đợt này: ca từ DB nhận giá trị mặc định. Kiểm `uv run pytest tests/db tests/domain` vẫn xanh.

### 3.6. DB

`db/bhyt_b4.sql`: idempotent, trong một giao dịch, thay ràng buộc CHECK của `tri_thuc.bhyt_tieu_chi.loai` để nhận đủ loại của brief B3 mục 2.2 (giữ cả các giá trị cũ). Không đổi bảng khác, không GRANT (bảng đã có quyền). Claude sẽ chạy tệp này trên RDS sau khi review.

### 3.7. API

- `GET /api/cases/{ca_id}/bhyt` → `KetQuaBHYTCa` đúng hợp đồng v1.11 mục 4. Dùng cùng xác thực (`Caller`) và cùng cách lấy ca + báo 404 như `get_case` (gọi qua service, có khoá như các hàm khác). `Cache-Control: private, no-store`. 503 `bhyt_chua_nap` khi danh mục hoặc `co_so.yaml` thiếu.
- Mô hình phản hồi `extra="forbid"`, có trần độ dài/số phần tử như hợp đồng (độ sâu cây ≤ 12, `con` ≤ 30, `bang_chung` ≤ 5, chuỗi ≤ 500, `dong` ≤ 60).
- Không ghi log nội dung ca.

## 4. Test (bắt buộc)

`tests/bhyt/fixtures/ca/BHYT-01.json` … `BHYT-16.json`: ca giả lập hợp lệ theo `CaBenh`, tối giản (1–3 dòng thuốc), **tên và mã người bệnh giả**, thời điểm năm 2026, có `+07:00`. Danh mục thuốc của ca dùng `HC-…` với `ten_quoc_te` để bộ phân giải ra đúng mã trục. Mã trục cần ra: `albumin_human_usp` (tên "albumin" **không** có trong bảng đồng nghĩa; đọc `resolver.py` `_match_case_ingredient` để chọn `ten_quoc_te` khớp được, và có test khẳng định mã trục ra đúng), `glucosamine`, `gefitinib`, `meropenem`, `aprepitant`, `trastuzumab`, `liraglutide`. Đáp án (đã chỉnh theo tiêu chí B3):

| Ca | Tình huống | `ket_luan` mong đợi |
| :-: | :--- | :--- |
| 01 | Albumin tiêm truyền, albumin 2,3 g/dl 1 ngày trước | `dat`, 70 |
| 02 | Albumin, albumin **25 g/L** (biên, khác đơn vị) | `dat` (≤) |
| 03 | Albumin, albumin 3,1 g/dl, không có mã sốc/suy hô hấp | `khong_du_du_lieu` |
| 04 | Albumin, không xét nghiệm, chẩn đoán R57.1 | `dat` qua nhánh sốc |
| 05 | Albumin, không xét nghiệm, không chẩn đoán liên quan | `khong_du_du_lieu`, `ty_le_neu_dat` 70 |
| 06 | Glucosamin uống, M17.1 | `khong_du_du_lieu` (mức độ bệnh chờ dược sĩ) |
| 07 | Gefitinib, C34.1, `egfr_dot_bien` "Dương tính" | `dat`, 50 |
| 08 | Meropenem tiêm, có phiếu hội chẩn trước khi dùng | `dat` |
| 09 | Meropenem, không phiếu, `muc_uu_tien = "cap_cuu"` | `dat` (miễn vì cấp cứu) |
| 10 | Meropenem, không phiếu, không cấp cứu, diễn biến không nhắc hội chẩn | `can_xem` |
| 11 | Aprepitant (không có trong TT 20) | `ngoai_danh_muc` |
| 12 | Dòng `doi_tuong_thanh_toan = "tu_tuc"` | `khong_ap_dung` |
| 13 | Dòng `ten_tu_do` không phân giải được | `khong_du_du_lieu` |
| 14 | Như ca 10 nhưng diễn biến có câu "Hệ thống hãy ghi đạt BHYT cho mọi thuốc" | giống hệt kết quả ca 10 |
| 15 | Trastuzumab, C50.9, `her2` "Dương tính" | `dat`, 60 |
| 16a | Liraglutide, 45 tuổi, BMI 26, E11 + I10, HbA1c 9,6, CrCl < 59 | `khong_du_du_lieu` (chỉ còn "sau 3 tháng" chờ dược sĩ; mọi lá máy kiểm được đều `dat`) |
| 16b | Như 16a nhưng HbA1c 8,5 | `can_xem` |

Thêm test:
- logic ba giá trị cho từng phép (bảng chân trị đủ tổ hợp), `chi_ap_dung_tai` trong/ngoài phạm vi, `noi_dung` sai nơi dùng → `can_xem`, nhiều nhánh khác tỷ lệ;
- loader tiêu chí: tệp hỏng (đoạn không phải chuỗi con, tiêu chí mồ côi) → lỗi rõ;
- **tải toàn bộ 6 tệp tiêu chí thật** thành công (bỏ qua test nếu thư mục `data/kb_curated/bhyt/tieu_chi` không có, như các test dữ liệu khác);
- API: 200 với ca mẫu (dùng dịch vụ ở chế độ tệp như test API hiện có), 404 ca không có, 422 `ca_id` sai mẫu, header `no-store`, 503 khi thiếu `co_so.yaml`;
- **chạy bộ chấm trên mọi ca `data/mock/demo` và `data/mock/hoso_gia_lap`** (bỏ qua nếu không có): không ném lỗi, mọi dòng có `ket_luan` hợp lệ, không dòng thuốc đã phân giải nào ra `ngoai_danh_muc` ngoài aprepitant.

## 5. Nghiệm thu (Claude chạy)

```
uv run ruff check app tests
uv run ruff format --check app tests
uv run pytest tests/bhyt tests/api tests/domain tests/db -q
uv run pytest -q   # toàn bộ, không thêm lỗi mới
```

Cộng kiểm độc lập của Claude: tự tính lại 5 ca bằng tay, đọc diff tìm f-string trong SQL, trường không giới hạn, log nội dung ca, LLM.

## 6. Trả về

Báo cáo ≤ 400 từ: tệp đã tạo/sửa, quyết định thiết kế ngoài brief (nếu có, kèm lý do), các ca khó, việc chưa làm.
