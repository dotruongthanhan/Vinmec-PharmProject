-- Bổ sung bằng chứng hội chẩn và đối tượng thanh toán; chủ kho chạy sau khi review.
BEGIN;

ALTER TABLE nghiep_vu.chi_tiet_y_lenh
    ADD COLUMN IF NOT EXISTS doi_tuong_thanh_toan text;
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conrelid = 'nghiep_vu.chi_tiet_y_lenh'::regclass
          AND conname = 'chi_tiet_y_lenh_doi_tuong_thanh_toan_check'
    ) THEN
        ALTER TABLE nghiep_vu.chi_tiet_y_lenh
            ADD CONSTRAINT chi_tiet_y_lenh_doi_tuong_thanh_toan_check
            CHECK (doi_tuong_thanh_toan IS NULL OR doi_tuong_thanh_toan IN ('bhyt', 'dich_vu', 'tu_tuc'));
    END IF;
END
$$;

CREATE TABLE IF NOT EXISTS nghiep_vu.phieu_hoi_chan (
    phieu_hoi_chan_id text PRIMARY KEY,
    dot_dieu_tri_id text NOT NULL REFERENCES nghiep_vu.dot_dieu_tri,
    thoi_diem timestamptz NOT NULL,
    ly_do text CHECK (length(ly_do) <= 500),
    thanh_phan_vai_tro text[] NOT NULL DEFAULT '{}',
    ket_luan text CHECK (length(ket_luan) <= 1000),
    hoat_chat_ids text[] NOT NULL DEFAULT '{}',
    nap_luc timestamptz DEFAULT now(),
    nguon_tep text
);
CREATE INDEX IF NOT EXISTS phieu_hoi_chan_dot_idx ON nghiep_vu.phieu_hoi_chan(dot_dieu_tri_id);
ALTER TABLE nghiep_vu.phieu_hoi_chan ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON TABLE nghiep_vu.phieu_hoi_chan FROM PUBLIC;
GRANT SELECT ON TABLE nghiep_vu.phieu_hoi_chan TO bvienx_app;
GRANT SELECT, INSERT, UPDATE, DELETE, TRUNCATE ON TABLE nghiep_vu.phieu_hoi_chan TO bvienx_loader;
DROP POLICY IF EXISTS bvienx_app_doc ON nghiep_vu.phieu_hoi_chan;
CREATE POLICY bvienx_app_doc ON nghiep_vu.phieu_hoi_chan
    FOR SELECT TO bvienx_app USING (true);
DROP POLICY IF EXISTS bvienx_loader_nap ON nghiep_vu.phieu_hoi_chan;
CREATE POLICY bvienx_loader_nap ON nghiep_vu.phieu_hoi_chan
    FOR ALL TO bvienx_loader USING (true) WITH CHECK (true);

-- SELECT * của view cũ cần được khai triển lại để verify thấy cột mới.
CREATE OR REPLACE VIEW nghiep_vu.v_thuoc_dang_dung WITH (security_invoker = true) AS
SELECT ct.*
FROM nghiep_vu.chi_tiet_y_lenh ct
JOIN nghiep_vu.y_lenh yl ON yl.y_lenh_id = ct.y_lenh_id
WHERE ct.trang_thai_dong = 'active'
  AND yl.trang_thai IN ('da_duyet', 'dang_thuc_hien');

COMMIT;
