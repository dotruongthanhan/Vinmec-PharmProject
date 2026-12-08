-- Mở rộng ràng buộc CHECK của tri_thuc.bhyt_tieu_chi.loai cho đủ các loại tiêu chí B3/B4,
-- giữ toàn bộ giá trị cũ. Idempotent, chạy trong một giao dịch, không sửa bảng khác, không GRANT.

BEGIN;

DO $$
DECLARE
    constraint_name text;
BEGIN
    FOR constraint_name IN
        SELECT c.conname
        FROM pg_constraint c
        JOIN pg_class t ON t.oid = c.conrelid
        JOIN pg_namespace n ON n.oid = t.relnamespace
        JOIN pg_attribute a ON a.attrelid = t.oid AND a.attnum = ANY(c.conkey)
        WHERE n.nspname = 'tri_thuc'
          AND t.relname = 'bhyt_tieu_chi'
          AND c.contype = 'c'
          AND a.attname = 'loai'
          AND array_length(c.conkey, 1) = 1
    LOOP
        EXECUTE format(
            'ALTER TABLE tri_thuc.bhyt_tieu_chi DROP CONSTRAINT %I',
            constraint_name
        );
    END LOOP;
END
$$;

ALTER TABLE tri_thuc.bhyt_tieu_chi
    ADD CONSTRAINT bhyt_tieu_chi_loai_check CHECK (
        loai IN (
            'chan_doan',
            'muc_do_benh',
            'xet_nghiem_nguong',
            'tinh_trang_lam_sang',
            'dau_an_sinh_hoc',
            'chi_so_nguoi_benh',
            'bac_dieu_tri',
            'noi_ngoai_tru',
            'doi_tuong_nguoi_benh',
            'chi_dinh_nhieu_nguon',
            'chi_dinh_theo_tai_lieu',
            'noi_dung_hoac_chuyen_khoa',
            'ty_le',
            'hoi_chan',
            'cap_cuu',
            'khong_dieu_kien',
            'khong_may_kiem_duoc'
        )
    );

COMMIT;
