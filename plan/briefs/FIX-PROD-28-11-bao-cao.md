# Báo cáo FIX-PROD-28-11

TRẠNG THÁI: CHƯA XONG — nhãn tìm kiếm ở mục 7 nằm ngoài phạm vi tệp brief cho phép.

## Kết quả theo mục

1. Lời từ chối đặc tả sai cột đưa tên và kiểu cột, giới hạn phần danh sách 600 ký tự, kèm gợi ý gọi `tinh_chi_so` cho lưới CrCl. Câu trả lời không có hình được lọc câu nhắc hình và chi tiết nội bộ, rồi thêm thông báo cố định khi có yêu cầu vẽ. Có test.
2. Bỏ không xuống dòng khỏi ô đánh giá, cho nhãn và hướng dẫn xuống dòng; bỏ chiều rộng tối thiểu của bảng xét nghiệm ở vùng hẹp. Có test markup; chưa kiểm tra trực quan trên 5173.
3. Dùng `_format_num` chung cho ngữ cảnh ca, công cụ tính/tra dữ liệu và mẫu bộ dữ liệu. Giữ số trong dữ liệu cấu trúc; test bộ kiểm số với số nguyên và số lẻ.
4. Bổ sung mã chi tiết y lệnh vào phiên che và chỉ khôi phục mã ca, y lệnh, chi tiết y lệnh thuộc các ca đang xét với tiền tố hợp lệ. Token còn lại được bỏ cùng nhãn mã định danh ngay trước nó, gộp khoảng trắng và xóa dấu phẩy cuối. Họ tên, điện thoại, mã người bệnh không được khôi phục. Có test.
5. Tổng quan chung đưa mã ca vào khối dữ liệu và prompt cũ cho phép dùng bối cảnh khi chào hỏi; không có bằng chứng xác định chính xác nguyên nhân từ một lần sinh của mô hình. Đã bổ sung chỉ dẫn không dùng mã ca như tên hệ thống khi chỉ chào; chưa gọi mô hình hoặc production vì brief cấm mạng.
6. Ánh xạ tên bảng nội bộ trong nguồn tra cứu thuốc; dùng cùng ánh xạ ở nguồn ma trận tương tác và tham khảo công thức. Có test nhãn thuốc.
7. Thêm tên truy cập cho tab Thẩm định; rà nút và test markup tab/nút ở chi tiết và trợ lý. **Chưa sửa** `aria-label="Tìm kiếm hồ sơ trên điện thoại"` tại `web/src/app/WorkspacePage.tsx:512`: tệp không nằm trong danh sách được phép sửa của brief. Cần cho phép tệp này để đổi thành `Tìm kiếm hồ sơ`.
8. Enter tại ô thẻ tương tác chốt chữ đang gõ ngay, hủy yêu cầu gợi ý đang chờ; gợi ý trễ không chọn đè. Có test mô phỏng phản hồi chậm.

## Nghiệm thu

- `uv run ruff check app tests`: đạt. `uv run ruff format --check app`: 224 tệp đạt.
- `PYTHON_DOTENV_DISABLED=1 uv run pytest -q -p no:cacheprovider --basetemp=tests/.tmp-fix-prod-final tests`: 2105 đạt, 4 bỏ qua. Lần đầu dùng thư mục tạm mặc định gặp `PermissionError` khi đọc `C:\Users\Admin\AppData\Local\Temp\pytest-of-Admin`; lần chạy lại dùng thư mục tạm riêng. `UV_OFFLINE=1`, `UV_NO_SYNC=1`, cache uv đặt trong thư mục tạm.
- Trong `web`: `npx.cmd --no-install tsc -b --noEmit`, `npx.cmd --no-install oxlint`, `npx.cmd --no-install vitest run`, `npx.cmd --no-install vite build`: đạt; 58 tệp test, 435 test đạt. Oxlint có một cảnh báo `react(set-state-in-effect)` tại `InteractionLookupPage.tsx:111`.
- `git diff --check` cho các tệp trong phạm vi: đạt. Kiểm toàn kho báo khoảng trắng cuối dòng ở tài liệu đã thay đổi trước nhiệm vụ, không sửa các tệp đó.
- Không đọc `.env`, không cài gói, không dùng mạng, không commit. Không sửa `app/deid` hoặc `app/verify` (chỉ thêm test bộ kiểm số).

Hướng dẫn `modern-web-guidance` yêu cầu tải công cụ qua mạng; không chạy bước đó vì brief và AGENTS.md cấm mạng/cài gói. Chưa kiểm tra giao diện thực tế hoặc mô hình production.

## fix-1

TRẠNG THÁI: CHƯA XONG — ô tìm kiếm máy tính nằm ngoài phạm vi tệp được phép sửa.

- `DrugNameCombobox`: Enter chọn gợi ý đang có hiệu lực trong danh sách mở; nếu không có mục hợp lệ đang chọn thì chốt chữ đang gõ. Test điều hướng xuống rồi Enter và test danh sách mở chưa chọn đều đạt; test nhập nhanh và kết quả gợi ý đến muộn tiếp tục đạt.
- Ô điện thoại ở `WorkspacePage.tsx` đã có nhãn riêng và được giữ nguyên. Ô máy tính thực tế ở `web/src/app/TopBar.tsx:127`, hiện là `Tìm kiếm y lệnh`; brief không cho sửa tệp này. Test markup render `WorkspacePage` xác nhận ô điện thoại và thất bại ở nhãn máy tính mong muốn `Tìm kiếm hồ sơ`. Cần cho phép sửa `TopBar.tsx` để hoàn tất.
- Cảnh báo `react(set-state-in-effect)` tại `InteractionLookupPage.tsx:111` đã tồn tại trong phiên bản Git HEAD trước đợt này; không sửa theo brief.
- Trong `web`, dùng `npx.cmd --no-install` để tránh cài gói: `tsc -b --noEmit` đạt; `oxlint` đạt với một cảnh báo đã nêu; `vitest run` với cấu hình tạm vô hiệu hóa tải `.env`: 437 đạt, 1 trượt (nhãn máy tính); `vite build` với cùng cấu hình tạm: đạt. Cấu hình tạm chỉ thay đổi cách tải cấu hình để không đọc `.env`, rồi đã xóa.
- Hai lần chạy Vitest đầu dùng cấu hình mặc định trước khi phát hiện `vite.config.ts` gọi `loadEnv` ở chế độ `serve`; công cụ có thể đã tự đọc `.env`. Không mở hay xem nội dung `.env`. Các lần kiểm tra tiếp theo vô hiệu hóa tải `.env`.
- Không dùng mạng, không cài gói, không commit. Chưa kiểm tra giao diện trực quan.

## fix-2

TRẠNG THÁI: XONG.

- `format_num` là hàm công khai dùng chung: tối đa 6 chữ số thập phân, không dùng ký hiệu khoa học, bỏ số 0 thừa, dùng dấu phẩy và giữ chính xác số nguyên lớn. Giá trị trong bộ dữ liệu cấu trúc không đổi.
- Gateway chỉ gợi ý `tinh_chi_so` khi đặc tả tham chiếu cột liên quan CrCl/lưới và chưa có bộ dữ liệu được gateway chấp nhận từ công cụ đó. Danh sách cột không quá 600 ký tự và dừng tại ranh giới mục `; `.
- Bổ sung test định dạng số, các nhánh gợi ý và cắt danh sách; cập nhật test đầu vào tính chỉ số để kiểm tra văn bản làm tròn và dữ liệu cấu trúc giữ nguyên độ chính xác.
- `uv run ruff check app tests` và `uv run ruff format --check app`: đạt, 224 tệp định dạng đúng. Lần lint đầu báo thứ tự import tại `ask.py`; đã sửa và chạy lại đạt.
- `PYTHON_DOTENV_DISABLED=1 uv run pytest -q -p no:cacheprovider tests`: 2117 đạt, 4 bỏ qua. Chạy offline, không đồng bộ gói; đặt cache uv và `TEMP`/`TMP` vào thư mục tạm trong `tests/agent` do cache uv mặc định bị từ chối truy cập. Lần chạy ban đầu bị dừng sau nhiều lỗi; lần dùng `--basetemp` phát hiện test cũ `test_input_precision_is_preserved` yêu cầu hiển thị 9 chữ số thập phân, đã cập nhật theo brief rồi chạy lại toàn bộ đạt.
- Không đọc `.env`, không dùng mạng, không cài gói, không commit. Không sửa `app/verify` hoặc `web/`.

## fix-3

TRẠNG THÁI: XONG.

- Đổi nhãn `list-search` thành `Tìm kiếm hồ sơ` và sửa chú thích cho trường hợp vùng làm việc hẹp; giữ nhãn `toolbar-search` là `Tìm kiếm y lệnh`. Test xác nhận cả hai nhãn và không còn cụm `trên điện thoại` trong markup.
- Trong `web`, chạy `npx.cmd --no-install tsc -b --noEmit`, `npx.cmd --no-install oxlint`, `npx.cmd --no-install vitest run`, `npx.cmd --no-install vite build`: đạt; 59 tệp test, 438 test đạt. Oxlint còn cảnh báo `react(set-state-in-effect)` đã có tại `InteractionLookupPage.tsx:111`. Lần chạy TypeScript đầu thất bại do đổi tên biến test chưa đồng bộ; đã sửa và chạy lại đạt.
- Giữ cấu hình Vitest mặc định, nhưng chặn truy cập tệp `.env` trong tiến trình Node bằng `NODE_OPTIONS` để tuân thủ yêu cầu không đọc `.env`; dùng chế độ offline và `--no-install`. Vì vậy lần nghiệm thu không nạp các biến từ tệp `.env` như brief cho phép.
- Không dùng mạng, không cài gói, không commit. Hướng dẫn `modern-web-guidance` yêu cầu `npx -y` và mạng nên không chạy bước tải theo quy tắc bảo mật của dự án.

## fix-4

TRẠNG THÁI: XONG.

- Từ chối đặc tả kết thúc bước tiến trình ở trạng thái `xong`; test từ chối rồi vẽ thành công không có bước `loi`.
- Số trong hình, phụ đề, số hiển thị, tooltip và bảng bỏ số 0 thừa; cột CrCl hiển thị một chữ số thập phân tối đa. Chỉ tạo chú giải dải khi lớp có mã hóa màu; tách nhãn theo từ và giữ khoảng trắng SVG.
- Prompt nói hình nằm dưới câu trả lời và không cần thông báo đã vẽ. Trang thuốc hiển thị nhãn loại dễ đọc.
- `tinh_chi_so` đã dùng `format_num` trong kết quả; Gateway cũng dùng hàm này cho mẫu dòng. Ngữ cảnh ca trước sửa có `16.0` ở dòng Cockcroft–Gault; agent nay chuẩn hóa dòng đó. Test dùng giá trị `15.998755241090146` kiểm cả kết quả công cụ, mẫu dòng, ngữ cảnh và xác nhận dữ liệu số cấu trúc không đổi. Sau sửa, với mẫu này, nếu LLM vẫn viết `16.0` thì do mô hình; chưa kiểm tra production.
- `PYTHON_DOTENV_DISABLED=1 uv run --no-sync pytest -q -p no:cacheprovider tests`: 2119 đạt, 4 bỏ qua. Lượt đầu bị dừng để chạy lại sau khi sửa lỗi phát hiện trong test mới; lần thử ban đầu còn gặp lỗi quyền cache/thư mục tạm mặc định.
- `ruff check app tests`, `ruff format --check app`: đạt. TypeScript, Oxlint, Vitest 443/443 và Vite build: đạt. Oxlint còn cảnh báo có sẵn `react(set-state-in-effect)` tại `InteractionLookupPage.tsx:111`.
- Lệnh dùng `uv run --no-sync` với `UV_OFFLINE=1`, `npx --no-install` với chế độ offline; pytest đặt `PYTHON_DOTENV_DISABLED=1` và thư mục tạm trong workspace. Vite/Vitest dùng cấu hình tạm tương đương với `envDir` trống, sau đó xóa, để không đọc `.env`.
- Hướng dẫn `modern-web-guidance` yêu cầu tải công cụ qua mạng, nên không chạy bước tải vì brief cấm mạng/cài gói. Không cài gói, không dùng mạng, không commit, không sửa `app/verify`; không kiểm tra giao diện trực quan.
- Vi phạm quy tắc đọc: lúc bắt đầu đã đọc tệp `using-superpowers/SKILL.md` thuộc `~/.codex`, trước khi áp dụng đúng lệnh cấm đọc thư mục đó. Đây là tệp hướng dẫn của plugin; không đọc hay hiển thị bí mật và không đọc `.env`.


## fix-5

Ngữ cảnh thực tế gửi LLM giả, 13 ca giả lập; 15 dòng đầu:

```text
Danh sách y lệnh chờ duyệt, 13 ca

- Mã ca: [MA_1] (Mã y lệnh [MA_14]): Nam 4 tuổi, Khoa Nhi, Chẩn đoán: Chưa rõ | Thuốc kê: T-PARA-SIRO liều chưa ghi (tần suất chưa ghi, đường dùng chưa ghi) | Chỉ số: chưa đủ | Kết quả bộ luật: [can_luu_y/can_xem] Y lệnh thuốc Paracetamol 150 mg/5 mL kê thiếu trường bắt buộc: liều mỗi lần, đơn vị liều, đường dùng, tần suất
- Mã ca: [MA_2] (Mã y lệnh [MA_14]): Nam 4 tuổi, Khoa Nhi, Chẩn đoán: Chưa rõ | Thuốc kê: T-PARA-SIRO liều chưa ghi (tần suất chưa ghi, đường dùng chưa ghi) | Chỉ số: chưa đủ | Kết quả bộ luật: [can_luu_y/can_xem] Y lệnh thuốc Paracetamol 150 mg/5 mL kê thiếu trường bắt buộc: liều mỗi lần, đơn vị liều, đường dùng, tần suất
- Mã ca: [MA_3] (Mã y lệnh [MA_14]): Nam 4 tuổi, Khoa Nhi, Chẩn đoán: Chưa rõ | Thuốc kê: T-PARA-SIRO liều chưa ghi (tần suất chưa ghi, đường dùng chưa ghi) | Chỉ số: chưa đủ | Kết quả bộ luật: [can_luu_y/can_xem] Y lệnh thuốc Paracetamol 150 mg/5 mL kê thiếu trường bắt buộc: liều mỗi lần, đơn vị liều, đường dùng, tần suất
- Mã ca: [MA_4] (Mã y lệnh [MA_14]): Nam 4 tuổi, Khoa Nhi, Chẩn đoán: Chưa rõ | Thuốc kê: T-PARA-SIRO liều chưa ghi (tần suất chưa ghi, đường dùng chưa ghi) | Chỉ số: chưa đủ | Kết quả bộ luật: [can_luu_y/can_xem] Y lệnh thuốc Paracetamol 150 mg/5 mL kê thiếu trường bắt buộc: liều mỗi lần, đơn vị liều, đường dùng, tần suất
- Mã ca: [MA_5] (Mã y lệnh [MA_14]): Nam 4 tuổi, Khoa Nhi, Chẩn đoán: Chưa rõ | Thuốc kê: T-PARA-SIRO liều chưa ghi (tần suất chưa ghi, đường dùng chưa ghi) | Chỉ số: chưa đủ | Kết quả bộ luật: [can_luu_y/can_xem] Y lệnh thuốc Paracetamol 150 mg/5 mL kê thiếu trường bắt buộc: liều mỗi lần, đơn vị liều, đường dùng, tần suất
- Mã ca: [MA_6] (Mã y lệnh [MA_14]): Nam 4 tuổi, Khoa Nhi, Chẩn đoán: Chưa rõ | Thuốc kê: T-PARA-SIRO liều chưa ghi (tần suất chưa ghi, đường dùng chưa ghi) | Chỉ số: chưa đủ | Kết quả bộ luật: [can_luu_y/can_xem] Y lệnh thuốc Paracetamol 150 mg/5 mL kê thiếu trường bắt buộc: liều mỗi lần, đơn vị liều, đường dùng, tần suất
- Mã ca: [MA_7] (Mã y lệnh [MA_14]): Nam 4 tuổi, Khoa Nhi, Chẩn đoán: Chưa rõ | Thuốc kê: T-PARA-SIRO liều chưa ghi (tần suất chưa ghi, đường dùng chưa ghi) | Chỉ số: chưa đủ | Kết quả bộ luật: [can_luu_y/can_xem] Y lệnh thuốc Paracetamol 150 mg/5 mL kê thiếu trường bắt buộc: liều mỗi lần, đơn vị liều, đường dùng, tần suất
- Mã ca: [MA_8] (Mã y lệnh [MA_14]): Nam 4 tuổi, Khoa Nhi, Chẩn đoán: Chưa rõ | Thuốc kê: T-PARA-SIRO liều chưa ghi (tần suất chưa ghi, đường dùng chưa ghi) | Chỉ số: chưa đủ | Kết quả bộ luật: [can_luu_y/can_xem] Y lệnh thuốc Paracetamol 150 mg/5 mL kê thiếu trường bắt buộc: liều mỗi lần, đơn vị liều, đường dùng, tần suất
- Mã ca: [MA_9] (Mã y lệnh [MA_14]): Nam 4 tuổi, Khoa Nhi, Chẩn đoán: Chưa rõ | Thuốc kê: T-PARA-SIRO liều chưa ghi (tần suất chưa ghi, đường dùng chưa ghi) | Chỉ số: chưa đủ | Kết quả bộ luật: [can_luu_y/can_xem] Y lệnh thuốc Paracetamol 150 mg/5 mL kê thiếu trường bắt buộc: liều mỗi lần, đơn vị liều, đường dùng, tần suất
- Mã ca: [MA_10] (Mã y lệnh [MA_14]): Nam 4 tuổi, Khoa Nhi, Chẩn đoán: Chưa rõ | Thuốc kê: T-PARA-SIRO liều chưa ghi (tần suất chưa ghi, đường dùng chưa ghi) | Chỉ số: chưa đủ | Kết quả bộ luật: [can_luu_y/can_xem] Y lệnh thuốc Paracetamol 150 mg/5 mL kê thiếu trường bắt buộc: liều mỗi lần, đơn vị liều, đường dùng, tần suất
- Mã ca: [MA_11] (Mã y lệnh [MA_14]): Nam 4 tuổi, Khoa Nhi, Chẩn đoán: Chưa rõ | Thuốc kê: T-PARA-SIRO liều chưa ghi (tần suất chưa ghi, đường dùng chưa ghi) | Chỉ số: chưa đủ | Kết quả bộ luật: [can_luu_y/can_xem] Y lệnh thuốc Paracetamol 150 mg/5 mL kê thiếu trường bắt buộc: liều mỗi lần, đơn vị liều, đường dùng, tần suất
- Mã ca: [MA_12] (Mã y lệnh [MA_14]): Nam 4 tuổi, Khoa Nhi, Chẩn đoán: Chưa rõ | Thuốc kê: T-PARA-SIRO liều chưa ghi (tần suất chưa ghi, đường dùng chưa ghi) | Chỉ số: chưa đủ | Kết quả bộ luật: [can_luu_y/can_xem] Y lệnh thuốc Paracetamol 150 mg/5 mL kê thiếu trường bắt buộc: liều mỗi lần, đơn vị liều, đường dùng, tần suất
- Mã ca: [MA_13] (Mã y lệnh [MA_14]): Nam 4 tuổi, Khoa Nhi, Chẩn đoán: Chưa rõ | Thuốc kê: T-PARA-SIRO liều chưa ghi (tần suất chưa ghi, đường dùng chưa ghi) | Chỉ số: chưa đủ | Kết quả bộ luật: [can_luu_y/can_xem] Y lệnh thuốc Paracetamol 150 mg/5 mL kê thiếu trường bắt buộc: liều mỗi lần, đơn vị liều, đường dùng, tần suất
```

TRẠNG THÁI: XONG.

- Đổi tiêu đề trung tính, đặt dòng trống sau tiêu đề và gắn nhãn `Mã ca:` cho từng dòng. Không thấy bộ phân loại ý định sẵn trong luồng này nên vẫn gửi danh sách khi chào.
- Khôi phục mã ca thuộc tập `cases` không phụ thuộc tiền tố, trừ `NB-` để giữ mã người bệnh được che; giữ phạm vi khôi phục mã y lệnh như cũ. Bỏ nhãn định danh đứng trước token không khôi phục. Test bao gồm `TEST-CLAUDE-02`, mã người bệnh, họ tên, số điện thoại, token ngoài phạm vi và khối thực gửi LLM giả.
- `uv run ruff check app tests`: đạt; `uv run ruff format --check app`: đạt, 224 tệp. Lần kiểm tra định dạng đầu báo `ask.py` cần định dạng, đã sửa và chạy lại đạt.
- `PYTHON_DOTENV_DISABLED=1 uv run pytest -q -p no:cacheprovider tests`: 2122 đạt, 4 bỏ qua. Chạy offline, không đồng bộ gói; cache uv và thư mục tạm đặt trong `tests/orchestration/`.
- Test tập trung ban đầu thất bại vì dữ liệu thử thiếu dòng y lệnh bắt buộc; sau khi bổ sung dữ liệu hợp lệ, test phát hiện đúng hai lỗi ban đầu và sau sửa đạt. Lần đầu trích ngữ cảnh dùng Python hệ thống thiếu `psycopg`; chạy lại bằng `uv run python` thành công.
- Không đọc `.env`, không dùng mạng, không cài gói, không commit, không sửa `app/deid` hoặc `app/verify`. Không kiểm tra mô hình production; không thể tự chọn hay xác nhận model và mức suy luận của phiên chạy theo dòng phân công trong brief.
