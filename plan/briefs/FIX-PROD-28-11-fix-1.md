# FIX-PROD-28-11-fix-1 – Enter bỏ qua gợi ý đang chọn bằng phím; nhãn tìm kiếm hồ sơ

Người làm: Codex `gpt-6.1-terra` xhigh. Đọc `plan/briefs/FIX-PROD-28-11.md` và `-bao-cao.md`.

## Claude review

Nghiệm thu đạt (ruff, pytest 2105, tsc, oxlint, vitest 435, build). Còn 2 việc:

1. **Hồi quy ở `DrugNameCombobox.tsx`** (`commitTextOnEnter`): nhánh mới chạy trước `resolveComboboxKeyDown`, nên khi danh sách đang mở và người dùng đã dùng ↑/↓ chọn một gợi ý (`activeIndex >= 0`), Enter lại chốt chữ thô thay vì gợi ý đang chọn. Sửa: chỉ chốt chữ đang gõ khi **không có gợi ý nào đang được chọn bằng phím** (danh sách đóng, chưa có kết quả, hoặc `activeIndex < 0`). Gợi ý đang chọn thì chọn gợi ý đó như cũ. Giữ nguyên hành vi mục 8 (gõ nhanh, gợi ý về trễ không ghi đè). Test vitest: mở gợi ý, ↓, Enter → thẻ là gợi ý; và test gõ nhanh cũ vẫn đạt.
2. **Nhãn tìm kiếm:** được phép sửa `web/src/app/WorkspacePage.tsx`: ô tìm hồ sơ trên máy tính dùng `aria-label="Tìm kiếm hồ sơ"`; ô trên điện thoại (nếu là phần tử khác) giữ nhãn riêng. Test markup.
3. Cảnh báo oxlint `react(set-state-in-effect)` ở `InteractionLookupPage.tsx:111`: nếu do đợt này thì sửa, nếu có từ trước thì ghi lại, không bắt buộc.

## Tệp

`web/src/features/lookup/**`, `web/src/app/WorkspacePage.tsx`, `web/src/__tests__/**`. Báo cáo: mục "fix-1" trong `plan/briefs/FIX-PROD-28-11-bao-cao.md`.
**Cấm:** đọc `.env`, mạng, cài gói, commit.

## Nghiệm thu

```
cd web && npx tsc -b --noEmit && npx oxlint && npx vitest run && npx vite build
```
