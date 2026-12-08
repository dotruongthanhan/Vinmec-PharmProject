# FIX-PROD-28-11-fix-3 – Nhãn ô tìm kiếm (chốt)

Người làm: Codex `gpt-6.1-terra` xhigh.

Claude chốt: ô trên thanh công cụ (`TopBar.tsx`, "Tìm kiếm y lệnh") giữ nguyên. Ô `list-search` trong `WorkspacePage.tsx` hiện cả khi khung làm việc hẹp trên máy tính (mở trợ lý), nên nhãn không được ghi "trên điện thoại". Đổi thành `aria-label="Tìm kiếm hồ sơ"`, sửa comment cho đúng (hiện khi vùng làm việc hẹp).

Sửa `web/src/__tests__/workspaceSearchLabel.test.tsx`: ô `toolbar-search` có nhãn "Tìm kiếm y lệnh", ô `list-search` có nhãn "Tìm kiếm hồ sơ", không còn chuỗi "trên điện thoại".

Vitest: dùng cấu hình mặc định là được (nạp biến `VITE_*` của web là bình thường), không cần cấu hình tạm.

Tệp: `web/src/app/WorkspacePage.tsx`, test trên, mục "fix-3" trong báo cáo. Cấm: đọc `.env`, mạng, cài gói, commit.

Nghiệm thu: `cd web && npx tsc -b --noEmit && npx oxlint && npx vitest run && npx vite build`
