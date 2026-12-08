# Brief BHYT-B3 – Tách điều kiện BHYT thành tiêu chí máy đọc được (làm theo phần)

- **Ngày:** 02/12/2026.
- **Người làm:** agy `gemini-4-hydrogen-medium` (phần dễ) hoặc `gemini-4-hydrogen-high` (phần khó), **mỗi lượt một phần**. Claude điều phối và review.
- **Không gọi công cụ shell. Không gọi mạng. Không cài gói. Không commit.** Chỉ đọc tệp và ghi đúng một tệp đầu ra của phần được giao.

## 1. Bối cảnh (đọc trước)

- `plan/plan-1.12-tra-cuu-dieu-kien-bhyt-thuoc.md`: mục 3.4 (các kiểu điều kiện, ví dụ thật), 7.1 (bảng `bhyt_tieu_chi`), **7.2 (cây điều kiện, bắt buộc theo)**, 9.2, 13.
- Đầu vào của phần: `data/kb_staging/bhyt/b3/phan_NN_dau_vao.jsonl` (một dòng danh mục mỗi dòng JSON).

Danh mục BHYT (TT 20/2022) có 228 dòng có điều kiện (cột ghi chú) hoặc dấu (\*) phải hội chẩn. Mốc 1 chỉ hiện nguyên văn. Mốc 2 cần máy so điều kiện với hồ sơ ca, nên mỗi câu điều kiện phải được dịch thành **cây điều kiện + danh sách tiêu chí**. Việc này chia 6 phần:

| Phần | Số dòng | Nội dung | Mô hình |
| :-: | :-: | :--- | :--- |
| 01 | 29 | Thuốc có trong y lệnh của 77 hồ sơ hiện có | hydrogen-medium |
| 02 | 20 | Thuốc cho 16 ca BHYT mới và 10 dòng mẫu (albumin, trastuzumab, liraglutide, gefitinib…) | hydrogen-high |
| 03–06 | 179 | Phần còn lại, theo STT | hydrogen-medium, khó thì high |

**Bối cảnh cơ sở (chủ kho chốt 02/12):** Bệnh viện X giả lập **hạng I**, đa khoa, có khoa cơ xương khớp. Không phải bệnh viện chuyên khoa. Tuy vậy **vẫn phải dịch đầy đủ** mọi nhánh, kể cả nhánh chỉ áp cho phòng khám, trạm y tế xã hay bệnh viện chuyên khoa; bộ đánh giá sẽ tự bỏ nhánh không áp dụng nhờ cấu hình cơ sở.

## 2. Đầu ra

Một tệp YAML: `data/kb_curated/bhyt/tieu_chi/phan_NN.yaml` (NN là số phần được giao). **Mỗi dòng đầu vào có đúng một mục, cùng thứ tự.**

```yaml
- dong_id: "TT-20-2022:PL1:463:1"
  ten_hoat_chat_van_ban: "Albumin"          # chép từ đầu vào, để người duyệt dễ đọc
  ty_le_mac_dinh: 70                         # tỷ lệ mức dòng (khi không nhánh nào mang tỷ lệ)
  bieu_thuc_dieu_kien:                       # cây theo mục 7.2; null nếu thật sự không có điều kiện nào
    mot_trong:
      - tieu_chi: "TT-20-2022:PL1:463:1:TC1"
      - tieu_chi: "TT-20-2022:PL1:463:1:TC2"
      - tieu_chi: "TT-20-2022:PL1:463:1:TC3"
  tieu_chi:
    - tieu_chi_id: "TT-20-2022:PL1:463:1:TC1"
      loai: xet_nghiem_nguong
      mo_ta: "Albumin máu ≤ 2,5 g/dl"
      doan_nguyen_van: "albumin máu ≤ 2,5 g/dl"   # PHẢI là chuỗi con nguyên văn của ghi_chu_nguyen_van
      tham_so: {ma_xet_nghiem: albumin, toan_tu: "<=", gia_tri: 2.5, don_vi: "g/dl", cua_so_ngay: 7}
      may_kiem_duoc: true
      nguon_bang_chung: xet_nghiem
      trang_thai: cho_duoc_si_duyet
  ghi_chu_nguoi_duyet: "…"                   # chỗ nào phải hiểu nghĩa, chỗ nào chưa chắc; rỗng nếu không có
```

### 2.1. Cây điều kiện (mục 7.2, thêm một nút mới)

```
bieu_thuc := {"tat_ca": [bieu_thuc, ...]}                     # và
           | {"mot_trong": [bieu_thuc, ...]}                  # hoặc
           | {"mien_khi": bieu_thuc, "thi": bieu_thuc}        # phải có "thi", trừ khi có "mien_khi"
           | {"tieu_chi": "<tieu_chi_id>"}
           | {"chi_ap_dung_tai": {"hang": [...]} | {"loai_benh_vien": [...]},
              "dieu_kien": bieu_thuc}                         # MỚI, xem dưới
```

- Nút nào cũng có thể mang thêm `ty_le` (số nguyên %) và `noi_dung` (như `noi_dung_cho_phep`, ví dụ `{"hang": ["DB_I", "II"], "loai_benh_vien": ["tam_than"]}`).
- **`chi_ap_dung_tai`** dùng cho câu kiểu "Đối với phòng khám đa khoa và trạm y tế xã: Quỹ BHYT thanh toán …" hoặc "Thuốc được cấp phát tại trạm y tế xã theo …": điều kiện con chỉ ràng buộc khi cơ sở thuộc phạm vi đó; ngoài phạm vi thì coi như không có điều kiện này. Mã hạng dùng đúng mã của `noi_dung_cho_phep`: `DB_I`, `II`, `III_IV`, `PK_TRAM`.
- Câu "thanh toán **tại** bệnh viện hạng đặc biệt, hạng I, II và bệnh viện chuyên khoa X" là **nơi dùng**: ghi bằng `noi_dung` trên nút gốc (hoặc nhánh tương ứng), không phải `chi_ap_dung_tai`. Mã loại bệnh viện: `tam_than`, `lao_benh_phoi`, `ung_buou`, `lao_khoa`, `nhi`, `san_nhi`, `truyen_nhiem`, `da_lieu`, `mat`, `tai_mui_hong`, `rang_ham_mat`, `noi_tiet`, `tim_mach`, `phu_san`, `khac` (thêm mã khác thì ghi lý do ở `ghi_chu_nguoi_duyet`).
- **Ghi chú chỉ có điều kiện nơi dùng** (không có tiêu chí nào khác): viết `{"tat_ca": [], "noi_dung": {...}}`. `tat_ca` rỗng nghĩa là "đạt", chỉ còn ràng buộc nơi dùng. (Quy ước chốt sau phần 01.)
- **Ghi chú không đặt điều kiện lên ca** (chỉ liệt kê thêm dạng thuốc được thanh toán): `bieu_thuc_dieu_kien: null`, ghi lý do ở `ghi_chu_nguoi_duyet`.
- "Điều trị cấp cứu" trong ghi chú: dùng `loai: cap_cuu` (`nguon_bang_chung: y_lenh`), không dùng `tinh_trang_lam_sang`.
- Câu loại trừ ("không thanh toán trường hợp …"): chưa có phép phủ định; dùng `khong_may_kiem_duoc` và nói rõ ở `ghi_chu_nguoi_duyet`.
- **Dấu (\*) `can_hoi_chan: true`:** luôn thêm nút `{"mien_khi": {"tieu_chi": "...:HC0"}, "thi": {"tieu_chi": "...:HC1"}}` với `HC1` loại `hoi_chan` ("có biên bản hội chẩn trước khi dùng", `nguon_bang_chung: phieu_hoi_chan`) và `HC0` loại `cap_cuu` ("trường hợp cấp cứu", `nguon_bang_chung: y_lenh`). `doan_nguyen_van` của hai tiêu chí này ghi `"(*)"`. Ghép với cây ghi chú (nếu có) bằng `tat_ca`.
- "và" → `tat_ca`; "hoặc", dấu chấm phẩy liệt kê các trường hợp được thanh toán → `mot_trong`. **Không đổi "hoặc" thành "và" hay ngược lại.** Đọc kỹ câu dài có cả hai.
- Tỷ lệ: nếu ghi chú có tỷ lệ theo từng chỉ định (`co_ty_le_theo_nhanh: true`), gắn `ty_le` vào đúng nhánh. Mọi số trong `ty_le_cac_gia_tri` của đầu vào phải xuất hiện ở đâu đó trong cây hoặc ở `ty_le_mac_dinh`.

### 2.2. Tiêu chí

| `loai` | Khi nào | `tham_so` | `may_kiem_duoc` | `nguon_bang_chung` |
| :--- | :--- | :--- | :-: | :--- |
| `chan_doan` | Bệnh cụ thể ("ung thư vú", "thoái hoá khớp gối") | `{icd_tien_to: ["C50"], mo_ta_benh: "..."}`. **Chỉ ghi mã ICD-10 WHO mà bạn chắc chắn**; không chắc thì để `icd_tien_to: []` và `may_kiem_duoc: false` | true nếu có mã | `chan_doan` |
| `muc_do_benh` | "mức độ nhẹ và trung bình", "tiến xa", "mạn tính" | `{mo_ta: "..."}` | false | `van_ban_tu_do` |
| `tinh_trang_lam_sang` | "sốc", "suy hô hấp tiến triển", "cấp cứu" trong ghi chú | `{icd_tien_to: [...], mo_ta: "..."}` | true nếu có mã | `chan_doan` |
| `xet_nghiem_nguong` | Ngưỡng số | `{ma_xet_nghiem, toan_tu: "<"/"<="/">"/">=", gia_tri, don_vi, cua_so_ngay: 7}`. **Toán tử đúng chữ văn bản**: "dưới" `<`, "không quá"/"≤" `<=`, "trên" `>`. Mã xét nghiệm: dùng mã có sẵn (`creatinin`, `egfr`, `hba1c`, `glucose`, `kali`, `crp`, `alt`, `ast`, `hb`, `bach_cau`, `inr`, `bilirubin`) hoặc mã mới dạng `snake_case` không dấu (ví dụ `albumin`, `tieu_cau`, `her2`, `egfr_dot_bien`) và ghi "mã mới" ở `ghi_chu_nguoi_duyet` | true | `xet_nghiem` |
| `dau_an_sinh_hoc` | "HER2 dương tính", "EGFR dương tính" | `{ma_xet_nghiem, ket_qua: "duong_tinh"}` | true | `xet_nghiem` |
| `chi_so_nguoi_benh` | Tuổi, BMI | `{chi_so: "tuoi"/"bmi", toan_tu, gia_tri}` | true | `xet_nghiem` |
| `bac_dieu_tri` | "không đáp ứng/kháng/không dung nạp với X", "sau khi đã dùng X" | `{hoat_chat_truoc: [...], kieu: "that_bai"/"khong_dung_nap"/"da_dung"}` | false | `van_ban_tu_do` |
| `doi_tuong_nguoi_benh` | "trẻ em dưới 6 tuổi", "người bệnh nội trú" | `{tuoi_toi_da: 6}` / `{loai_dieu_tri: "noi_tru"}` | true | `y_lenh` |
| `chi_dinh_theo_tai_lieu` | "theo chỉ định trong tờ hướng dẫn sử dụng", "theo hướng dẫn chẩn đoán và điều trị của Bộ Y tế" | `{tai_lieu: "to_hdsd"/"huong_dan_byt"}` | false | `van_ban_tu_do` |
| `hoi_chan`, `cap_cuu` | Dấu (\*), xem 2.1 | `{}` | true | `phieu_hoi_chan` / `y_lenh` |
| `khong_may_kiem_duoc` | Mọi điều kiện còn lại | `{}` | false | `van_ban_tu_do` |

- `tieu_chi_id` = `<dong_id>:TC<n>` (đánh số từ 1 theo thứ tự xuất hiện), riêng hội chẩn là `:HC0`, `:HC1`.
- `doan_nguyen_van` phải là **chuỗi con chính xác** của `ghi_chu_nguyen_van` (giữ nguyên dấu, hoa thường, khoảng trắng). Không sửa chính tả.
- `mo_ta` ngắn (≤ 120 ký tự), tiếng Việt, không thêm ý ngoài văn bản.
- Mọi tiêu chí khai báo phải được cây trỏ tới, và cây không trỏ tiêu chí lạ.
- Ghi chú quá rối thì **không đoán**: dùng một tiêu chí `khong_may_kiem_duoc` chứa toàn văn, ghi lý do ở `ghi_chu_nguoi_duyet`. Thà "cần dược sĩ xem" còn hơn luật sai.
- `trang_thai` luôn `cho_duoc_si_duyet`.

## 3. Phạm vi tệp

- **Được ghi:** chỉ `data/kb_curated/bhyt/tieu_chi/phan_NN.yaml` của phần được giao.
- **Cấm:** sửa mọi tệp khác (`app/`, `db/`, `web/`, `tests/`, `tools/`, `plan/`, các tệp `data/` khác, phần khác).

## 4. Nghiệm thu (Claude chạy)

- YAML đọc được; số mục = số dòng đầu vào, cùng thứ tự `dong_id`.
- Mọi `doan_nguyen_van` là chuỗi con của nguyên văn (trừ `"(*)"`).
- Cây hợp lệ theo 2.1; tiêu chí và cây khớp hai chiều; mã hạng hợp lệ.
- Mọi giá trị `ty_le_cac_gia_tri` có mặt trong cây hoặc `ty_le_mac_dinh`.
- Dòng `can_hoi_chan: true` có cặp `HC0`/`HC1`.
- Claude đọc tay **toàn bộ** phần 01 và 02, và 10 mục ngẫu nhiên mỗi phần 03–06: 0 lỗi về "và/hoặc", toán tử, ngưỡng, đơn vị, tỷ lệ. Có lỗi thì làm lại phần đó.

## 5. Trả về

Báo cáo ≤ 250 từ: số mục, số tiêu chí theo `loai`, số mục toàn `khong_may_kiem_duoc`, các dòng khó và cách bạn xử lý, mã xét nghiệm mới đã đặt.
