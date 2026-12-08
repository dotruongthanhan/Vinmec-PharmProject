# Danh mục thuốc BHYT – Thông tư 20/2022/TT-BYT (tầng tách khung B1)

Cập nhật: 02/12/2026. Khung mô tả dữ liệu cho đợt B1 (tách danh mục Phụ lục I và Phụ lục II từ bản HTML đã lưu cục bộ); không gọi mạng, chưa nạp vào cơ sở dữ liệu.

| Mục | Giá trị |
|:--|:--|
| Nguồn | Thư viện Pháp luật (`thuvienphapluat.vn`, văn bản 548898 — Thông tư 20/2022/TT-BYT ngày 31/12/2022). URL gốc ghi trong `data/kb_sources/van_ban_byt/tt20_html/manifest.json` |
| Giấy phép | Văn bản quy phạm pháp luật không thuộc đối tượng bảo hộ quyền tác giả (Điều 15 Luật Sở hữu trí tuệ); điều khoản trang thứ cấp hạn chế phân phối lại — chỉ dùng nội bộ trong kho, không phân phối, không cào lặp |
| Tầng tin cậy | `2` (`html_thu_cap_chua_doi_chieu`): bản HTML thứ cấp dùng tách khung; bắt buộc đối chiếu bản chính thức (VBHN 15/VBHN-BYT hoặc bản chính thức TT 20/2022/TT-BYT) trước khi duyệt dùng làm luật |
| Cách lấy | Chủ kho tự lưu một lần qua trình duyệt sau bước xác minh của trang, không dùng trình tải tự động; đối chiếu kèm `manifest.json` |
| Ngày lưu | `2026-12-02` |
| Tệp nguồn & SHA-256 | `data/kb_sources/van_ban_byt/tt20_html/tt20-2022-tt-byt.html` (4.515.883 byte), SHA-256: `47f3c8da40514a351ddac2fdfc23076e13001dbd4465451631fc88ec3fdb5922` |
| Lệnh chạy lại | `uv run python -I tools/tach_danh_muc_bhyt.py` (hoặc `uv run python tools/tach_danh_muc_bhyt.py` từ gốc kho; hỗ trợ `--dau_vao` và `--thu_muc_ra`) |
| Mục đích dự kiến | Phục vụ mốc 1 (tra cứu danh mục BHYT theo hoạt chất, hợp đồng API v1.11) và làm đầu vào tách tiêu chí điều kiện thanh toán ở bước B3 |

## 1. Vì sao dùng bản HTML thứ cấp và yêu cầu đối chiếu bản chính thức

- **Lý do dùng bản HTML thứ cấp để tách khung:** Bản PDF hợp nhất chính thức đang có trong kho (`data/kb_sources/van_ban_byt/vbhn15_2024/15-vbhn-byt.pdf`) là bản quét có lớp chữ OCR hỏng nặng (dấu tiếng Việt biến dạng, cột ghi chú bị cắt mảnh), không thể tách tự động chính xác. Trong khi đó, bản HTML TT 20/2022/TT-BYT lưu một lần từ trình duyệt giữ nguyên cấu trúc bảng 8 cột (Phụ lục I) và 5 cột (Phụ lục II), sạch mã hoá Unicode. TT 37/2024/TT-BYT không sửa đổi Phụ lục I của TT 20/2022/TT-BYT (Điều 20 khoản 3–4 TT 37), nên danh mục Phụ lục I vẫn là danh mục đang áp dụng.
- **Bắt buộc đối chiếu bản chính thức:** Bản HTML là bản gõ lại của trang thứ cấp, không có chữ ký số/dấu đỏ và đã ghi nhận lỗi gõ lại (ví dụ ký tự gạch nối mềm `U+00AD`, đề mục nhóm 2.3 bị gõ thành `23. Thuốc chống thoái hóa khớp`). Mọi bản ghi tách ở B1 đều gắn `do_tin_cay_trich = "html_thu_cap_chua_doi_chieu"` và `trang_thai = "cho_duoc_si_duyet"`. Khi sai khác với bản chính thức (VBHN 15 / TT 20 gốc), **bản chính thức luôn thắng**.

## 2. Đơn vị dữ liệu và ba tầng tệp

- Mỗi dòng trong `danh_muc_pl1.jsonl` là **một dòng thuốc theo đường dùng/dạng dùng** của Phụ lục I (một STT có thể tách nhiều dòng con khi ô STT và ô tên gộp dọc bằng `rowspan`).
- Mỗi dòng trong `danh_muc_pl2.jsonl` là **một dòng thuốc phóng xạ hoặc chất đánh dấu** của Phụ lục II.
- Mỗi dòng trong `hang_duyet_hoat_chat.jsonl` là **một dòng danh mục không có mã hoạt chất nào** (bộ phân giải không khớp và `anh_xa_thu_cong.yaml` không có mã, thường vì hoạt chất không có trên trục), để dược sĩ/người phụ trách dữ liệu rà duyệt thủ công (không đoán, không dùng LLM).
- **Ánh xạ thủ công (02/12/2026, BHYT-B1-fix-1):** `data/kb_curated/bhyt/anh_xa_thu_cong.yaml` khoá theo tên văn bản đã chuẩn hoá (`ten_van_ban`), mỗi mục có `hoat_chat_ids`, `cach_khop` (`quy_tac_viet_quoc_te` | `ten_goc_truoc_ngoac` | `tach_phoi_hop` | `nguoi_de_xuat`), `do_tin_cay` (`chac_chan` | `can_duyet`), `ly_do`, `trang_thai: cho_duoc_si_duyet`; tuỳ chọn `dang_thay_the`, `thanh_phan_thieu`. Script chỉ tra YAML khi bộ phân giải không khớp; mã không có trong `tra_cuu.sqlite` (bảng `hoat_chat`) thì script dừng với mã thoát `2`. `chac_chan` chỉ khi đúng một mã khớp sau phép đổi chính tả giải thích được (thêm/bỏ `e`, `c`/`k`↔`ch`, `ph`↔`f`, `i`↔`y`, `l`↔`ll`, `-in`↔`-ine`, bỏ khoảng trắng, tên Việt của nguyên tố như calci/natri/kali/magnesi/kẽm, quy muối/este về hoạt chất gốc); còn lại (nhiều ứng viên, phải hiểu nghĩa, nhóm, thiếu một phần thành phần) là `can_duyet`. Toàn bộ mục đều `cho_duoc_si_duyet`.

| Tầng | Đường dẫn | Vai trò | Trạng thái ở B1 |
|:--|:--|:--|:--|
| Thô | `data/kb_sources/van_ban_byt/tt20_html/tt20-2022-tt-byt.html`, `manifest.json` | Bản HTML nguồn cố định và siêu dữ liệu kiểm băm | Đã có (4.515.883 byte) |
| Trung gian | `data/kb_staging/bhyt/danh_muc_pl1.jsonl` | Danh mục Phụ lục I đã tách lưới, chuẩn hoá chữ, gắn ánh xạ hoạt chất chắc chắn | Do `tools/tach_danh_muc_bhyt.py` sinh ra |
| Trung gian | `data/kb_staging/bhyt/danh_muc_pl2.jsonl` | Danh mục Phụ lục II đã tách lưới, chuẩn hoá chữ | Do `tools/tach_danh_muc_bhyt.py` sinh ra |
| Trung gian | `data/kb_staging/bhyt/hang_duyet_hoat_chat.jsonl` | Hàng chờ duyệt ánh xạ hoạt chất (mơ hồ hoặc không khớp) | Do `tools/tach_danh_muc_bhyt.py` sinh ra |
| Trung gian | `data/kb_staging/bhyt/bao_cao_tach.md` | Báo cáo kiểm an toàn, số đo mục 3.4 và các dòng mẫu đối chiếu | Do `tools/tach_danh_muc_bhyt.py` sinh ra |
| Chuẩn hoá / DB | `data/kb_curated/bhyt/`, bảng `tri_thuc.bhyt_*` | Dữ liệu đã đối chiếu/duyệt cho app và PostgreSQL | Chưa tạo ở B1 |

## 3. Các trường và ý nghĩa

### 3.1. `data/kb_staging/bhyt/danh_muc_pl1.jsonl`

| Trường | Kiểu | Ý nghĩa | App dùng? / dùng ở đâu |
|:--|:--|:--|:--|
| `dong_id` | chuỗi | Khoá ổn định dạng `TT-20-2022:PL1:<stt>:<thu_tu_dong>` | Dự kiến: hợp đồng v1.11 (`DongDanhMuc`), khoá chính `bhyt_danh_muc_dong` |
| `van_ban_id` | chuỗi | Mã văn bản nguồn (`TT-20-2022`) | Dự kiến: nối `bhyt_van_ban` |
| `phu_luc` | chuỗi | Phụ lục nguồn (`"I"`) | Dự kiến: `DongDanhMuc` |
| `stt` | số nguyên | Số thứ tự trong Phụ lục I (1–1037). Không suy ra mã thuốc XML từ trường này | Dự kiến: hiển thị trích dẫn, sắp xếp |
| `thu_tu_dong` | số nguyên | Thứ tự dòng con (đếm từ 1) trong cùng `stt` theo thứ tự xuất hiện | Dự kiến: định danh dòng con khi một STT có nhiều đường dùng |
| `nhom_tac_dung` | chuỗi \| null | Đề mục nhóm gần nhất phía trên; giữ nguyên chữ (kể cả đề mục nghi gõ sai để đối chiếu) | Dự kiến: `DongDanhMuc` |
| `ten_hoat_chat_van_ban` | chuỗi | Tên hoạt chất đã chuẩn hoá (NFC, bỏ `U+00AD`, gộp khoảng trắng, bỏ `*`/`(*)` cuối tên) | Dự kiến: `DongDanhMuc` |
| `la_phoi_hop` | boolean | `true` khi tên có `" + "` | Dự kiến: phân tách `don_chat` / `phoi_hop` |
| `thanh_phan` | mảng đối tượng | `[{hoat_chat_id, ten, cach_khop, do_tin_cay_anh_xa}]`. Điền khi `DrugResolver` khớp chắc chắn (`do_tin_cay_anh_xa = "tu_dong"`) hoặc khi có mục trong `data/kb_curated/bhyt/anh_xa_thu_cong.yaml` (`"chac_chan"` / `"can_duyet"`, `cach_khop` lấy theo YAML); rỗng nếu không có mã nào trên trục | Dự kiến: bảng nối `bhyt_danh_muc_hoat_chat` |
| `do_tin_cay_anh_xa` | chuỗi \| null | Mức tin cậy cả dòng: `tu_dong`, `chac_chan`, `can_duyet`; `null` khi `thanh_phan` rỗng. Giao diện ghi "ánh xạ chờ duyệt" khi `can_duyet` | Dự kiến: cờ hiển thị |
| `dang_thay_the` | boolean (chỉ có khi `true`) | Tên liệt kê các dạng thay thế (một trong các mã), không phải phối hợp; ví dụ `Isosorbid (dinitrat hoặc mononitrat)` | Dự kiến: cờ |
| `thanh_phan_thieu` | mảng chuỗi (chỉ có khi có) | Thành phần của dòng không có trên trục hoạt chất nên `thanh_phan` chưa đủ | Dự kiến: cờ |
| `duong_dung_van_ban` | chuỗi | Nguyên văn cột 3 đã chuẩn hoá | Dự kiến: `DongDanhMuc` |
| `nhom_duong_dung` | mảng chuỗi | Mã chuẩn trong `uong`, `tiem`, `dung_ngoai`, `dat`, `ho_hap`, `nho_mat_tai_mui`, `khac` theo bảng quy tắc trong script | Dự kiến: khớp đường dùng với y lệnh |
| `noi_dung_cho_phep` | đối tượng | `{"hang": [...]}` lấy từ cột 4–7 có dấu `+`: `DB_I`, `II`, `III_IV`, `PK_TRAM` | Dự kiến: `DongDanhMuc` |
| `can_hoi_chan` | boolean | `true` khi ô tên có dấu `*` hoặc `(*)` cuối tên (Điều 10 khoản 5 TT 37) | Dự kiến: `DongDanhMuc`, tiêu chí hội chẩn |
| `ty_le_thanh_toan` | số nguyên \| null | Tỷ lệ thanh toán của thuốc (%) chưa tính mức hưởng thẻ: `100` nếu không ghi, `N` nếu có một mức, `null` nếu có từ hai mức khác nhau | Dự kiến: `DongDanhMuc` |
| `co_ty_le_theo_nhanh` | boolean | `true` khi cột ghi chú có từ hai mức `thanh toán N%` khác nhau | Dự kiến: `DongDanhMuc` |
| `ty_le_cac_gia_tri` | mảng số nguyên | Danh sách các mức tỷ lệ (%) riêng biệt tìm thấy trong cột 8 theo thứ tự xuất hiện | Trung gian: đối chiếu và tách nhánh tỷ lệ ở B3 |
| `ghi_chu_nguyen_van` | chuỗi \| null | Toàn văn cột 8 đã chuẩn hoá; `null` nếu ô rỗng | Dự kiến: `DongDanhMuc`, luôn hiển thị kèm kết luận |
| `ghi_chu_dung_chung` | mảng chuỗi (tuỳ chọn) | Chỉ có mặt khi ô cột 8 gộp dọc (`rowspan`) nhiều dòng thuốc; liệt kê các `dong_id` dùng chung ô này (gồm cả chính nó) | Trung gian: kiểm tra trải `rowspan` và tách tiêu chí dùng chung |
| `trang_pdf_vbhn15` | null | Số trang trong bản quét VBHN 15 để đối chiếu; đặt `null` ở B1 | Dự kiến: bổ sung khi đối chiếu VBHN 15 |
| `do_tin_cay_trich` | chuỗi | Cố định `"html_thu_cap_chua_doi_chieu"` ở B1 | Dự kiến: gắn nhãn trên giao diện |
| `trang_thai` | chuỗi | Cố định `"cho_duoc_si_duyet"` ở B1 | Dự kiến: cổng duyệt dược sĩ |
| `nguon_ban_ghi_ids` | mảng chuỗi | Truy vết dạng `["tt20_html:<8 ký tự đầu sha256>:pl1:tr<chỉ số tr từ 0>"]` | Dự kiến: truy nguyên nguồn bản ghi |
| `_goc` | đối tượng | Bản chữ thô chưa chuẩn hoá của `nhom_tac_dung`, `ten_hoat_chat`, `duong_dung`, `ghi_chu` (giữ nguyên `*`, `(*)`, `U+00AD`, khoảng trắng gốc) | Trung gian: kiểm soát chuẩn hoá, không nạp làm cột hiển thị |

### 3.2. `data/kb_staging/bhyt/danh_muc_pl2.jsonl`

Dùng cùng bộ trường nền với Phụ lục I, với các điểm khác biệt sau:
- `dong_id`: dạng `TT-20-2022:PL2:<stt>:<thu_tu_dong>`, `phu_luc`: `"II"`, `nguon_ban_ghi_ids`: `["tt20_html:<8 ký tự đầu sha256>:pl2:tr<chỉ số tr từ 0>"]`.
- Bổ sung `dang_dung` (cột 4) và `don_vi` (cột 5).
- Đặt `nhom_tac_dung: null`, `noi_dung_cho_phep: null`, `ty_le_thanh_toan: 100`, `co_ty_le_theo_nhanh: false`, `ty_le_cac_gia_tri: []`, `ghi_chu_nguyen_van: null`.
- `_goc` chứa bản chữ thô của `ten_hoat_chat`, `duong_dung`, `dang_dung`, `don_vi`.

### 3.3. `data/kb_staging/bhyt/hang_duyet_hoat_chat.jsonl`

| Trường | Kiểu | Ý nghĩa |
|:--|:--|:--|
| `dong_id` | chuỗi | Khoá dòng danh mục chưa ánh xạ chắc chắn được |
| `phu_luc` | chuỗi | `"I"` hoặc `"II"` |
| `stt` | số nguyên | Số thứ tự trong phụ lục |
| `ten_hoat_chat_van_ban` | chuỗi | Tên hoạt chất đã chuẩn hoá |
| `la_phoi_hop` | boolean | Cờ thuốc phối hợp (`" + "`) |
| `loai_loi` | chuỗi | `"mo_ho"` (nhiều ứng viên, đa công thức hoặc chỉ khớp một phần) hoặc `"khong_khop"` |
| `ly_do` | chuỗi | Lý do chi tiết từ `DrugResolver` theo từng bước thử (`day_du`, `ten_goc_truoc_ngoac`, `tach_phan`) |
| `ung_vien` | mảng chuỗi | Danh sách `hoat_chat_id` ứng viên (nếu có) để người duyệt xem xét |

## 4. Số đo và kết quả kiểm (mục 3.4)

Toàn bộ số đo tách bảng và kết quả kiểm tra tự động do script tính và ghi trực tiếp mỗi lần chạy — **xem `data/kb_staging/bhyt/bao_cao_tach.md`**, gồm:
- SHA-256 tệp vào, tổng số dòng `<tr>`, số dòng thuốc Phụ lục I (kỳ vọng 1.133), số STT riêng Phụ lục I (kỳ vọng 1.037, liên tục 1–1037), số đề mục nhóm, số ô ghi chú gốc (kỳ vọng 205) và số dòng có ghi chú sau trải `rowspan`, số dòng và STT Phụ lục II (kỳ vọng 59 STT);
- kết quả kiểm an toàn văn bản (`U+FFFD`, ký tự rộng 0 / đảo chiều `U+200B–U+200F`, `U+202A–U+202E`, `U+2066–U+2069`, `U+FEFF`, thẻ HTML còn sót, phần tử ẩn CSS, câu nghi nhắm vào agent);
- danh sách đề mục nhóm nghi gõ sai (giữ nguyên trong JSONL, không tự sửa);
- số lượng và danh sách dòng `can_hoi_chan`, kèm giải thích chênh lệch 21 vs 22 so với `manifest.json`;
- phân bố `ty_le_thanh_toan` và danh sách dòng `co_ty_le_theo_nhanh = true`;
- bảng toàn bộ cụm chữ đường dùng gặp ở cột 3 kèm số lần, mã đã gán và dấu `CẦN DUYỆT` cho cụm chưa có quy tắc;
- tỷ lệ khớp hoạt chất theo `do_tin_cay_anh_xa` (`tu_dong` / `chac_chan` / `can_duyet` / còn rỗng), danh sách đầy đủ tên còn rỗng và mẫu 30 mục `chac_chan` (seed 1) để kiểm tay. Số đo sau ánh xạ thủ công, Phụ lục I (1.133 dòng): 802 `tu_dong`, 125 `chac_chan`, 68 `can_duyet`, 138 còn rỗng (trước đó 331 rỗng); Phụ lục II (61 dòng): 59 còn rỗng (dược chất phóng xạ, chất đánh dấu);
- toàn bộ trường của 13 STT mẫu (albumin 463, glucosamin 80, diacerein 79, adalimumab 81, gefitinib 395, imatinib 396, eltrombopag 483, trimetazidin 492, lansoprazol 677, levetiracetam 151, isosorbid 490, trastuzumab 402, liraglutide 794).

## 5. Việc còn mở

- **Đối chiếu bản quét VBHN 15 / TT 20 gốc:** bổ sung `trang_pdf_vbhn15`, đối chiếu 100% các dòng có ghi chú của tập đợt đầu và tối thiểu 5% ngẫu nhiên phần còn lại (plan 1.12 mục 8.4), xác nhận và đính chính các lỗi gõ lại từ HTML (ví dụ đề mục `"23. Thuốc chống thoái hóa khớp"`) theo bản chính thức rồi mới nâng `do_tin_cay_trich`.
- **Duyệt `anh_xa_thu_cong.yaml` và `hang_duyet_hoat_chat.jsonl`:** dược sĩ và người phụ trách từ điển duyệt các mục `can_duyet` (ví dụ `Isosorbid (dinitrat hoặc mononitrat)`, `Albumin`) và quyết định có bổ sung trục hoạt chất cho các tên chưa có trong `tra_cuu.sqlite` (xem danh sách trong `bao_cao_tach.md` mục 7); không tự đoán bằng LLM, không tạo mã mới ở B1.
- **Duyệt cụm đường dùng `khac`:** rà các cụm cột 3 được đánh dấu `CẦN DUYỆT` trong `bao_cao_tach.md` (ví dụ dòng chỉ ghi dạng bào chế như `"Phức hợp lipid"`) và xác nhận quy ước `"Đặt dưới lưỡi"` → `khac`.
- **Tách tiêu chí điều kiện thanh toán (B3):** phân rã `ghi_chu_nguyen_van` thành cây `bieu_thuc_dieu_kien` và `bhyt_tieu_chi` cho tập hoạt chất đợt đầu, sau đó mới nạp vào `data/kb_curated/bhyt/` và lược đồ `tri_thuc.bhyt_*`.

## 6. Cách chạy lại và kiểm tra

Chạy từ thư mục gốc kho:

```powershell
uv run python -I tools/tach_danh_muc_bhyt.py
```

Hoặc ghi đè đường dẫn nguồn/đích:

```powershell
uv run python -I tools/tach_danh_muc_bhyt.py --dau_vao data/kb_sources/van_ban_byt/tt20_html/tt20-2022-tt-byt.html --thu_muc_ra data/kb_staging/bhyt
```

- Script trả mã thoát `0` khi và chỉ khi toàn bộ kiểm an toàn văn bản bằng `0` và toàn bộ kiểm số dòng/STT/ô ghi chú/cột hạng đều đạt.
- Nếu kiểm an toàn văn bản phát hiện vi phạm, script ghi chi tiết vào `bao_cao_tach.md`, dừng trước khi tạo JSONL và trả mã thoát `1`.
- Đầu ra tất định (không chứa dấu thời gian chạy, sắp xếp theo `stt`, `thu_tu_dong`, kết thúc dòng LF): chạy hai lần liên tiếp cho ra các tệp giống hệt nhau theo từng byte.
