# FIX-PROD-28-11-fix-4 – Hiển thị hình thang liều trên production (sau deploy `0461f4a`)

Người làm: Codex `gpt-6.1-terra` xhigh.

## Claude kiểm production 28/11 (DEMO-02, "Vẽ thang liều meropenem theo CrCl cho ca này", vết `8d6614f1`)

Đạt: lần `ve_bieu_do` đầu bị từ chối (`cot_khong_ton_tai`), mô hình đọc danh sách cột, gọi `tinh_chi_so`, vẽ lại thành công. Hình hiện, kéo thanh creatinin được.

Chưa đạt (đều phía mã):

1. **Khung cảnh báo "Đặc tả không hợp lệ" vẫn hiện trong câu trả lời** dù lượt vẽ sau đã thành công. Nguồn: `app/agent/tools/gateway.py:645` `ghi_buoc("loi", ma_buoc, ly_do="Đặc tả không hợp lệ")`, bước tiến trình trạng thái `loi` được web hiện thành khung cảnh báo trong khối trả lời. Sửa: lời từ chối đặc tả là chuyện bình thường của vòng vẽ, bước kết thúc `xong` với chi tiết trung tính ("Đặc tả cần sửa, đã gửi lại danh sách cột cho trợ lý"), chỉ còn trong "Xem các bước", không hiện khung cảnh báo. Trạng thái `loi` chỉ dùng cho lỗi thật (theo `TRA-LOI-TU-NHIEN-fix-2`). Test: từ chối rồi vẽ thành công → không bước nào `loi`.
2. **Số trên hình: "16,0"** (`CrCl của ca: 16,0`, nhãn điểm `16,0`) trong khi giá trị là `15.998755241090146`. Định dạng số trên web (`web/src/features/minh-hoa/**`, `web/src/lib/**` nếu có hàm chung) phải bỏ `,0` thừa: làm tròn theo số chữ số hợp lý (1 chữ số thập phân cho CrCl), rồi bỏ số 0 cuối (`16,0 → 16`, `15,5` giữ). Áp cho nhãn điểm, ô `so_hien`, `phu_de`, tooltip, bảng xem dạng bảng. Test vitest.
3. **Chú giải "Có / Không"** hiện trên hình dải (`dai`) dù đặc tả không mã hoá màu theo cột logic nào. Chỉ hiện chú giải khi một lớp thật sự mã hoá màu/nhóm theo cột. Test với đặc tả dưới.
4. **Nhãn dải bị dính chữ:** "Một nửa liều khuyến cáo, mỗi12 giờ" (mất khoảng trắng khi ngắt dòng trong SVG). Ngắt dòng phải giữ khoảng trắng giữa từ (hoặc ngắt tại khoảng trắng và không nuốt chữ). Test: nhãn dài ngắt nhiều dòng, ghép lại bằng khoảng trắng đúng như chuỗi gốc.
5. **Câu trả lời ghi "Hình… đã được hiển thị ở phía trên"** trong khi hình nằm **dưới** câu trả lời. Thêm vào prompt agent (config/prompts, chỗ hướng dẫn về hình): hình hiển thị bên dưới câu trả lời; không nói "phía trên"; không cần câu báo đã vẽ. Mô hình vẫn có thể lặp, đây chỉ là giảm.
6. **"16.0 mL/min"** trong câu LLM: giá trị từ `tinh_chi_so` đi vào văn bản tool là `round(15.9988, 2) = 16.0` → `format_num` cho "16". Kiểm lại toàn bộ đường số CrCl tới prompt (kết quả tool, khối ngữ cảnh ca, tóm tắt bộ dữ liệu, mẫu dòng `display_cell`) và chứng minh bằng test là không còn chỗ nào đưa "16.0" hay "15.998755241090146" vào văn bản cho LLM. Nếu sạch thì ghi "do mô hình" trong báo cáo.
7. Trang thuốc hiện "Loại: thuoc" (giá trị thô). Ánh xạ nhãn người đọc ("Thuốc", "Hoạt chất"…) trong `web/src/features/lookup/sourceLabels.ts` hoặc tệp gần đó.

Dữ liệu tái hiện (dùng làm fixture vitest, rút gọn từ phản hồi thật): khối `mh-1` gồm lớp `dai` trên `ds-1` (`x_tu: bien_ve_tu`, `x_den: bien_ve_den`, `nhan: khuyen_cao`; ds-1 có cột logic `can_chinh` với `nhan_dung` "Cần chỉnh liều"/`nhan_sai` "Không cần chỉnh", 4 dòng: `[null,10]`, `[10,25]`, `(25,50]`, `(50,null)` với nhãn "Một nửa liều khuyến cáo, mỗi 24 giờ", "Một nửa liều khuyến cáo, mỗi 12 giờ", "Liều khuyến cáo, mỗi 12 giờ", "Liều khuyến cáo, mỗi 8 giờ"), lớp `diem` trên `ds-4` (`creatinin` 212, `loai_can_nang` "thuc_te", `crcl` 15.998755241090146, lọc theo tham số `cr`, `cn`), lớp `diem` trên `ds-2` (`gia_tri` 15.998755241090146, nhãn "CrCl của ca"), `phu_de` và `so_hien` dùng `o` và `o_theo_khoang`.

## Tệp

`app/agent/tools/gateway.py`, `app/agent/**`, `config/prompts/**`, `web/src/features/minh-hoa/**`, `web/src/features/assistant/**`, `web/src/features/lookup/**`, `web/src/lib/**`, test tương ứng. Báo cáo: mục "fix-4" trong `plan/briefs/FIX-PROD-28-11-bao-cao.md`.
**Cấm:** sửa `app/verify`, đọc `.env`, mạng, cài gói, commit.

## Nghiệm thu

```
uv run ruff check app tests && uv run ruff format --check app
PYTHON_DOTENV_DISABLED=1 uv run pytest -q -p no:cacheprovider tests
cd web && npx tsc -b --noEmit && npx oxlint && npx vitest run && npx vite build
```
