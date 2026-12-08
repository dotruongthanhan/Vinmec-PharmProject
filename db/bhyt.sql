-- DDL danh mục và điều kiện chi trả BHYT của thuốc (lược đồ tri_thuc, plan 1.12 mục 7.1).
-- Chạy bằng tài khoản chủ DB; sau khi tạo bảng cần chạy lại db/roles.sql để tạo policy RLS
-- (bvienx_app chỉ SELECT, bvienx_loader toàn quyền nạp trên lược đồ tri_thuc).

CREATE SCHEMA IF NOT EXISTS tri_thuc;

CREATE TABLE IF NOT EXISTS tri_thuc.bhyt_van_ban (
    van_ban_id text PRIMARY KEY,
    so_hieu text NOT NULL,
    loai text CHECK (loai IS NULL OR loai IN ('danh_muc', 'huong_dan', 'vbhn', 'khac')),
    ngay_ky date,
    hieu_luc_tu date,
    hieu_luc_den date,
    thay_the_boi text REFERENCES tri_thuc.bhyt_van_ban (van_ban_id),
    nguon_lay text,
    url_goc text,
    sha256 text,
    ngay_lay date,
    tep_trong_kho text,
    dang_dung boolean NOT NULL DEFAULT false,
    nap_luc timestamptz NOT NULL DEFAULT now(),
    CHECK (hieu_luc_den IS NULL OR hieu_luc_tu IS NULL OR hieu_luc_den >= hieu_luc_tu)
);

CREATE TABLE IF NOT EXISTS tri_thuc.bhyt_danh_muc_dong (
    dong_id text PRIMARY KEY,
    van_ban_id text NOT NULL REFERENCES tri_thuc.bhyt_van_ban (van_ban_id),
    phu_luc text NOT NULL CHECK (phu_luc IN ('I', 'II')),
    stt integer NOT NULL CHECK (stt >= 1),
    thu_tu_dong integer NOT NULL CHECK (thu_tu_dong >= 1),
    nhom_tac_dung text,
    ten_hoat_chat_van_ban text NOT NULL,
    la_phoi_hop boolean NOT NULL DEFAULT false,
    dang_thay_the boolean NOT NULL DEFAULT false,
    thanh_phan_thieu text[] NOT NULL DEFAULT '{}',
    duong_dung_van_ban text NOT NULL DEFAULT '',
    nhom_duong_dung text[] NOT NULL DEFAULT ARRAY[]::text[] CHECK (
        nhom_duong_dung <@ ARRAY[
            'uong',
            'tiem',
            'dung_ngoai',
            'dat',
            'ho_hap',
            'nho_mat_tai_mui',
            'khac'
        ]::text[]
    ),
    dang_dung text,
    don_vi text,
    noi_dung_cho_phep jsonb CHECK (
        noi_dung_cho_phep IS NULL OR jsonb_typeof(noi_dung_cho_phep) = 'object'
    ),
    ty_le_thanh_toan integer CHECK (
        ty_le_thanh_toan IS NULL OR ty_le_thanh_toan BETWEEN 0 AND 100
    ),
    co_ty_le_theo_nhanh boolean NOT NULL DEFAULT false,
    ty_le_cac_gia_tri integer[] NOT NULL DEFAULT ARRAY[]::integer[],
    ghi_chu_nguyen_van text,
    ghi_chu_dung_chung text[] NOT NULL DEFAULT ARRAY[]::text[],
    can_hoi_chan boolean NOT NULL DEFAULT false,
    bieu_thuc_dieu_kien jsonb CHECK (
        bieu_thuc_dieu_kien IS NULL OR jsonb_typeof(bieu_thuc_dieu_kien) = 'object'
    ),
    ma_dung_chung text,
    trang_pdf_vbhn15 integer CHECK (trang_pdf_vbhn15 IS NULL OR trang_pdf_vbhn15 >= 1),
    do_tin_cay_trich text NOT NULL DEFAULT 'html_thu_cap_chua_doi_chieu' CHECK (
        do_tin_cay_trich IN (
            'ban_chinh_thuc',
            'html_thu_cap_da_doi_chieu',
            'html_thu_cap_chua_doi_chieu'
        )
    ),
    trang_thai text NOT NULL DEFAULT 'cho_duoc_si_duyet' CHECK (
        trang_thai IN ('cho_duoc_si_duyet', 'da_duyet', 'tu_choi')
    ),
    nguoi_duyet text,
    nguon_ban_ghi_ids text[] NOT NULL DEFAULT ARRAY[]::text[],
    phien_ban text,
    nguon_tep text,
    nap_luc timestamptz NOT NULL DEFAULT now(),
    UNIQUE (van_ban_id, phu_luc, stt, thu_tu_dong)
);

CREATE TABLE IF NOT EXISTS tri_thuc.bhyt_danh_muc_hoat_chat (
    dong_id text NOT NULL REFERENCES tri_thuc.bhyt_danh_muc_dong (dong_id) ON DELETE CASCADE,
    hoat_chat_id text NOT NULL REFERENCES tri_thuc.tra_cuu_hoat_chat (hoat_chat_id),
    ten text,
    cach_khop text NOT NULL,
    do_tin_cay_anh_xa text NOT NULL DEFAULT 'tu_dong' CHECK (
        do_tin_cay_anh_xa IN ('tu_dong', 'chac_chan', 'can_duyet')
    ),
    thu_tu integer NOT NULL DEFAULT 1 CHECK (thu_tu >= 1),
    PRIMARY KEY (dong_id, hoat_chat_id)
);

CREATE TABLE IF NOT EXISTS tri_thuc.bhyt_tieu_chi (
    tieu_chi_id text PRIMARY KEY,
    dong_id text NOT NULL REFERENCES tri_thuc.bhyt_danh_muc_dong (dong_id) ON DELETE CASCADE,
    loai text NOT NULL CHECK (
        loai IN (
            'chan_doan',
            'muc_do_benh',
            'xet_nghiem_nguong',
            'tinh_trang_lam_sang',
            'dau_an_sinh_hoc',
            'bac_dieu_tri',
            'noi_ngoai_tru',
            'doi_tuong_nguoi_benh',
            'chi_dinh_nhieu_nguon',
            'noi_dung_hoac_chuyen_khoa',
            'ty_le',
            'hoi_chan',
            'khong_dieu_kien',
            'khong_may_kiem_duoc'
        )
    ),
    mo_ta text NOT NULL,
    doan_nguyen_van text NOT NULL,
    tham_so jsonb NOT NULL DEFAULT '{}'::jsonb CHECK (jsonb_typeof(tham_so) = 'object'),
    may_kiem_duoc boolean NOT NULL DEFAULT false,
    nguon_bang_chung text CHECK (
        nguon_bang_chung IS NULL
        OR nguon_bang_chung IN (
            'xet_nghiem',
            'chan_doan',
            'phieu_hoi_chan',
            'y_lenh',
            'van_ban_tu_do',
            'cau_hinh_co_so'
        )
    ),
    trang_thai text NOT NULL DEFAULT 'cho_duoc_si_duyet' CHECK (
        trang_thai IN ('cho_duoc_si_duyet', 'da_duyet', 'tu_choi')
    ),
    nguoi_duyet text,
    phien_ban text,
    nguon_tep text,
    nap_luc timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS tri_thuc.bhyt_quy_dinh_chung (
    ma text PRIMARY KEY,
    thu_tu integer NOT NULL DEFAULT 1 CHECK (thu_tu >= 1),
    noi_dung text NOT NULL,
    can_cu text NOT NULL,
    ap_dung text NOT NULL CHECK (ap_dung IN ('luu_y', 'kiem_duoc')),
    van_ban_id text REFERENCES tri_thuc.bhyt_van_ban (van_ban_id),
    trang_thai text NOT NULL DEFAULT 'cho_duoc_si_duyet' CHECK (
        trang_thai IN ('cho_duoc_si_duyet', 'da_duyet', 'tu_choi')
    ),
    nguoi_duyet text,
    phien_ban text,
    nguon_tep text,
    nap_luc timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS bhyt_danh_muc_dong_van_ban_idx
    ON tri_thuc.bhyt_danh_muc_dong (van_ban_id, phu_luc, stt, thu_tu_dong);
CREATE INDEX IF NOT EXISTS bhyt_danh_muc_hoat_chat_hc_idx
    ON tri_thuc.bhyt_danh_muc_hoat_chat (hoat_chat_id);
CREATE INDEX IF NOT EXISTS bhyt_tieu_chi_dong_idx
    ON tri_thuc.bhyt_tieu_chi (dong_id);

REVOKE ALL ON
    tri_thuc.bhyt_van_ban,
    tri_thuc.bhyt_danh_muc_dong,
    tri_thuc.bhyt_danh_muc_hoat_chat,
    tri_thuc.bhyt_tieu_chi,
    tri_thuc.bhyt_quy_dinh_chung
FROM PUBLIC;

DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') THEN
        EXECUTE 'REVOKE ALL ON tri_thuc.bhyt_van_ban, tri_thuc.bhyt_danh_muc_dong, tri_thuc.bhyt_danh_muc_hoat_chat, tri_thuc.bhyt_tieu_chi, tri_thuc.bhyt_quy_dinh_chung FROM anon';
    END IF;
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN
        EXECUTE 'REVOKE ALL ON tri_thuc.bhyt_van_ban, tri_thuc.bhyt_danh_muc_dong, tri_thuc.bhyt_danh_muc_hoat_chat, tri_thuc.bhyt_tieu_chi, tri_thuc.bhyt_quy_dinh_chung FROM authenticated';
    END IF;
END
$$;

ALTER TABLE tri_thuc.bhyt_van_ban ENABLE ROW LEVEL SECURITY;
ALTER TABLE tri_thuc.bhyt_danh_muc_dong ENABLE ROW LEVEL SECURITY;
ALTER TABLE tri_thuc.bhyt_danh_muc_hoat_chat ENABLE ROW LEVEL SECURITY;
ALTER TABLE tri_thuc.bhyt_tieu_chi ENABLE ROW LEVEL SECURITY;
ALTER TABLE tri_thuc.bhyt_quy_dinh_chung ENABLE ROW LEVEL SECURITY;
