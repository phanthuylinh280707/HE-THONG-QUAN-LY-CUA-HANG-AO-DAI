-- Tạo database (tùy chọn chạy nếu chưa có)
IF DB_ID(N'QuanLyCuaHangAoDai') IS NULL
BEGIN
    CREATE DATABASE QuanLyCuaHangAoDai;
END
GO

USE QuanLyCuaHangAoDai;
GO

-- =============================================
-- A. NHÓM QUẢN LÝ TÀI KHOẢN VÀ PHÂN QUYỀN
-- =============================================

-- 1. NHAN_VIEN
CREATE TABLE NHAN_VIEN (
    MaNV        VARCHAR(20)   NOT NULL,
    HoTen       NVARCHAR(100) NOT NULL,
    NgaySinh    DATE          NULL,
    GioiTinh    NVARCHAR(10)  NULL,
    SoDienThoai VARCHAR(15)   NULL,
    DiaChi      NVARCHAR(255) NULL,
    Email       VARCHAR(100)  NULL,
    NgayVaoLam  DATE          NOT NULL DEFAULT CAST(GETDATE() AS DATE),
    TrangThai   NVARCHAR(30)  NOT NULL DEFAULT N'Đang làm việc',
    CONSTRAINT PK_NHAN_VIEN PRIMARY KEY (MaNV),
    CONSTRAINT UQ_NHAN_VIEN_Email UNIQUE (Email),
    CONSTRAINT UQ_NHAN_VIEN_SDT UNIQUE (SoDienThoai),
    CONSTRAINT CK_NHAN_VIEN_GioiTinh CHECK (GioiTinh IN (N'Nam', N'Nữ', N'Khác') OR GioiTinh IS NULL)
);
GO

-- 2. VAI_TRO
CREATE TABLE VAI_TRO (
    MaVaiTro  VARCHAR(20)   NOT NULL,
    TenVaiTro NVARCHAR(100) NOT NULL,
    MoTa      NVARCHAR(255) NULL,
    CONSTRAINT PK_VAI_TRO PRIMARY KEY (MaVaiTro),
    CONSTRAINT UQ_VAI_TRO_TenVaiTro UNIQUE (TenVaiTro)
);
GO

-- 3. TAI_KHOAN (Nhân viên - quan hệ 1-1 với NHAN_VIEN, 1-N với VAI_TRO)
CREATE TABLE TAI_KHOAN (
    MaTK        VARCHAR(20)   NOT NULL,
    TenDangNhap VARCHAR(50)   NOT NULL,
    MatKhau     VARCHAR(255)  NOT NULL,
    MaNV        VARCHAR(20)   NOT NULL,
    MaVaiTro    VARCHAR(20)   NOT NULL,
    TrangThai   NVARCHAR(30)  NOT NULL DEFAULT N'Hoạt động',
    CONSTRAINT PK_TAI_KHOAN PRIMARY KEY (MaTK),
    CONSTRAINT UQ_TAI_KHOAN_TenDangNhap UNIQUE (TenDangNhap),
    CONSTRAINT UQ_TAI_KHOAN_MaNV UNIQUE (MaNV),
    CONSTRAINT FK_TAI_KHOAN_NHAN_VIEN FOREIGN KEY (MaNV) REFERENCES NHAN_VIEN(MaNV),
    CONSTRAINT FK_TAI_KHOAN_VAI_TRO FOREIGN KEY (MaVaiTro) REFERENCES VAI_TRO(MaVaiTro)
);
GO

-- =============================================
-- B. NHÓM QUẢN LÝ SẢN PHẨM ÁO DÀI
-- =============================================

-- 4. LOAI_SAN_PHAM
CREATE TABLE LOAI_SAN_PHAM (
    MaLoai  VARCHAR(20)   NOT NULL,
    TenLoai NVARCHAR(100) NOT NULL,
    MoTa    NVARCHAR(255) NULL,
    CONSTRAINT PK_LOAI_SAN_PHAM PRIMARY KEY (MaLoai),
    CONSTRAINT UQ_LOAI_SAN_PHAM_TenLoai UNIQUE (TenLoai)
);
GO

-- 5. SAN_PHAM
CREATE TABLE SAN_PHAM (
    MaSP       VARCHAR(20)    NOT NULL,
    TenSP      NVARCHAR(150)  NOT NULL,
    MaLoai     VARCHAR(20)    NOT NULL,
    ChatLieu   NVARCHAR(100)  NULL,
    MoTa       NVARCHAR(MAX)  NULL,
    GiaBan     DECIMAL(18, 2) NOT NULL,
    HinhAnh    NVARCHAR(255)  NULL,
    TrangThai  NVARCHAR(30)   NOT NULL DEFAULT N'Đang kinh doanh',
    CONSTRAINT PK_SAN_PHAM PRIMARY KEY (MaSP),
    CONSTRAINT FK_SAN_PHAM_LOAI_SAN_PHAM FOREIGN KEY (MaLoai) REFERENCES LOAI_SAN_PHAM(MaLoai),
    CONSTRAINT CK_SAN_PHAM_GiaBan CHECK (GiaBan > 0),
    CONSTRAINT CK_SAN_PHAM_TrangThai CHECK (TrangThai IN (N'Đang kinh doanh', N'Ngừng kinh doanh'))
);
GO

-- 6. CHI_TIET_SAN_PHAM
CREATE TABLE CHI_TIET_SAN_PHAM (
    MaChiTietSP      VARCHAR(20)  NOT NULL,
    MaSP             VARCHAR(20)  NOT NULL,
    KichCo           VARCHAR(20)  NOT NULL,
    MauSac           NVARCHAR(50) NOT NULL,
    SoLuongTon       INT          NOT NULL DEFAULT 0,
    SoLuongToiThieu  INT          NOT NULL DEFAULT 5,
    MaVach           VARCHAR(50)  NULL,
    CONSTRAINT PK_CHI_TIET_SAN_PHAM PRIMARY KEY (MaChiTietSP),
    CONSTRAINT FK_CTSP_SAN_PHAM FOREIGN KEY (MaSP) REFERENCES SAN_PHAM(MaSP),
    CONSTRAINT UQ_CTSP_MaVach UNIQUE (MaVach),
    CONSTRAINT UQ_CTSP_BienThe UNIQUE (MaSP, KichCo, MauSac),
    CONSTRAINT CK_CTSP_SoLuongTon CHECK (SoLuongTon >= 0),
    CONSTRAINT CK_CTSP_SoLuongToiThieu CHECK (SoLuongToiThieu >= 0)
);
GO

-- =============================================
-- C. NHÓM QUẢN LÝ KHO HÀNG
-- =============================================

-- 7. NHA_CUNG_CAP
CREATE TABLE NHA_CUNG_CAP (
    MaNCC       VARCHAR(20)   NOT NULL,
    TenNCC      NVARCHAR(150) NOT NULL,
    SoDienThoai VARCHAR(15)   NULL,
    DiaChi      NVARCHAR(255) NULL,
    Email       VARCHAR(100)  NULL,
    CONSTRAINT PK_NHA_CUNG_CAP PRIMARY KEY (MaNCC)
);
GO

-- 8. PHIEU_NHAP
CREATE TABLE PHIEU_NHAP (
    MaPhieuNhap VARCHAR(20)    NOT NULL,
    MaNCC       VARCHAR(20)    NOT NULL,
    MaNV        VARCHAR(20)    NOT NULL,
    NgayNhap    DATETIME2      NOT NULL DEFAULT SYSDATETIME(),
    TongTien    DECIMAL(18, 2) NOT NULL DEFAULT 0,
    GhiChu      NVARCHAR(255)  NULL,
    CONSTRAINT PK_PHIEU_NHAP PRIMARY KEY (MaPhieuNhap),
    CONSTRAINT FK_PHIEU_NHAP_NHA_CUNG_CAP FOREIGN KEY (MaNCC) REFERENCES NHA_CUNG_CAP(MaNCC),
    CONSTRAINT FK_PHIEU_NHAP_NHAN_VIEN FOREIGN KEY (MaNV) REFERENCES NHAN_VIEN(MaNV),
    CONSTRAINT CK_PHIEU_NHAP_TongTien CHECK (TongTien >= 0)
);
GO

-- 9. CHI_TIET_PHIEU_NHAP
CREATE TABLE CHI_TIET_PHIEU_NHAP (
    MaPhieuNhap VARCHAR(20)    NOT NULL,
    MaChiTietSP VARCHAR(20)    NOT NULL,
    SoLuongNhap INT            NOT NULL,
    DonGiaNhap  DECIMAL(18, 2) NOT NULL,
    ThanhTien   DECIMAL(18, 2) NOT NULL,
    CONSTRAINT PK_CHI_TIET_PHIEU_NHAP PRIMARY KEY (MaPhieuNhap, MaChiTietSP),
    CONSTRAINT FK_CTPN_PHIEU_NHAP FOREIGN KEY (MaPhieuNhap) REFERENCES PHIEU_NHAP(MaPhieuNhap),
    CONSTRAINT FK_CTPN_CHI_TIET_SAN_PHAM FOREIGN KEY (MaChiTietSP) REFERENCES CHI_TIET_SAN_PHAM(MaChiTietSP),
    CONSTRAINT CK_CTPN_SoLuongNhap CHECK (SoLuongNhap > 0),
    CONSTRAINT CK_CTPN_DonGiaNhap CHECK (DonGiaNhap >= 0),
    CONSTRAINT CK_CTPN_ThanhTien CHECK (ThanhTien >= 0)
);
GO

-- =============================================
-- D. NHÓM QUẢN LÝ KHÁCH HÀNG
-- =============================================

-- 10. KHACH_HANG
CREATE TABLE KHACH_HANG (
    MaKH        VARCHAR(20)   NOT NULL,
    HoTen       NVARCHAR(100) NOT NULL,
    SoDienThoai VARCHAR(15)   NULL,
    Email       VARCHAR(100)  NULL,
    DiaChi      NVARCHAR(255) NULL,
    NgayTao     DATETIME2     NOT NULL DEFAULT SYSDATETIME(),
    CONSTRAINT PK_KHACH_HANG PRIMARY KEY (MaKH)
);
GO

-- 11. TAI_KHOAN_KHACH_HANG (quan hệ 1-1 với KHACH_HANG)
CREATE TABLE TAI_KHOAN_KHACH_HANG (
    MaTKKH      VARCHAR(20)  NOT NULL,
    MaKH        VARCHAR(20)  NOT NULL,
    TenDangNhap VARCHAR(50)  NOT NULL,
    MatKhau     VARCHAR(255) NOT NULL,
    NgayDangKy  DATETIME2    NOT NULL DEFAULT SYSDATETIME(),
    TrangThai   NVARCHAR(30) NOT NULL DEFAULT N'Hoạt động',
    CONSTRAINT PK_TAI_KHOAN_KHACH_HANG PRIMARY KEY (MaTKKH),
    CONSTRAINT UQ_TKKH_TenDangNhap UNIQUE (TenDangNhap),
    CONSTRAINT UQ_TKKH_MaKH UNIQUE (MaKH),
    CONSTRAINT FK_TKKH_KHACH_HANG FOREIGN KEY (MaKH) REFERENCES KHACH_HANG(MaKH)
);
GO

-- =============================================
-- E. NHÓM QUẢN LÝ GIỎ HÀNG
-- =============================================

-- 12. GIO_HANG
CREATE TABLE GIO_HANG (
    MaGioHang VARCHAR(20)  NOT NULL,
    MaKH      VARCHAR(20)  NOT NULL,
    NgayTao   DATETIME2    NOT NULL DEFAULT SYSDATETIME(),
    TrangThai NVARCHAR(30) NOT NULL DEFAULT N'Đang hoạt động',
    CONSTRAINT PK_GIO_HANG PRIMARY KEY (MaGioHang),
    CONSTRAINT FK_GIO_HANG_KHACH_HANG FOREIGN KEY (MaKH) REFERENCES KHACH_HANG(MaKH)
);
GO

-- 13. CHI_TIET_GIO_HANG
CREATE TABLE CHI_TIET_GIO_HANG (
    MaGioHang   VARCHAR(20)    NOT NULL,
    MaChiTietSP VARCHAR(20)    NOT NULL,
    SoLuong     INT            NOT NULL,
    DonGia      DECIMAL(18, 2) NOT NULL,
    CONSTRAINT PK_CHI_TIET_GIO_HANG PRIMARY KEY (MaGioHang, MaChiTietSP),
    CONSTRAINT FK_CTGH_GIO_HANG FOREIGN KEY (MaGioHang) REFERENCES GIO_HANG(MaGioHang),
    CONSTRAINT FK_CTGH_CHI_TIET_SAN_PHAM FOREIGN KEY (MaChiTietSP) REFERENCES CHI_TIET_SAN_PHAM(MaChiTietSP),
    CONSTRAINT CK_CTGH_SoLuong CHECK (SoLuong > 0),
    CONSTRAINT CK_CTGH_DonGia CHECK (DonGia >= 0)
);
GO

-- =============================================
-- F. NHÓM QUẢN LÝ ĐƠN HÀNG VÀ BÁN HÀNG
-- =============================================

-- 14. DON_HANG
CREATE TABLE DON_HANG (
    MaDonHang       VARCHAR(20)    NOT NULL,
    MaKH            VARCHAR(20)    NOT NULL,
    MaNV            VARCHAR(20)    NULL, -- NULL nếu khách tự đặt trực tuyến
    NgayDat         DATETIME2      NOT NULL DEFAULT SYSDATETIME(),
    DiaChiGiaoHang  NVARCHAR(255)  NOT NULL,
    SoDienThoaiNhan VARCHAR(15)    NOT NULL,
    TongTien        DECIMAL(18, 2) NOT NULL DEFAULT 0,
    GiamGia         DECIMAL(18, 2) NOT NULL DEFAULT 0,
    ThanhToan       DECIMAL(18, 2) NOT NULL DEFAULT 0,
    TrangThai       NVARCHAR(30)   NOT NULL DEFAULT N'Chờ xác nhận',
    GhiChu          NVARCHAR(255)  NULL,
    CONSTRAINT PK_DON_HANG PRIMARY KEY (MaDonHang),
    CONSTRAINT FK_DON_HANG_KHACH_HANG FOREIGN KEY (MaKH) REFERENCES KHACH_HANG(MaKH),
    CONSTRAINT FK_DON_HANG_NHAN_VIEN FOREIGN KEY (MaNV) REFERENCES NHAN_VIEN(MaNV),
    CONSTRAINT CK_DON_HANG_TongTien CHECK (TongTien >= 0),
    CONSTRAINT CK_DON_HANG_GiamGia CHECK (GiamGia >= 0),
    CONSTRAINT CK_DON_HANG_ThanhToan CHECK (ThanhToan >= 0),
    CONSTRAINT CK_DON_HANG_TrangThai CHECK (
        TrangThai IN (
            N'Chờ xác nhận',
            N'Đã xác nhận',
            N'Đang chuẩn bị hàng',
            N'Đang giao hàng',
            N'Hoàn thành',
            N'Đã hủy'
        )
    )
);
GO

-- 15. CHI_TIET_DON_HANG
CREATE TABLE CHI_TIET_DON_HANG (
    MaDonHang   VARCHAR(20)    NOT NULL,
    MaChiTietSP VARCHAR(20)    NOT NULL,
    SoLuong     INT            NOT NULL,
    DonGia      DECIMAL(18, 2) NOT NULL,
    GiamGia     DECIMAL(18, 2) NOT NULL DEFAULT 0,
    ThanhTien   DECIMAL(18, 2) NOT NULL,
    CONSTRAINT PK_CHI_TIET_DON_HANG PRIMARY KEY (MaDonHang, MaChiTietSP),
    CONSTRAINT FK_CTDH_DON_HANG FOREIGN KEY (MaDonHang) REFERENCES DON_HANG(MaDonHang),
    CONSTRAINT FK_CTDH_CHI_TIET_SAN_PHAM FOREIGN KEY (MaChiTietSP) REFERENCES CHI_TIET_SAN_PHAM(MaChiTietSP),
    CONSTRAINT CK_CTDH_SoLuong CHECK (SoLuong > 0),
    CONSTRAINT CK_CTDH_DonGia CHECK (DonGia >= 0),
    CONSTRAINT CK_CTDH_GiamGia CHECK (GiamGia >= 0),
    CONSTRAINT CK_CTDH_ThanhTien CHECK (ThanhTien >= 0)
);
GO

-- 16. LICH_SU_TRANG_THAI
CREATE TABLE LICH_SU_TRANG_THAI (
    MaLichSu        VARCHAR(20)   NOT NULL,
    MaDonHang       VARCHAR(20)   NOT NULL,
    MaNV            VARCHAR(20)   NULL, -- NULL nếu hệ thống tự động cập nhật
    TrangThaiCu     NVARCHAR(30)  NULL,
    TrangThaiMoi    NVARCHAR(30)  NOT NULL,
    ThoiGianCapNhat DATETIME2     NOT NULL DEFAULT SYSDATETIME(),
    GhiChu          NVARCHAR(255) NULL,
    CONSTRAINT PK_LICH_SU_TRANG_THAI PRIMARY KEY (MaLichSu),
    CONSTRAINT FK_LSTT_DON_HANG FOREIGN KEY (MaDonHang) REFERENCES DON_HANG(MaDonHang),
    CONSTRAINT FK_LSTT_NHAN_VIEN FOREIGN KEY (MaNV) REFERENCES NHAN_VIEN(MaNV)
);
GO

-- =============================================
-- G. NHÓM QUẢN LÝ THANH TOÁN
-- =============================================

-- 17. THANH_TOAN
CREATE TABLE THANH_TOAN (
    MaThanhToan   VARCHAR(20)    NOT NULL,
    MaDonHang     VARCHAR(20)    NOT NULL,
    PhuongThuc    NVARCHAR(100)  NOT NULL,
    SoTien        DECIMAL(18, 2) NOT NULL,
    NgayThanhToan DATETIME2      NOT NULL DEFAULT SYSDATETIME(),
    TrangThai     NVARCHAR(30)   NOT NULL DEFAULT N'Chưa thanh toán',
    MaGiaoDich    VARCHAR(100)   NULL,
    CONSTRAINT PK_THANH_TOAN PRIMARY KEY (MaThanhToan),
    CONSTRAINT FK_THANH_TOAN_DON_HANG FOREIGN KEY (MaDonHang) REFERENCES DON_HANG(MaDonHang),
    CONSTRAINT CK_THANH_TOAN_SoTien CHECK (SoTien >= 0),
    CONSTRAINT CK_THANH_TOAN_TrangThai CHECK (
        TrangThai IN (N'Chưa thanh toán', N'Đã thanh toán', N'Thất bại', N'Hoàn tiền')
    )
);
GO

-- =============================================
-- CHỈ MỤC HỖ TRỢ TRUY VẤN & THỐNG KÊ
-- =============================================
CREATE INDEX IX_SAN_PHAM_TenSP ON SAN_PHAM(TenSP);
CREATE INDEX IX_SAN_PHAM_MaLoai ON SAN_PHAM(MaLoai);
CREATE INDEX IX_DON_HANG_MaKH ON DON_HANG(MaKH);
CREATE INDEX IX_DON_HANG_NgayDat_TrangThai ON DON_HANG(NgayDat, TrangThai);
CREATE INDEX IX_LICH_SU_TRANG_THAI_MaDonHang ON LICH_SU_TRANG_THAI(MaDonHang, ThoiGianCapNhat);
CREATE INDEX IX_THANH_TOAN_MaDonHang ON THANH_TOAN(MaDonHang);
GO