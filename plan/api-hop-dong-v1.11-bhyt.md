# Hợp đồng API v1.11 – Tra cứu và đối chiếu điều kiện chi trả BHYT của thuốc

- **Ngày:** 02/12/2026.
- **Plan:** `plan/plan-1.12-tra-cuu-dieu-kien-bhyt-thuoc.md` (mục 7, 9, 10, 14).
- **Bổ sung cho:** `api-hop-dong-v1.8-tra-cuu.md` (trang tra cứu thuốc) và `api-hop-dong-v1.9-gioi-han-bao-mat.md` (giới hạn chung).
- **Phạm vi chốt:** mục 1–3 (mốc 1) chốt 02/12. Mục 4 (mốc 2) chốt 02/12 cho đợt B4.

## 0. Quy ước chung

- Mọi điểm cuối dưới `/api/bhyt/*` và `/api/cases/{ca_id}/bhyt*` đều:
  - yêu cầu đăng nhập, vai trò `duoc_si_ls` hoặc `admin` (như v1.3);
  - trả `Cache-Control: private, no-store`.
- `hoat_chat_id`: chuỗi 1–80 ký tự, mẫu `^[a-z0-9_]+$`; sai mẫu trả 422. Mã không có trong `tra_cuu_hoat_chat` trả 404.
- Tên trường theo ERD: tiếng Việt không dấu, `snake_case`.
- **Không có trường nào chứa số tiền.**
- Mọi tỷ lệ là số nguyên % của **tỷ lệ thanh toán của thuốc** (`TYLE_TT_BH`). Tỷ lệ luôn đi kèm `ghi_chu_ty_le` có câu "chưa tính mức hưởng của thẻ".
- Nguồn dữ liệu đặt ở `bhyt.nguon` (`file` | `db`), theo cách `KB_SOURCE` đang làm với tri thức khác. Chế độ `file` đọc `data/kb_curated/bhyt/*.jsonl` để chạy được khi đường hầm RDS đóng.

## 1. `GET /api/bhyt/thuoc/{hoat_chat_id}` → `TraCuuBHYT`

```jsonc
{
  "hoat_chat_id": "albumin",
  "ten_hien_thi": "Albumin",                 // từ tra_cuu_hoat_chat
  "van_ban": VanBanBHYT,                     // văn bản danh mục đang dùng
  "thuoc_danh_muc": true,                    // false khi cả hai nhóm dưới đều rỗng
  "so_dong_chua_anh_xa": 12,                 // số dòng danh mục chưa có mã hoạt chất (toàn văn bản)
  "don_chat": [ DongDanhMuc ],               // dòng có tập hoạt chất = {hoat_chat_id}
  "phoi_hop": [ DongDanhMuc ],               // dòng phối hợp có chứa hoat_chat_id
  "quy_dinh_chung": [ QuyDinhChung ],        // các quy định ở plan mục 3.5 áp cho mọi thuốc
  "ghi_chu_ty_le": "Tỷ lệ thanh toán của thuốc, chưa tính mức hưởng của thẻ.",
  "mien_tru": "Thông tin tham khảo theo văn bản, không thay giám định của BHXH."
}
```

`DongDanhMuc`:

```jsonc
{
  "dong_id": "TT-20-2022:PL1:463:1",
  "phu_luc": "I",                            // "I" | "II"
  "stt": 463,
  "thu_tu_dong": 1,
  "nhom_tac_dung": "11.3. Máu và chế phẩm máu",
  "ten_hoat_chat_van_ban": "Albumin",
  "la_phoi_hop": false,                      // quyết định nhóm: false → don_chat, true → phoi_hop (KHÔNG so số mã thành phần)
  "dang_thay_the": false,                    // true: thanh_phan là các dạng thay thế ("dinitrat hoặc mononitrat"), không phải phối hợp
  "thanh_phan_thieu": [],                    // tên thành phần trong văn bản chưa nhận diện được mã
  "thanh_phan": [ { "hoat_chat_id": "albumin_human_usp", "ten": "Albumin", "cach_khop": "nguoi_de_xuat", "do_tin_cay_anh_xa": "can_duyet" } ],  // do_tin_cay_anh_xa: tu_dong | chac_chan | can_duyet
  "khop_theo_ten": false,                    // true khi dòng chỉ được tìm thấy nhờ so tên (không qua mã)
  "duong_dung_van_ban": "Tiêm truyền",
  "nhom_duong_dung": ["tiem"],
  "noi_dung_cho_phep": { "hang": ["DB_I", "II", "III_IV"] },   // Phụ lục II: null
  "can_hoi_chan": false,                     // dấu (*)
  "ty_le_thanh_toan": 70,                    // mặc định của dòng; 100 khi văn bản không ghi
  "co_ty_le_theo_nhanh": false,              // true khi tỷ lệ đổi theo nhánh chỉ định
  "ghi_chu_nguyen_van": "Quỹ bảo hiểm y tế thanh toán trong trường hợp: …",  // null khi không có điều kiện
  "tieu_chi": [ TieuChi ],                   // [] ở mốc 1 nếu chưa tách; có ghi_chu_nguyen_van là đủ để hiển thị
  "bieu_thuc_dieu_kien": { ... } | null,     // cây plan mục 7.2; null khi chưa tách hoặc không có điều kiện
  "trang_pdf_vbhn15": 37,                    // để đối chiếu bản chính thức; null nếu chưa xác định
  "do_tin_cay_trich": "html_thu_cap_chua_doi_chieu",  // | "html_thu_cap_da_doi_chieu" | "ban_chinh_thuc"
  "trang_thai": "cho_duoc_si_duyet"          // | "da_duyet" | "tu_choi"
}
```

`TieuChi`:

```jsonc
{
  "tieu_chi_id": "TT-20-2022:PL1:463:1:TC1",
  "loai": "xet_nghiem_nguong",               // danh sách loại: plan mục 3.4
  "mo_ta": "Albumin máu ≤ 2,5 g/dl",
  "doan_nguyen_van": "Nồng độ albumin máu ≤ 2,5 g/dl",
  "tham_so": { "ma_xet_nghiem": "albumin", "toan_tu": "<=", "gia_tri": 2.5, "don_vi": "g/dl", "cua_so_ngay": 7 },
  "may_kiem_duoc": true,
  "trang_thai": "cho_duoc_si_duyet"
}
```

`QuyDinhChung`: `{ "ma": "chi_dinh_bon_nguon", "noi_dung": "…", "can_cu": "TT 37/2024, Điều …, khoản …", "ap_dung": "luu_y" }`. Giá trị `ap_dung`:
- `luu_y`: chỉ hiện làm lưu ý;
- `kiem_duoc`: bộ đánh giá dùng.

Quy tắc:
- Hoạt chất có trong `tra_cuu_hoat_chat` nhưng không có dòng khớp mã: **so thêm tên**. Lấy `ten_inn` và `ten_viet` của hoạt chất, chuẩn hoá bằng `normalize_key`, so **bằng nhau** (không so chứa) với `ten_hoat_chat_van_ban` đã chuẩn hoá của các dòng **chưa có mã**. Dòng tìm được qua bước này có `khop_theo_ten = true`.
- Không có dòng nào: 200, `thuoc_danh_muc = false`, hai mảng rỗng, kèm `so_dong_chua_anh_xa`. Khi số này > 0, web **không** khẳng định "không thuộc danh mục" mà ghi "Không tìm thấy trong danh mục; còn N dòng chưa nhận diện được hoạt chất, cần tra bảng gốc".
- Chưa nạp danh mục (bảng rỗng hoặc thiếu tệp ở chế độ `file`): 503 `{ "ma_loi": "bhyt_chua_nap" }`, để web hiện "Chưa có dữ liệu BHYT" thay vì "không thuộc danh mục".
- Muối (`tra_cuu_dong_nghia.loai = muoi`): gọi bằng mã muối thì trả dòng của hoạt chất gốc. Thêm trường `khop_qua_muoi: true` ở mức gốc của `TraCuuBHYT`. Không áp cho vitamin, khoáng chất.
- `don_chat` và `phoi_hop` mỗi mảng tối đa 50 phần tử. `ghi_chu_nguyen_van` tối đa 4.000 ký tự.

## 2. `GET /api/bhyt/van-ban` → `DanhSachVanBanBHYT`

```jsonc
{ "dang_dung": VanBanBHYT, "khac": [ VanBanBHYT ] }
```

`VanBanBHYT`:

```jsonc
{ "van_ban_id": "TT-20-2022", "so_hieu": "20/2022/TT-BYT", "ngay_ky": "2022-12-31",
  "hieu_luc_tu": "2023-03-01", "hieu_luc_den": null,
  "nguon_lay": "Bảng HTML thứ cấp, đối chiếu VBHN 15/VBHN-BYT", "sha256": "…", "ngay_lay": "2026-12-02" }
```

## 3. Trợ lý chat (không có điểm cuối mới)

- `tra_thuoc` thêm `NhomQuyTac = "bhyt"`. Trả rút gọn `TraCuuBHYT`:
  - từng dòng gồm `dong_id`, `duong_dung_van_ban`, `noi_dung_cho_phep`, `ty_le_thanh_toan`, `can_hoi_chan`, `ghi_chu_nguyen_van`, `trang_thai`;
  - giữ trần `_MAX_DONG`, `_MAX_KY_TU_NOI_DUNG` hiện có.
- **Căn cứ trích dẫn:** dạng `bang:bhyt_danh_muc_dong:<dong_id>`. Bộ kiểm chứng phải nhận loại căn cứ này; các số trong ghi chú (2,5; 70) là số có nguồn.

## 4. Mốc 2 – đối chiếu theo ca (chốt 02/12, đợt B4)

**Chốt cho MVP:** chỉ có **một** điểm cuối, tính ngay khi gọi, **không lưu** kết quả, không gọi LLM. Bộ chấm chạy toàn luật, chi phí nhỏ (≤ 60 dòng thuốc mỗi ca). Bảng `ket_qua_bhyt*`, `con_moi` và phản hồi BHYT (`POST …/bhyt/phan-hoi`) **hoãn** sang B5.

### 4.1. `GET /api/cases/{ca_id}/bhyt` → `KetQuaBHYTCa`

- Quyền và phạm vi như `GET /api/cases/{ca_id}`: cùng kiểu xác thực, cùng cách báo 404 khi `ca_id` không có hoặc không nạp được. `ca_id` sai mẫu (dài > 80 hoặc ký tự ngoài `[A-Za-z0-9_-]`) trả 422.
- `Cache-Control: private, no-store`.
- Chấm mọi dòng của `y_lenh_cho_duyet.chi_tiet` (`nhom = "cho_duyet"`) và `thuoc_dang_dung` (`nhom = "dang_dung"`). Trần 60 dòng; vượt thì chấm 60 dòng đầu và `bi_cat = true`.
- Danh mục BHYT hoặc `config/bhyt/co_so.yaml` chưa có: 503 `{"ma_loi": "bhyt_chua_nap"}` như mục 1.

```jsonc
{
  "ca_id": "BHYT-01",
  "co_so": { "ten_hien_thi": "Bệnh viện X giả lập hạng I", "hang": "I", "ma_hang_danh_muc": "DB_I",
             "loai_benh_vien": "da_khoa", "ghi_chu": "Cơ sở giả lập cho MVP, không phải cơ sở thật" },
  "van_ban": { /* VanBanBHYT như mục 1 */ },
  "dong": [ /* KetQuaDongBHYT */ ],
  "bi_cat": false,
  "mien_tru": "Thông tin tham khảo theo văn bản, không thay giám định của BHXH. Tỷ lệ chưa tính mức hưởng của thẻ."
}
```

`KetQuaDongBHYT`:

```jsonc
{
  "chi_tiet_y_lenh_id": "CT-BHYT01-01",
  "ten_hien_thi": "Albumin 20% 50 mL",
  "nhom": "cho_duyet" | "dang_dung",
  "hoat_chat_ids": ["albumin_human_usp"],          // mã trục, KHÔNG phải mã HC- của ca
  "nhom_duong_dung": "tiem" | null,
  "ket_luan": "dat" | "can_xem" | "khong_du_du_lieu" | "ngoai_danh_muc" | "khong_ap_dung",
  "nhan_hien_thi": "Đủ điều kiện ghi trong danh mục",   // bảng 9.2; không bao giờ là "Đạt" trơn
  "tom_tat": "Albumin 2,3 g/dl (≤ 2,5 g/dl) trong 7 ngày trước khi dùng.",
  "dong_danh_muc": { /* DongDanhMuc như mục 1 */ } | null,
  "dong_ung_vien": ["TT-20-2022:PL1:288:1", "TT-20-2022:PL1:288:2"],   // khi còn nhiều dòng khớp
  "ty_le_thanh_toan": 70 | null,      // chỉ khi ket_luan = dat
  "ty_le_neu_dat": 70 | null,         // khi chưa đạt mà tỷ lệ xác định được
  "cac_ty_le_co_the": [60, 50],       // nhiều nhánh khác tỷ lệ, chưa chọn được
  "cay_ket_qua": NutKetQua | null,
  "luu_y": ["Chỉ định cần phù hợp tờ HDSD hoặc hướng dẫn của Bộ Y tế."],
  "du_lieu_chua_duyet": true
}
```

`NutKetQua` (đệ quy, sâu tối đa 12):

```jsonc
{ "phep": "tat_ca" | "mot_trong" | "mien_khi" | "chi_ap_dung_tai" | "tieu_chi",
  "trang_thai": "dat" | "khong_dat" | "khong_du_du_lieu" | "can_duoc_si_xem",
  "ty_le": 60 | null, "noi_dung": { … } | null, "ngoai_pham_vi": false,
  "con": [NutKetQua],                      // rỗng với lá
  "tieu_chi": { "tieu_chi_id", "loai", "mo_ta", "doan_nguyen_van", "trang_thai_duyet" } | null,
  "giai_thich": "Albumin 2,3 g/dl lúc 06/11 08:00 (≤ 2,5 g/dl)",
  "bang_chung": [ { "loai": "xet_nghiem" | "chan_doan" | "sinh_hieu" | "phieu_hoi_chan" | "y_lenh" | "nguoi_benh",
                    "ban_ghi_id": "XN-…" | null, "mo_ta": "Albumin 2,3 g/dl, 06/11 08:00", "sau_khi_dung": false } ] }
```

- `bang_chung.mo_ta` chỉ chứa số, mã ICD, tên xét nghiệm, thời điểm: **không chép văn bản tự do của ca** (diễn biến, ghi chú).
- Giới hạn: `con` ≤ 30 mỗi nút, `bang_chung` ≤ 5 mỗi lá, chuỗi ≤ 500 ký tự.

## 5. Lỗi

| Mã | Khi nào |
| :--- | :--- |
| 401 / 403 | Chưa đăng nhập / sai vai trò |
| 404 | `hoat_chat_id` hoặc `ca_id` không có |
| 413 | Thân vượt giới hạn chung v1.9 |
| 422 | Sai mẫu, sai tham số, quá 30 dòng |
| 429 | Vượt tần suất |
| 503 `bhyt_chua_nap` | Chưa nạp danh mục |

## 6. Mốc 3 – AI tìm bằng chứng trong văn bản tự do (chốt 03/12, đợt B6)

Chủ kho mở B6 ngày 03/12. **Kết quả bộ luật (mục 4) là đường lui an toàn và không bao giờ bị AI sửa**: AI không đổi `trang_thai` của nút, không đổi `ket_luan`, `ty_le_*` của dòng. AI chỉ gắn **đoạn trích kèm mã bản ghi** cho các lá tiêu chí cần đọc văn bản tự do, để dược sĩ xác nhận nhanh.

### 6.1. Lá được tìm

Lá tiêu chí có trạng thái `can_duoc_si_xem` hoặc `khong_du_du_lieu` **và** (`nguon_bang_chung == "van_ban_tu_do"` hoặc `loai` thuộc `chan_doan`, `tinh_trang_lam_sang`, `muc_do_benh`, `bac_dieu_tri`, `hoi_chan`). Bỏ nhánh `ngoai_pham_vi`. Dòng `khong_ap_dung`, `ngoai_danh_muc` không tìm.

### 6.2. Điểm cuối

| Phương thức | Đường | Quyền | Ghi chú |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/cases/{ca_id}/bhyt/ai` | người ghi (như `POST /ai`) | Thân `{"chay_lai": bool}` (tuỳ chọn). Khởi động việc nền nếu chưa có / `chay_lai`; đang chạy thì trả trạng thái hiện có. Tần suất + `daily_budget` như `/ai` |
| `GET` | `/api/cases/{ca_id}/bhyt/ai` | người đọc | Chỉ đọc trạng thái |

Ca không tồn tại → 404 trước mọi việc khác. Danh mục chưa nạp → 503 `bhyt_chua_nap`. AI tắt hoặc không có LLM → 200 `trang_thai: "tat"`.

### 6.3. `KetQuaBHYTAI`

```
{
  "ca_id": str,
  "trang_thai": "chua_chay" | "dang_chay" | "xong" | "loi" | "tat",
  "dong": [
    {
      "chi_tiet_y_lenh_id": str, "nhom": "cho_duyet" | "dang_dung",
      "bang_chung_ai": [
        {
          "tieu_chi_id": str,
          "nhan_dinh": "co_bang_chung" | "khong_thay",
          "ban_ghi_id": str | null,        // mã bản ghi thật (đã khôi phục), null khi khong_thay
          "loai_ban_ghi": "dien_bien" | "phieu_hoi_chan" | "chan_doan" | null,
          "trich_doan": str | null,        // ≤ 300 ký tự, là chuỗi con nguyên văn của bản ghi
          "nhan": "AI tìm thấy, chờ dược sĩ xác nhận" | "AI không thấy trong văn bản tự do"
        }
      ]
    }
  ],
  "so_lan_goi_llm": int,                  // ≤ 10
  "canh_bao": [str],                      // ví dụ "Bỏ 1 trích dẫn không khớp nguyên văn"
  "mo_hinh": str | null,
  "thoi_gian_ms": int | null
}
```

- Mỗi dòng thuốc tối đa **1 lần gọi LLM**, mỗi yêu cầu tối đa **10 lần** (dòng thứ 11 trở đi bỏ, có cảnh báo). Mỗi lần gọi thật trừ đúng 1 lượt `daily_budget`.
- **Kiểm trích dẫn bắt buộc**: `trich_doan` phải là chuỗi con (sau chuẩn hoá khoảng trắng, NFC) của văn bản đã che của bản ghi `ban_ghi_id`; `tieu_chi_id` phải thuộc danh sách lá đã gửi; sai → bỏ mục đó và ghi `canh_bao`. Không đoán lại.
- Văn bản tự do gửi LLM: đã che định danh (phiên che của ca), qua lọc chèn lệnh, đặt trong khung dữ liệu; mã bản ghi thay bằng mã tạm. Chỉ dùng trong bộ nhớ, **không lưu**; kết quả giữ trong bộ nhớ tiến trình như `/ai`.
- Lỗi LLM, quá giờ, JSON sai → `trang_thai: "loi"`, `dong: []`; giao diện vẫn hiện kết quả bộ luật.
