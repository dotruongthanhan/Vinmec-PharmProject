# Hợp đồng API v1.11 – Tra cứu và đối chiếu điều kiện chi trả BHYT của thuốc

- **Ngày:** 02/12/2026.
- **Plan:** `plan/plan-1.12-tra-cuu-dieu-kien-bhyt-thuoc.md` (mục 7, 9, 10, 14).
- **Bổ sung cho:** `api-hop-dong-v1.8-tra-cuu.md` (trang tra cứu thuốc) và `api-hop-dong-v1.9-gioi-han-bao-mat.md` (giới hạn chung).
- **Phạm vi chốt:** mục 1–3 (mốc 1) chốt ngay. Mục 4 (mốc 2) là bản phác, chốt lại ở B3.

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

## 4. Mốc 2 (bản phác, chốt lại ở B3)

| Phương thức | Đường dẫn | Ghi chú |
| :--- | :--- | :--- |
| POST | `/api/cases/{ca_id}/bhyt` | Thân `{ "chi_tiet_y_lenh_ids": [..] }` tuỳ chọn (≤ 30, phải thuộc y lệnh chờ duyệt). Không gửi thì chạy cả y lệnh; quá 30 dòng trả 422. Đồng bộ, không gọi LLM. Có giới hạn tần suất |
| GET | `/api/cases/{ca_id}/bhyt` | Kết quả gần nhất, kèm `con_moi` (so `dau_van_tay_dau_vao`). Chưa chạy lần nào: 200, `ket_qua: null` |
| POST | `/api/cases/{ca_id}/bhyt/phan-hoi` | `{ chi_tiet_y_lenh_id, dong_id?, tieu_chi_id?, phan_hoi: "dung"|"sai", nhom_ly_do?, ly_do? (≤ 500) }` |

`KetQuaDongBHYT`, phác:

```jsonc
{ "chi_tiet_y_lenh_id": "…", "ten_hien_thi": "…", "dong_id": "…" | null,
  "ket_luan": "dat" | "can_xem" | "khong_du_du_lieu" | "ngoai_danh_muc" | "khong_ap_dung",
  "nhan_hien_thi": "Đủ điều kiện ghi trong danh mục",   // không bao giờ là "Đạt" trơn
  "ty_le_thanh_toan": 70 | null, "ty_le_neu_dat": 70 | null,
  "cay_ket_qua": { ... },        // trạng thái từng nút; bằng chứng là ban_ghi_id + vị trí, không chép văn bản ca
  "nhan_xet": "…", "luu_y": ["Chỉ định cần phù hợp tờ HDSD hoặc hướng dẫn của Bộ Y tế."],
  "du_lieu_chua_duyet": true }
```

Phân quyền theo ca: giống `/cases/{ca_id}` hiện có. C1/T86 đang hoãn, nên chưa có kiểm truy cập chéo giữa người dùng.

## 5. Lỗi

| Mã | Khi nào |
| :--- | :--- |
| 401 / 403 | Chưa đăng nhập / sai vai trò |
| 404 | `hoat_chat_id` hoặc `ca_id` không có |
| 413 | Thân vượt giới hạn chung v1.9 |
| 422 | Sai mẫu, sai tham số, quá 30 dòng |
| 429 | Vượt tần suất |
| 503 `bhyt_chua_nap` | Chưa nạp danh mục |
