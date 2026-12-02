# Brief BHYT-B1-fix-1 – Bảng ánh xạ hoạt chất cho các dòng danh mục BHYT chưa khớp

- **Ngày:** 02/12/2026.
- **Người làm:** sub Claude Sonnet. Được chạy Python, không cần mạng.
- **Đọc trước:**
  - `plan/briefs/BHYT-B1-tach-danh-muc.md`;
  - `data/kb_staging/bhyt/bao_cao_tach.md`, mục 7;
  - `data/kb_staging/bhyt/hang_duyet_hoat_chat.jsonl`;
  - `tools/tach_danh_muc_bhyt.py` (hàm `resolve_record_ingredients`, `_resolve_single_segment`);
  - `app/kb/dictionary/axis.py` (`VIET_TO_INTERNATIONAL`);
  - `app/kb/resolver/resolver.py`.

## 1. Vấn đề

Script B1 tách bảng đúng, nhưng 331/1.133 dòng Phụ lục I có `thanh_phan: []`. Lý do là bộ phân giải không nhận cách viết tiếng Việt trong văn bản, ví dụ:
- "Pilocarpin", "Halothan", "Hydroxy cloroquin", "Hyoscin butylbromid", "Dexibuprofen";
- "Albumin": trục chỉ có mã `albumin_human_usp`;
- "Isosorbid (dinitrat hoặc mononitrat)": phải ra **hai** chất, `isosorbide_dinitrate` và `isosorbide`. Mã `isosorbide` có `ten_viet` là "Isosorbide-5-mononitrate", nên kiểm lại cách trục đặt tên.

Dòng không có mã hoạt chất sẽ không bao giờ hiện khi tra theo hoạt chất. Người dùng sẽ thấy nhầm là "không thuộc danh mục". Mục tiêu là **giảm số dòng chưa khớp xuống thấp nhất, nhưng không ánh xạ sai**.

## 2. Phạm vi tệp

**Được tạo hoặc sửa:**
- Tạo `data/kb_curated/bhyt/anh_xa_thu_cong.yaml`.
- Sửa `tools/tach_danh_muc_bhyt.py`: chỉ phần ánh xạ hoạt chất, đọc thêm tệp YAML trên.
- Tạo `tools/de_xuat_anh_xa_bhyt.py` (tuỳ chọn): script sinh đề xuất. Nếu tạo thì chỉ dùng thư viện chuẩn và mã có sẵn.
- Chạy lại script tách để sinh lại `data/kb_staging/bhyt/*`.
- Cập nhật `docs/du-lieu/bhyt-danh-muc.md` (số đo, cách ánh xạ, trạng thái duyệt).

**Cấm:**
- sửa từ điển chung (`app/kb/**`, `data/kb_curated/tra_cuu/`, `data/kb_curated/tu_dien/`, DB);
- sửa `app/`, `db/`, `web/`, `tests/`, `config/`, `plan/`;
- cài gói, gọi mạng, commit.

Một swarm Neon (B2) đang sửa `app/`, `db/`, `web/`, `tests/bhyt/` và `data/kb_curated/bhyt/quy_dinh_chung.yaml`. **Không đụng các tệp đó.**

## 3. Yêu cầu

### 3.1. Tệp `anh_xa_thu_cong.yaml`

Khoá theo **tên văn bản đã chuẩn hoá** (`ten_hoat_chat_van_ban`), không khoá theo `dong_id`, để dùng lại được khi văn bản đổi STT. Mỗi mục có:

```yaml
- ten_van_ban: "Pilocarpin"
  hoat_chat_ids: ["pilocarpine"]          # một hoặc nhiều; phối hợp thì đủ các thành phần
  cach_khop: quy_tac_viet_quoc_te         # | ten_goc_truoc_ngoac | tach_phoi_hop | nguoi_de_xuat
  do_tin_cay: chac_chan                    # | can_duyet
  ly_do: "Thêm 'e' cuối, khớp INN pilocarpine trong tra_cuu_hoat_chat"
  trang_thai: cho_duoc_si_duyet
```

Quy tắc chọn:
- **`chac_chan`:** chỉ khi có **đúng một** mã trong `tra_cuu_hoat_chat` khớp, sau một phép biến đổi chính tả có thể giải thích. Các phép được dùng:
  - thêm hoặc bỏ "e" cuối;
  - `c`/`k` ↔ `ch` ở các âm tiếng Việt quen dùng (cloroquin → chloroquine);
  - `f` ↔ `ph`;
  - `i` ↔ `y`;
  - `-in` ↔ `-ine`;
  - bỏ khoảng trắng chen giữa ("Hydroxy cloroquin");
  - tên muối hoặc este đi kèm (butylbromid → butylbromide, natri, kali…) quy về hoạt chất gốc nếu trục quy như vậy.
- **`can_duyet`:**
  - có nhiều ứng viên, hoặc phải hiểu nghĩa (ví dụ "Albumin" → `albumin_human_usp`; "Immune globulin"; "Insulin người trộn, hỗn hợp");
  - tên nhóm hoặc hỗn hợp không có một hoạt chất rõ (ví dụ "Acid amin", "Dextran 60", "Macrogol + natri sulfat + …").

  Ghi ứng viên vào `ly_do`. Phải đánh `can_duyet` thì vẫn điền `hoat_chat_ids` nếu có ứng viên tốt nhất; nếu không thì để rỗng.
- **Không tìm được mã nào trên trục:** để `hoat_chat_ids: []`, `ly_do: "không có trên trục hoạt chất"`. **Không tạo mã mới.**
- **Isosorbid (dinitrat hoặc mononitrat):** hai mã, `cach_khop: tach_phoi_hop`. Ghi rõ đây không phải phối hợp mà là "một trong hai dạng". Đặt `la_phoi_hop: false` cho dòng (sửa trong script nếu cần), và ghi `dang_thay_the: true` trong YAML.

### 3.2. Script tách

- Thứ tự áp: bộ phân giải như cũ trước. Chưa khớp thì tra YAML.
- Mục YAML áp vào dòng thì `thanh_phan[].cach_khop` lấy theo YAML. Thêm `do_tin_cay_anh_xa`: `tu_dong` / `chac_chan` / `can_duyet`.
- Mục `can_duyet` **vẫn ghi vào `thanh_phan`**, để thuốc hiện được khi tra, nhưng có cờ để giao diện ghi "ánh xạ chờ duyệt".
- `hang_duyet_hoat_chat.jsonl` chỉ còn những dòng không có mã nào.
- Mỗi `hoat_chat_id` trong YAML phải có trong `tra_cuu_hoat_chat` (kiểm bằng `tra_cuu.sqlite`, bảng `hoat_chat`). Mã lạ thì script dừng với mã thoát khác 0.
- Giữ đầu ra tất định.

### 3.3. Báo cáo

Cập nhật `bao_cao_tach.md` mục 7:
- số dòng PL I theo `do_tin_cay_anh_xa`;
- số dòng còn rỗng, kèm danh sách tên (đủ, không cắt);
- 30 mục `chac_chan` lấy ngẫu nhiên cố định (seed 1) để Claude kiểm tay.

## 4. Nghiệm thu (Claude chạy lại)

- `uv run python tools/tach_danh_muc_bhyt.py` chạy hai lần ra tệp giống hệt; vẫn 1.133 dòng, 1.037 STT, 205 ô ghi chú.
- Albumin có `thanh_phan` (mức `can_duyet`). Isosorbid có 2 mã. Pilocarpin, Halothan, Hydroxy cloroquin khớp `chac_chan` đúng INN.
- Số dòng còn rỗng giảm rõ so với 331. Mỗi dòng còn rỗng có lý do.
- Claude lấy 30 mục `chac_chan` ngẫu nhiên, đối chiếu tay: **0 sai**. Có một sai thì cả lô phải làm lại.
- `uv run ruff check tools/` sạch; `uv run ruff format --check` cho tệp đã sửa.

## 5. Trả về

Báo cáo ≤ 400 từ gồm:
- số trước và sau;
- quy tắc chính tả đã dùng;
- các trường hợp khó;
- tên không có trên trục (gợi ý có nên bổ sung trục không, nhưng không tự bổ sung).
