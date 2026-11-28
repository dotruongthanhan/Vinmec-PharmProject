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
