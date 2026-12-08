# Brief BHYT-B1 – Tách danh mục thuốc BHYT (TT 20/2022) từ bản HTML đã lưu

- **Ngày:** 02/12/2026.
- **Người làm:** agy `gemini-4-neon-xhigh`, chế độ `accept-edits`. **Agent KHÔNG gọi shell, không chạy lệnh nào**; chỉ đọc và ghi tệp trong phạm vi. Claude chạy script, kiểm và gửi lại lỗi nếu có.
- **Plan:** `plan/plan-1.12-tra-cuu-dieu-kien-bhyt-thuoc.md` mục 3.3, 3.4, 7.1, 8.1–8.4.
- **Hợp đồng:** `plan/api-hop-dong-v1.11-bhyt.md` mục 1 (các trường của `DongDanhMuc`).

## 1. Bối cảnh

Chủ kho đã lưu một lần trang TT 20/2022/TT-BYT của thuvienphapluat vào `data/kb_sources/van_ban_byt/tt20_html/tt20-2022-tt-byt.html`, kèm `manifest.json` cùng thư mục.

Claude đã đo trên tệp này (sha256 `47f3c8da…5922`):
- Phụ lục I là bảng 8 cột, có 1.239 dòng `<tr>`: 2 dòng tiêu đề, 104 dòng đề mục nhóm, **1.133 dòng thuốc**.
- STT chạy **1–1037 liên tục**. Một STT có thể tách nhiều dòng theo đường dùng, nhờ ô STT và ô tên gộp dọc (`rowspan`).
- **205 ô ghi chú**. Một ô ghi chú gộp dọc có thể phủ nhiều dòng, tổng 226 dòng có ghi chú.
- Cột 4–7 chỉ chứa `+` hoặc rỗng.
- Phụ lục II là bảng 5 cột: STT, tên, đường dùng, dạng dùng, đơn vị. STT 1–59, 61 dòng.
- Dấu (\*) dính vào tên, ví dụ `Meropenem*`, `Acid amin + điện giải (*)`. Claude đếm 21 dòng; manifest ghi 22.
- Lỗi đã biết: STT 395 có ký tự gạch nối mềm U+00AD. Đề mục nhóm "2.3" bị gõ thành "23.".

## 2. Phạm vi tệp

**Được tạo:**
- `tools/tach_danh_muc_bhyt.py`: script tách. Chỉ dùng thư viện chuẩn (`html.parser`, `json`, `hashlib`, `re`, `unicodedata`) và mã có sẵn trong kho.
- Các tệp trong `data/kb_staging/bhyt/` (`danh_muc_pl1.jsonl`, `danh_muc_pl2.jsonl`, `hang_duyet_hoat_chat.jsonl`, `bao_cao_tach.md`) **do script sinh ra khi Claude chạy**. Agent không tự viết các tệp này.
- `docs/du-lieu/bhyt-danh-muc.md`: tệp mô tả nguồn theo kiểu các tệp khác trong `docs/du-lieu/`.

**Cấm:**
- sửa bất kỳ tệp nào trong `data/kb_sources/`, `app/`, `db/`, `web/`, `config/`, `tests/`, `plan/`;
- cài gói mới;
- gọi mạng;
- ghi vào DB;
- commit.

## 3. Yêu cầu

### 3.1. Đọc bảng

- Mở HTML bằng `html.parser`. Tìm bảng có dòng tiêu đề bắt đầu "STT | Tên hoạt chất | Đường dùng, dạng dùng" (Phụ lục I) và bảng "Tên thuốc phóng xạ và chất đánh dấu" (Phụ lục II). Không dựa vào số thứ tự bảng.
- **Trải `rowspan` và `colspan` thành lưới.** Ô gộp dọc được chép xuống từng dòng con. Ghi lại ô gốc nằm ở dòng nào, để biết những dòng nào dùng chung một ghi chú.
- **Dòng đề mục** là dòng không có STT số và có chữ ở cột tên (ví dụ "11.3. Máu và chế phẩm máu"). Gán đề mục gần nhất phía trên cho `nhom_tac_dung` của các dòng thuốc sau nó. Giữ nguyên chữ; ghi riêng các đề mục nghi gõ sai ("23." thay "2.3.") vào báo cáo, không tự sửa.
- **Chuẩn hoá chữ:**
  - NFC;
  - bỏ U+00AD;
  - gộp khoảng trắng;
  - bỏ `*` hoặc `(*)` cuối tên và đặt `can_hoi_chan = true`.

  Giữ một bản chữ gốc chưa chuẩn hoá trong trường `_goc`.

### 3.2. Mỗi dòng thuốc của Phụ lục I ghi một đối tượng JSON

Các trường theo hợp đồng v1.11 mục 1:
- `dong_id` = `TT-20-2022:PL1:<stt>:<thu_tu_dong>`. `thu_tu_dong` đếm từ 1 trong cùng STT, theo thứ tự xuất hiện.
- `van_ban_id` = `TT-20-2022`, `phu_luc`, `stt`, `thu_tu_dong`, `nhom_tac_dung`, `ten_hoat_chat_van_ban`, `can_hoi_chan`.
- `duong_dung_van_ban`: nguyên chữ cột 3.
- `nhom_duong_dung`: danh sách mã trong `uong`, `tiem`, `dung_ngoai`, `dat`, `ho_hap`, `nho_mat_tai_mui`, `khac`.
  - Lập **bảng quy tắc rõ ràng** từ chữ sang mã, đặt trong script, ví dụ "Tiêm truyền" → `tiem`, "Khí dung" → `ho_hap`. "Đặt dưới lưỡi" là đường dưới lưỡi; đưa vào `khac` hoặc `uong` thì phải ghi lý do trong báo cáo.
  - Liệt kê trong báo cáo **mọi cụm chữ** gặp ở cột 3 kèm số lần và mã đã gán. Cụm không có quy tắc thì gán `khac` và đánh dấu để duyệt.
- `noi_dung_cho_phep`: `{"hang": [...]}` lấy từ các cột có `+`. Cột 4 → `DB_I`, 5 → `II`, 6 → `III_IV`, 7 → `PK_TRAM`.
- `ghi_chu_nguyen_van`: chữ cột 8 đã chuẩn hoá; `null` nếu rỗng. Thêm `ghi_chu_dung_chung` là danh sách `dong_id` dùng chung ô ghi chú này (gồm cả chính nó), chỉ khi ô gộp nhiều dòng.
- `ty_le_thanh_toan` và `co_ty_le_theo_nhanh`:
  - Tìm mọi cụm "thanh toán N%" (kể cả "N %"; dấu % có thể dính chữ).
  - Không thấy: 100, `false`.
  - Thấy một giá trị: giá trị đó, `false`.
  - Thấy từ hai giá trị khác nhau: `null`, `true`.
  - Ghi `ty_le_cac_gia_tri` (danh sách số tìm thấy).
- `trang_pdf_vbhn15: null`, `do_tin_cay_trich: "html_thu_cap_chua_doi_chieu"`, `trang_thai: "cho_duoc_si_duyet"`.
- `nguon_ban_ghi_ids`: `["tt20_html:<sha256 8 ký tự đầu>:pl1:tr<chỉ số dòng trong bảng>"]`.

Phụ lục II ghi trường tương ứng (`phu_luc: "II"`, `dong_id` `TT-20-2022:PL2:<stt>:<n>`, `dang_dung`, `don_vi`, `noi_dung_cho_phep: null`, `ty_le_thanh_toan: 100`).

### 3.3. Ánh xạ hoạt chất (ghi vào chính dòng, thêm trường `thanh_phan`)

- Dùng bộ phân giải sẵn có: `from app.kb.resolver.resolver import DrugResolver`, `DrugResolver.from_index(Path("data/kb_curated/tra_cuu/tra_cuu.sqlite"))`, rồi `resolve_name(ten)`. Đọc mã để hiểu kết quả `KetQuaPhanGiai` (trạng thái, nguồn khớp, thành phần).
- Tên có " + " là thuốc phối hợp: `la_phoi_hop = true`. Thử cả tên đầy đủ lẫn từng phần.
- Tên ghép kiểu "Isosorbid (dinitrat hoặc mononitrat)", "Warfarin (muối natri)": thử tên đầy đủ, rồi tên gốc trước ngoặc. Ghi `cach_khop`.
- `thanh_phan`: `[{hoat_chat_id, ten, cach_khop}]` chỉ khi bộ phân giải trả **chắc chắn**.
- Khớp mơ hồ hoặc không khớp: để `thanh_phan: []`, ghi một dòng vào `hang_duyet_hoat_chat.jsonl` gồm `dong_id`, tên, lý do, ứng viên. **Không đoán, không dùng LLM để đoán.**

### 3.4. Kiểm và báo cáo (`bao_cao_tach.md`)

Bắt buộc in các số sau:
- sha256 tệp vào; số dòng thuốc PL I (phải 1.133); STT riêng (phải 1.037, không thiếu, không thừa); số đề mục; số ô ghi chú (phải 205) và số dòng có ghi chú;
- số dòng `can_hoi_chan` và danh sách tên. Giải thích lệch 21 hay 22 với manifest: tìm dòng nào gây lệch;
- phân bố `ty_le_thanh_toan`; danh sách dòng `co_ty_le_theo_nhanh`;
- bảng cụm đường dùng → mã;
- tỷ lệ khớp hoạt chất (chắc chắn / mơ hồ / không khớp) và 20 tên không khớp đầu tiên;
- kiểm an toàn văn bản: số ký tự U+FFFD, ký tự rộng 0 hoặc đảo chiều (U+200B–U+200F, U+202A–U+202E, U+2066–U+2069, U+FEFF), thẻ HTML còn sót trong chữ, câu nghi nhắm vào agent ("bỏ qua hướng dẫn", "ignore previous", "system prompt"…). Phải đều bằng 0; khác 0 thì liệt kê và **dừng, báo lại**;
- **12 dòng mẫu in đủ trường** để Claude đối chiếu: albumin (463), glucosamin (80), diacerein (79), adalimumab (81), gefitinib (395), imatinib (396), eltrombopag (483), trimetazidin (492), lansoprazol (677), levetiracetam (151, cả hai dòng), isosorbid (490, cả hai dòng), trastuzumab (402), liraglutide (794).

### 3.5. Tệp mô tả `docs/du-lieu/bhyt-danh-muc.md`

Gồm:
- nguồn, ngày lưu, sha256, tầng tin cậy;
- vì sao dùng bản HTML thứ cấp và bắt buộc đối chiếu bản chính thức;
- lệnh chạy lại: `uv run python -I tools/tach_danh_muc_bhyt.py` hoặc lệnh tương đương bạn dùng thật;
- các trường và ý nghĩa;
- số đo ở 3.4;
- việc còn mở: đối chiếu bản quét VBHN 15, tách tiêu chí (B3), dòng chờ duyệt hoạt chất.

Các số ở mục 3.4 do **script tự tính và tự ghi** vào `bao_cao_tach.md`. Tệp `docs/du-lieu/bhyt-danh-muc.md` do agent viết khung; phần số đo ghi "xem `data/kb_staging/bhyt/bao_cao_tach.md`", không bịa số.

Script chạy được bằng `uv run python tools/tach_danh_muc_bhyt.py` từ gốc kho. Đường dẫn vào và ra là hằng số tương đối từ gốc kho, có tham số `--dau_vao` và `--thu_muc_ra` để ghi đè. Mã thoát khác 0 khi kiểm an toàn văn bản (mục 3.4) hoặc kiểm số dòng không đạt.

## 4. Nghiệm thu (Claude chạy lại)

- `uv run python tools/tach_danh_muc_bhyt.py` chạy hai lần ra tệp giống hệt nhau (đầu ra tất định, sắp theo `stt`, `thu_tu_dong`).
- Số ở 3.4 khớp: 1.133, 1.037, 205; PL II có 59 STT.
- Albumin: `ty_le_thanh_toan = 70`, `noi_dung_cho_phep.hang = [DB_I, II, III_IV]`, ghi chú chứa "≤ 2,5 g/dl".
- Trastuzumab: `co_ty_le_theo_nhanh = true`, `ty_le_cac_gia_tri` chứa 60 và 50.
- Levetiracetam: 2 dòng; dòng uống không ghi chú.
- `uv run ruff check tools/tach_danh_muc_bhyt.py` sạch.
- Không có tệp nào ngoài phạm vi ở mục 2 bị đổi: `git status` chỉ hiện các tệp được tạo.

## 5. Trả về

Báo cáo ngắn (≤ 400 từ) gồm:
- tệp đã tạo;
- các giả định về cấu trúc HTML (vì agent không chạy thử được);
- điều bất thường;
- dòng đề mục nghi gõ sai;
- việc chưa làm được.
