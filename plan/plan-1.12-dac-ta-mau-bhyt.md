> **Plan 1.12 – bản đặc tả mẫu (chủ kho đưa vào 02/12/2026, chỉ để đọc tham khảo).** Plan chính, nhận xét bản này và phần sửa ở `plan/plan-1.12-tra-cuu-dieu-kien-bhyt-thuoc.md`. Không giao việc thẳng từ bản mẫu này.

# **ĐẶC TẢ TÍNH NĂNG & KIẾN TRÚC KỸ THUẬT: TRA CỨU VÀ ĐỐI CHIẾU ĐIỀU KIỆN CHI TRẢ BHYT THUỐC BẰNG AI**

**Phiên bản:** 1.0 (MVP)  
**Mục đích tài liệu:** Tài liệu đặc tả yêu cầu sản phẩm (PRD) và thiết kế kiến trúc hệ thống làm đầu vào cho AI lập kế hoạch phát triển, thiết kế cơ sở dữ liệu, xây dựng API và tích hợp giao diện vào Web App hỗ trợ quyết định lâm sàng hiện có.

# **1\. Tổng quan Sản phẩm & Phạm vi Phiên bản (MVP Scope)**

## **1.1. Bối cảnh & Bài toán**

Ứng dụng Web App hiện tại đã có khả năng truy vấn và tổng hợp dữ liệu hồ sơ bệnh án điện tử (EMR), kết quả xét nghiệm (LIS), lịch sử điều trị, tờ hướng dẫn sử dụng (HDSD) thuốc và kiểm tra tương tác thuốc. Tuy nhiên, trong quá trình kê đơn và duyệt thuốc lâm sàng, bác sĩ và dược sĩ vẫn phải tra cứu thủ công các quy định thanh toán Bảo hiểm y tế (BHYT) rời rạc, dễ dẫn đến nguy cơ kê thuốc không đáp ứng điều kiện thanh toán, thiếu bằng chứng cận lâm sàng hoặc sử dụng ngoài nhãn (off-label), gây xuất toán BHYT sau khi người bệnh ra viện.

## **1.2. Mục tiêu của Tính năng**

Bổ sung module Tra cứu & Đối chiếu Điều kiện Chi trả BHYT (BHYT Medication Eligibility Checker) vào Web App hiện có. Hệ thống tự động truy vấn điều kiện và tỷ lệ BHYT chi trả của **đúng loại thuốc/hoạt chất được kê trong y lệnh**, sau đó đối chiếu chéo với dữ liệu thực tế trên **hồ sơ người bệnh** để xác định:

* Thuốc có thuộc phạm vi BHYT thanh toán tại cơ sở hay không.  
* Mức độ/tỷ lệ (%) BHYT chi trả dự kiến cho thuốc đó là bao nhiêu.  
* Hồ sơ người bệnh đã đáp ứng đầy đủ các điều kiện đi kèm chưa, hay đang thiếu bằng chứng/chứng từ nào.

## **1.3. Giới hạn Phạm vi MVP (In-Scope vs. Out-of-Scope)**

### **Trong phạm vi MVP (In-Scope)**

* Đánh giá trên từng thuốc/hoạt chất cụ thể đã có trong y lệnh hiện tại của người bệnh.  
* Truy vấn quy định danh mục, tỷ lệ và điều kiện thanh toán BHYT theo [Thông tư 20/2022/TT-BYT](https://thuvienphapluat.vn/hoi-dap-phap-luat/danh-muc-thuoc-bao-hiem-y-te-chi-tra-2026-gom-nhung-thuoc-nao-138100803.html) và nguyên tắc thanh toán theo [Thông tư 37/2024/TT-BYT](https://luatvietnam.vn/y-te/thong-tu-37-2024-tt-byt-huong-dan-thanh-toan-thuoc-hoa-duoc-sinh-pham-cua-nguoi-tham-gia-bhyt-373848-d1.html).  
* Đối chiếu với Danh mục thuốc trúng thầu nội viện và Tờ hướng dẫn sử dụng (HDSD) thuốc đã được Bộ Y tế cấp phép.  
* Đối chiếu điều kiện của thuốc với dữ liệu bệnh nhân hiện có trong Web App (chẩn đoán ICD-10, diễn biến lâm sàng, kết quả xét nghiệm, chẩn đoán hình ảnh, lịch sử dùng thuốc, trạng thái hội chẩn).  
* Trả về kết quả phân loại mức độ chi trả kèm giải trình từng điều kiện và trích dẫn bằng chứng cụ thể (Explainable AI).

### **Ngoài phạm vi MVP (Out-of-Scope — Để dành cho giai đoạn sau)**

* Không tự động gợi ý đổi sang hoạt chất/biệt dược khác hoặc tự động sửa đổi y lệnh của bác sĩ.  
* Không tính toán số tiền đồng chi trả theo từng mã đối tượng thẻ BHYT (mức hưởng 80%, 95%, 100% trên tổng chi phí đợt khám) và không xuất trực tiếp file XML giám định lên cổng BHXH.

# **2\. Cơ sở Nghiệp vụ & Dữ liệu Quy phạm Pháp luật**

Hệ thống cần tổ chức và chuẩn hóa 3 nguồn tri thức cốt lõi để làm căn cứ đối chiếu:

1. **Danh mục thuốc BHYT của Bộ Y tế:**  
   * Dữ liệu từ Phụ lục I (Danh mục thuốc hóa dược, sinh phẩm) và Phụ lục II (Danh mục thuốc phóng xạ và chất đánh dấu) ban hành kèm theo [Thông tư 20/2022/TT-BYT](https://thuvienphapluat.vn/hoi-dap-phap-luat/danh-muc-thuoc-bao-hiem-y-te-chi-tra-2026-gom-nhung-thuoc-nao-138100803.html), kết hợp các nguyên tắc ghi thông tin và hướng dẫn thanh toán tại [Thông tư 37/2024/TT-BYT](https://luatvietnam.vn/y-te/thong-tu-37-2024-tt-byt-huong-dan-thanh-toan-thuoc-hoa-duoc-sinh-pham-cua-nguoi-tham-gia-bhyt-373848-d1.html) (phân nhóm theo mã ATC, chuẩn hóa tên hoạt chất theo danh pháp quốc tế INN).  
   * Các thuộc tính bắt buộc cần trích xuất: Tên hoạt chất chuẩn (INN), Mã ATC, Đường dùng chuẩn, Dạng bào chế, Hạng bệnh viện được phép thanh toán, Tỷ lệ thanh toán (%) và Cột ghi chú điều kiện thanh toán.  
2. **Danh mục thuốc trúng thầu nội viện (Hospital Formulary):**  
   * Dữ liệu thuốc thực tế đang có hiệu lực thầu tại bệnh viện, ánh xạ theo chuẩn dữ liệu đầu ra tại [Quyết định 130/QĐ-BYT](https://luatvietnam.vn/y-te/quyet-dinh-130-qd-byt-241607-d1.html) và [Quyết định 3176/QĐ-BYT](https://luatvietnam.vn/y-te/quyet-dinh-3176-qd-byt-2024-sua-doi-quyet-dinh-4750-qd-byt-sua-doi-quy-dinh-chuan-du-lieu-dau-ra-370146-d1.html).  
   * Thuộc tính kiểm tra: Mã thuốc nội viện, Tên biệt dược, Hàm lượng, Dạng bào chế, Đường dùng trúng thầu, Hạng bệnh viện của cơ sở, Trạng thái hiệu lực gói thầu.  
3. **Tờ Hướng dẫn sử dụng (HDSD) thuốc & Phác đồ điều trị:**  
   * Tận dụng kho dữ liệu HDSD thuốc sẵn có của Web App (ưu tiên Tờ HDSD kèm theo hồ sơ đăng ký thuốc đã được Bộ Y tế cấp phép, Tờ HDSD của biệt dược gốc/sinh phẩm tham chiếu, Hướng dẫn chẩn đoán và điều trị của Bộ Y tế, và Dược thư Quốc gia Việt Nam).

## **Ma trận 6 Nhóm Điều kiện Kiểm tra BHYT**

| STT | Nhóm điều kiện | Nội dung kiểm tra nghiệp vụ | Nguồn dữ liệu đối chiếu |
| :---- | :---- | :---- | :---- |
| 1 | **Danh mục & Thầu nội viện** | Hoạt chất, hàm lượng, dạng bào chế và đường dùng có nằm trong danh mục BHYT và còn hiệu lực trúng thầu tại viện không. | Thông tư 20/2022/TT-BYT \+ Danh mục thầu nội viện |
| 2 | **Phân hạng bệnh viện** | Cơ sở khám chữa bệnh hiện tại có thuộc hạng bệnh viện được phép sử dụng thuốc theo quy định không. | Thông tư 20/2022/TT-BYT \+ Cấu hình hạng bệnh viện |
| 3 | **Chỉ định bệnh lý (ICD-10 & HDSD)** | Mã bệnh ICD-10 (bệnh chính, bệnh kèm theo) và chẩn đoán lâm sàng có khớp với chỉ định trong Cột ghi chú Thông tư 20 và Tờ HDSD thuốc không (loại trừ kê ngoài nhãn \- off-label). | Hồ sơ bệnh án (EMR) \+ Cột 8 Thông tư 20 \+ Tờ HDSD |
| 4 | **Điều kiện cận lâm sàng** | Người bệnh có kết quả xét nghiệm (LIS) hoặc chẩn đoán hình ảnh (PACS) đạt ngưỡng bắt buộc trước khi chỉ định thuốc không (ví dụ: Albumin máu, eGFR/CrCl, kháng sinh đồ, đo mật độ xương DXA, HbA1c, dấu ấn sinh học). | Kết quả xét nghiệm (LIS) \+ CĐHA \+ Cột 8 Thông tư 20 |
| 5 | **Thủ tục hội chẩn & Chuyên khoa** | Thuốc đánh dấu sao (\*) hoặc kháng sinh ưu tiên quản lý có biên bản hội chẩn hợp lệ chưa; bác sĩ kê đơn có đúng phạm vi chuyên khoa và giới hạn số ngày dùng không. | Hồ sơ hành chính/Hội chẩn \+ Y lệnh |
| 6 | **Trùng lặp nhóm dược lý** | Người bệnh có đang được kê đồng thời 2 thuốc cùng nhóm tác dụng dược lý (ví dụ: 2 NSAIDs, 2 PPIs, 2 Corticoid toàn thân) mà thiếu giải trình chuyên môn không. | Y lệnh hiện tại \+ Lịch sử dùng thuốc gần đây |

# **3\. Kiến trúc Hệ thống & Luồng Xử lý AI (Hybrid Architecture)**

Để đảm bảo độ chính xác tuyệt đối về mặt pháp lý và tránh hiện tượng AI suy diễn sai tỷ lệ thanh toán (hallucination), hệ thống áp dụng kiến trúc lai 3 tầng (Deterministic Rule Engine \+ LLM Clinical Reasoning):

## **3.1. Tầng 1 — Chuẩn hóa & Truy xuất Dữ liệu Đa nguồn (Data Ingestion & Context Aggregation)**

Khi người dùng (bác sĩ hoặc dược sĩ) kích hoạt kiểm tra BHYT cho một y lệnh hoặc một thuốc cụ thể:

1. **Chuẩn hóa thực thể thuốc (Entity Normalization):** Ánh xạ tên biệt dược/mã thuốc trong y lệnh sang bộ định danh chuẩn gồm: `ten_hoat_chat_inn`, `ma_atc`, `duong_dung`, `ham_luong`, và `ma_thuoc_noi_vien`.  
2. **Truy xuất song song (Parallel Context Fetching):** Gọi đồng thời các module/API hiện có của Web App để thu thập:  
   * *BHYT Rule Store:* Bản ghi quy định từ Thông tư 20/37 và Danh mục thầu nội viện khớp với thuốc.  
   * *Drug Label Service:* Toàn văn mục Chỉ định, Liều dùng, Chống chỉ định từ Tờ HDSD thuốc.  
   * *Patient Clinical Context:* Mã bệnh ICD-10 (chính \+ phụ), chẩn đoán văn bản, kết quả xét nghiệm kèm thời gian lấy mẫu, kết quả CĐHA, diễn biến lâm sàng, danh sách thuốc trong đơn hiện tại, lịch sử dùng thuốc trong 30 ngày gần nhất và trạng thái biên bản hội chẩn.

## **3.2. Tầng 2 — Bộ lọc Quy tắc Cứng (Deterministic Rule Pre-check)**

Thực hiện kiểm tra bằng logic lập trình thuần túy (code-based rules) trước khi gọi mô hình ngôn ngữ lớn (LLM):

* **Kiểm tra 1 (Danh mục & Thầu):** Nếu thuốc không có trong Thông tư 20/2022/TT-BYT HOẶC không có trong danh mục trúng thầu nội viện HOẶC sai đường dùng/hàm lượng trúng thầu \$\\rightarrow\$ Trả về ngay kết quả **Không được BHYT chi trả (0% / Tự túc)** kèm lý do cụ thể.  
* **Kiểm tra 2 (Phân hạng bệnh viện):** Nếu hạng bệnh viện hiện tại không nằm trong phạm vi cho phép \$\\rightarrow\$ Trả về **Không được BHYT chi trả (0%)**.  
* **Kiểm tra 3 (Trùng nhóm ATC):** So sánh mã ATC cấp 4/5 của thuốc với các thuốc khác trong cùng y lệnh để gắn cờ cảnh báo trùng nhóm dược lý.

## **3.3. Tầng 3 — Đối chiếu Ngữ nghĩa Lâm sàng bằng LLM (LLM Evidence Grounding)**

Nếu thuốc vượt qua Tầng 2, hệ thống chuyển sang Tầng 3 để đối chiếu các điều kiện lâm sàng phức tạp (chỉ định theo Tờ HDSD, điều kiện Cột 8 Thông tư 20, ngưỡng xét nghiệm, chứng từ hội chẩn):

* **Bước 1 — Phân rã điều kiện (Condition Decomposition):** Tách quy định thanh toán của thuốc thành danh sách các tiêu chí kiểm tra độc lập (ví dụ: Điều kiện 1 về chẩn đoán bệnh, Điều kiện 2 về chỉ số xét nghiệm, Điều kiện 3 về biên bản hội chẩn).  
* **Bước 2 — Truy tìm bằng chứng (Evidence Extraction):** LLM rà soát dữ liệu hồ sơ người bệnh được cung cấp trong prompt, trích xuất chính xác giá trị, ngày giờ và nguồn tài liệu (ví dụ: *Xét nghiệm Albumin máu \= 22 g/L ngày 01/12/2026*).  
* **Bước 3 — Chấm điểm từng tiêu chí & Tổng hợp mức độ chi trả:**  
  * Mỗi tiêu chí nhận một trong 3 trạng thái: `PASS` (Đạt), `FAIL` (Không đạt / Vi phạm), hoặc `MISSING` (Không tìm thấy dữ liệu trong hồ sơ).  
  * Logic tổng hợp:  
    * Nếu có bất kỳ tiêu chí bắt buộc nào là `FAIL` \$\\rightarrow\$ Kết luận `INELIGIBLE` (Tỷ lệ chi trả \= `0%`).  
    * Nếu không có tiêu chí `FAIL`, nhưng có tiêu chí bắt buộc là `MISSING` \$\\rightarrow\$ Kết luận `NEEDS_VERIFICATION` (Cần bổ sung bằng chứng trước khi kết luận; hiển thị mức chi trả tiềm năng nếu bổ sung đủ).  
    * Nếu tất cả tiêu chí đều `PASS` \$\\rightarrow\$ Kết luận `ELIGIBLE_FULL` (100% tỷ lệ danh mục) hoặc `ELIGIBLE_PARTIAL` (tỷ lệ 50%, 70%... theo quy định riêng của hoạt chất trong Thông tư 20).

# **4\. Mô hình Dữ liệu & Cấu trúc Đầu ra (Schemas)**

## **4.1. Cấu trúc Bảng Quy tắc BHYT (`bhyt_drug_rules`)**

Dùng để lưu trữ dữ liệu quy phạm đã được số hóa trong cơ sở dữ liệu quan hệ (PostgreSQL/MySQL):

```
{
  "rule_id": "RULE_TT20_ALBUMIN_IV",
  "drug_inn": "Albumin",
  "atc_code": "B05AA01",
  "route_standardized": "Tiêm truyền tĩnh mạch",
  "hospital_formulary_codes": ["ALB20_100ML", "ALB05_250ML"],
  "hospital_levels_allowed": ["DB", "I", "II"],
  "base_reimbursement_rate": 1.0,
  "requires_consultation": false,
  "structured_conditions": [
    {
      "condition_id": "COND_01",
      "type": "LAB_THRESHOLD",
      "description": "Nồng độ Albumin máu < 25 g/L (hoặc theo điều kiện cụ thể tại Cột 8 Thông tư 20)",
      "target_lab_code": "ALBUMIN_SERUM",
      "operator": "<",
      "threshold_value": 25,
      "unit": "g/L",
      "is_mandatory": true
    },
    {
      "condition_id": "COND_02",
      "type": "INDICATION_MATCH",
      "description": "Chẩn đoán lâm sàng phù hợp với chỉ định trong Tờ HDSD được Bộ Y tế cấp phép",
      "is_mandatory": true
    }
  ],
  "raw_circular_note": "Quỹ BHYT thanh toán theo điều kiện quy định tại Cột 8 Phụ lục I Thông tư 20/2022/TT-BYT và Tờ HDSD thuốc.",
  "effective_from": "2025-01-01"
}
```

## **4.2. Cấu trúc Dữ liệu Đầu ra của API Đánh giá (`BHYTAssessmentResponse`)**

API trả về cấu trúc JSON nhất quán để Frontend hiển thị và lưu vết kiểm toán (audit log):

```
{
  "patient_id": "BN_20261201_001",
  "encounter_id": "HSBA_889900",
  "evaluated_at": "2026-12-01T16:25:00+07:00",
  "items": [
    {
      "prescription_item_id": "YL_001",
      "drug_name": "Human Albumin 20% 100ml",
      "drug_inn": "Albumin",
      "route": "Tiêm truyền tĩnh mạch",
      "coverage_status": "NEEDS_VERIFICATION",
      "determined_reimbursement_rate": null,
      "potential_reimbursement_rate": 1.0,
      "summary_reason": "Thuốc thuộc danh mục BHYT (tỷ lệ 100%) và trúng thầu tại viện, nhưng chưa tìm thấy kết quả xét nghiệm Albumin máu trong hồ sơ hiện tại.",
      "condition_breakdown": [
        {
          "criterion": "Danh mục BHYT & Thầu nội viện",
          "rule_source": "Thông tư 20/2022/TT-BYT & Danh mục thầu 2026",
          "status": "PASS",
          "patient_evidence": "Mã thầu ALB20_100ML đang hiệu lực, đúng đường dùng tiêm truyền tĩnh mạch.",
          "evidence_timestamp": "2026-12-01T16:00:00+07:00"
        },
        {
          "criterion": "Chỉ định lâm sàng theo Tờ HDSD",
          "rule_source": "Tờ HDSD Human Albumin 20% (Cục QLD duyệt)",
          "status": "PASS",
          "patient_evidence": "Chẩn đoán: Xơ gan mất bù, cổ trướng (ICD-10: K74.6) - phù hợp chỉ định bù albumin giảm nặng.",
          "evidence_timestamp": "2026-12-01T15:45:00+07:00"
        },
        {
          "criterion": "Điều kiện xét nghiệm cận lâm sàng bắt buộc",
          "rule_source": "Cột 8 Phụ lục I Thông tư 20/2022/TT-BYT",
          "status": "MISSING",
          "patient_evidence": "Không tìm thấy kết quả định lượng Albumin huyết thanh trong 7 ngày gần nhất.",
          "evidence_timestamp": null
        }
      ],
      "actionable_alert": "Vui lòng kiểm tra hoặc bổ sung kết quả xét nghiệm Albumin máu trước khi xác nhận thanh toán BHYT."
    }
  ]
}
```

# **5\. Thiết kế Tích hợp Giao diện (UI/UX Design)**

Tính năng được thiết kế để hòa nhập liền mạch vào luồng thao tác hiện tại của bác sĩ và dược sĩ trên Web App:

1. **Tab chuyên biệt trên màn hình rà soát y lệnh:**  
   * Bổ sung tab **"Điều kiện BHYT"** nằm cùng hàng với các tab hiện có (*Hồ sơ bệnh án*, *Xét nghiệm*, *Hướng dẫn sử dụng*, *Tương tác thuốc*).  
   * Hiển thị bộ đếm cảnh báo trực tiếp trên nhãn tab (ví dụ: `Điều kiện BHYT (2 cần lưu ý)`).  
2. **Bảng tổng quan mức độ chi trả theo từng thuốc:**  
   * Mỗi dòng thuốc trong y lệnh hiển thị: Tên thuốc, Hoạt chất, Tỷ lệ BHYT danh mục, **Mức độ chi trả AI xác định**, và huy hiệu trạng thái trực quan:  
     * **Màu xanh lá (`Đủ điều kiện - 100%`):** Đáp ứng toàn bộ điều kiện danh mục, thầu và hồ sơ bệnh án.  
     * **Màu xanh dương (`Chi trả một phần - 50% / 70%`):** Đáp ứng đủ điều kiện và hưởng tỷ lệ thanh toán giới hạn theo Thông tư 20\.  
     * **Màu vàng (`Thiếu bằng chứng / Cần kiểm tra`):** Thiếu kết quả xét nghiệm, thiếu biên bản hội chẩn hoặc thiếu mã ICD-10 kèm theo.  
     * **Màu đỏ (`Không được BHYT chi trả - 0%`):** Ngoài danh mục, không trúng thầu, sai đường dùng hoặc không đạt điều kiện chỉ định.  
3. **Ngăn kéo đối chiếu bằng chứng (Side-by-Side Evidence Drawer):**  
   * Khi người dùng nhấp vào từng thuốc, mở panel chi tiết so sánh 2 cột: **Bên trái (Quy định BHYT & Tờ HDSD)** vs. **Bên phải (Bằng chứng trích xuất từ Hồ sơ bệnh nhân)** có gắn liên kết nhanh tới phiếu xét nghiệm hoặc tờ điều trị gốc.  
4. **Cơ chế phản hồi của chuyên gia (Human-in-the-Loop Feedback):**  
   * Cung cấp nút **"Xác nhận đúng"** hoặc **"Báo cáo sai lệch"** trên từng đánh giá của AI để ghi nhận phản hồi của dược sĩ/bác sĩ, phục vụ việc hiệu chỉnh bộ quy tắc nội viện định kỳ.

# **6\. Lộ trình Phát triển & Tiêu chuẩn Kiểm thử (Implementation Plan)**

Đề xuất chia kế hoạch phát triển thành 4 giai đoạn (Sprints) để AI lập trình triển khai tuần tự:

* **Giai đoạn 1 — Chuẩn hóa Dữ liệu & Xây dựng Knowledge Base:**  
  * Thiết kế bảng cơ sở dữ liệu `bhyt_drug_rules` và `hospital_formulary`.  
  * Xây dựng script bóc tách dữ liệu Phụ lục Thông tư 20/2022/TT-BYT (cập nhật theo Thông tư 37/2024/TT-BYT) và công cụ import file Excel danh mục thuốc trúng thầu nội viện.  
  * Chuẩn hóa bộ từ điển ánh xạ tên hoạt chất INN, mã ATC và đường dùng với kho Tờ HDSD hiện có.  
* **Giai đoạn 2 — Phát triển Backend Rule Engine & Context Connector:**  
  * Xây dựng service kết nối dữ liệu từ các module hiện có của Web App (EMR, LIS, lịch sử thuốc, Tờ HDSD) thành cấu trúc `PatientClinicalContext` thống nhất.  
  * Cài đặt Tầng 2 (Deterministic Rule Pre-check) để lọc nhanh các lỗi danh mục, lỗi thầu, lỗi hạng bệnh viện và trùng nhóm ATC.  
  * Xây dựng REST API `POST /api/v1/bhyt/evaluate` hỗ trợ đánh giá đơn lẻ từng thuốc hoặc cả y lệnh.  
* **Giai đoạn 3 — Tích hợp LLM Clinical Verification & Prompt Engineering:**  
  * Thiết kế System Prompt và JSON Schema ép kiểu đầu ra (Structured Output) cho Tầng 3\.  
  * Cài đặt cơ chế kiểm soát trích dẫn (Evidence Grounding) bắt buộc LLM chỉ ra đúng chỉ số/ngày giờ từ hồ sơ bệnh án hoặc báo `MISSING` khi không có dữ liệu (tuyệt đối không suy đoán).  
  * Tối ưu hóa độ trễ (caching kết quả quy định thuốc, chạy song song các thuốc trong cùng đơn).  
* **Giai đoạn 4 — Tích hợp Giao diện Frontend & Kiểm thử Chất lượng (QA):**  
  * Xây dựng UI component bảng đánh giá BHYT và ngăn kéo đối chiếu bằng chứng tích hợp vào Web App.  
  * Xây dựng bộ dữ liệu kiểm thử chuẩn (Golden Test Suite gồm 50–100 ca lâm sàng đại diện cho 5 nhóm tình huống: đủ điều kiện 100%, thanh toán tỷ lệ 50%/70%, thiếu xét nghiệm cận lâm sàng, kê ngoài nhãn off-label, thuốc không trúng thầu).  
  * Đo lường độ chính xác phân loại và tỷ lệ phát hiện đúng bằng chứng thiếu sót trước khi đưa vào vận hành thử nghiệm.

