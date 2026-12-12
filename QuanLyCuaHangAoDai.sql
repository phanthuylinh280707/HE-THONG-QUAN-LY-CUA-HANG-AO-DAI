/*
    HE THONG QUAN LY CUA HANG AO DAI
    SQL Server - tao database va 17 bang theo tai lieu thiet ke
    Chay file nay trong SSMS bang nut Execute (F5).
*/

IF DB_ID(N'QuanLyCuaHangAoDai') IS NULL
BEGIN
    CREATE DATABASE QuanLyCuaHangAoDai;
END
GO

USE QuanLyCuaHangAoDai;
GO

/* Xoa cac bang cu theo thu tu phu thuoc neu muon chay lai script.
   Mac dinh KHONG tu dong xoa bang/dulieu cu. */

/* 1. NHAN_VIEN */
IF OBJECT_ID(N'dbo.NHAN_VIEN', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.NHAN_VIEN (
        MaNV          VARCHAR(20)    NOT NULL,
        HoTen         NVARCHAR(100) NOT NULL,
        NgaySinh      DATE          NULL,
        GioiTinh      NVARCHAR(10)  NULL,
        SoDienThoai   VARCHAR(15)   NULL,
        DiaChi        NVARCHAR(255) NULL,
        Email         VARCHAR(100)  NULL,
        NgayVaoLam    DATE          NULL,
        TrangThai     NVARCHAR(30)  NOT NULL CONSTRAINT DF_NHAN_VIEN_TrangThai DEFAULT N'Dang lam',
        CONSTRAINT PK_NHAN_VIEN PRIMARY KEY (MaNV)
    );
END
GO

/* 2. VAI_TRO */
IF OBJECT_ID(N'dbo.VAI_TRO', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.VAI_TRO (
        MaVaiTro   VARCHAR(20)    NOT NULL,
        TenVaiTro  NVARCHAR(100) NOT NULL,
        MoTa       NVARCHAR(255) NULL,
        CONSTRAINT PK_VAI_TRO PRIMARY KEY (MaVaiTro),
        CONSTRAINT UQ_VAI_TRO_TenVaiTro UNIQUE (TenVaiTro)
    );
END
GO

/* 3. TAI_KHOAN: moi nhan vien toi da mot tai khoan */
IF OBJECT_ID(N'dbo.TAI_KHOAN', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.TAI_KHOAN (
        MaTK          VARCHAR(20)    NOT NULL,
        TenDangNhap   VARCHAR(50)    NOT NULL,
        MatKhau       VARCHAR(255)   NOT NULL,
        MaNV          VARCHAR(20)    NOT NULL,
        MaVaiTro      VARCHAR(20)    NOT NULL,
        TrangThai     NVARCHAR(30)  NOT NULL CONSTRAINT DF_TAI_KHOAN_TrangThai DEFAULT N'Hoat dong',
        CONSTRAINT PK_TAI_KHOAN PRIMARY KEY (MaTK),
        CONSTRAINT UQ_TAI_KHOAN_TenDangNhap UNIQUE (TenDangNhap),
        CONSTRAINT UQ_TAI_KHOAN_MaNV UNIQUE (MaNV),
        CONSTRAINT FK_TAI_KHOAN_NHAN_VIEN FOREIGN KEY (MaNV) REFERENCES dbo.NHAN_VIEN(MaNV),
        CONSTRAINT FK_TAI_KHOAN_VAI_TRO FOREIGN KEY (MaVaiTro) REFERENCES dbo.VAI_TRO(MaVaiTro)
    );
END
GO

/* 4. LOAI_SAN_PHAM */
IF OBJECT_ID(N'dbo.LOAI_SAN_PHAM', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.LOAI_SAN_PHAM (
        MaLoai   VARCHAR(20)    NOT NULL,
        TenLoai  NVARCHAR(100) NOT NULL,
        MoTa     NVARCHAR(255) NULL,
        CONSTRAINT PK_LOAI_SAN_PHAM PRIMARY KEY (MaLoai),
        CONSTRAINT UQ_LOAI_SAN_PHAM_TenLoai UNIQUE (TenLoai)
    );
END
GO

/* 5. SAN_PHAM */
IF OBJECT_ID(N'dbo.SAN_PHAM', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.SAN_PHAM (
        MaSP       VARCHAR(20)     NOT NULL,
        TenSP      NVARCHAR(150)  NOT NULL,
        MaLoai     VARCHAR(20)     NOT NULL,
        ChatLieu   NVARCHAR(100)  NULL,
        MoTa       NVARCHAR(1000) NULL,
        GiaBan     DECIMAL(18,2)  NOT NULL,
        HinhAnh    NVARCHAR(500)  NULL,
        TrangThai  NVARCHAR(30)   NOT NULL CONSTRAINT DF_SAN_PHAM_TrangThai DEFAULT N'Dang kinh doanh',
        CONSTRAINT PK_SAN_PHAM PRIMARY KEY (MaSP),
        CONSTRAINT CK_SAN_PHAM_GiaBan CHECK (GiaBan > 0),
        CONSTRAINT FK_SAN_PHAM_LOAI_SAN_PHAM FOREIGN KEY (MaLoai) REFERENCES dbo.LOAI_SAN_PHAM(MaLoai)
    );
END
GO

/* 6. CHI_TIET_SAN_PHAM */
IF OBJECT_ID(N'dbo.CHI_TIET_SAN_PHAM', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.CHI_TIET_SAN_PHAM (
        MaChiTietSP     VARCHAR(20)   NOT NULL,
        MaSP            VARCHAR(20)   NOT NULL,
        KichCo          NVARCHAR(20)  NOT NULL,
        MauSac          NVARCHAR(50)  NOT NULL,
        SoLuongTon      INT           NOT NULL CONSTRAINT DF_CTSP_SoLuongTon DEFAULT 0,
        SoLuongToiThieu INT           NOT NULL CONSTRAINT DF_CTSP_SoLuongToiThieu DEFAULT 0,
        MaVach          VARCHAR(50)   NULL,
        CONSTRAINT PK_CHI_TIET_SAN_PHAM PRIMARY KEY (MaChiTietSP),
        CONSTRAINT CK_CTSP_SoLuongTon CHECK (SoLuongTon >= 0),
        CONSTRAINT CK_CTSP_SoLuongToiThieu CHECK (SoLuongToiThieu >= 0),
        CONSTRAINT FK_CTSP_SAN_PHAM FOREIGN KEY (MaSP) REFERENCES dbo.SAN_PHAM(MaSP),
        CONSTRAINT UQ_CTSP_MaVach UNIQUE (MaVach)
    );
END
GO

/* 7. NHA_CUNG_CAP */
IF OBJECT_ID(N'dbo.NHA_CUNG_CAP', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.NHA_CUNG_CAP (
        MaNCC        VARCHAR(20)    NOT NULL,
        TenNCC       NVARCHAR(150) NOT NULL,
        SoDienThoai  VARCHAR(15)   NULL,
        DiaChi       NVARCHAR(255) NULL,
        Email        VARCHAR(100)  NULL,
        CONSTRAINT PK_NHA_CUNG_CAP PRIMARY KEY (MaNCC)
    );
END
GO

/* 8. PHIEU_NHAP */
IF OBJECT_ID(N'dbo.PHIEU_NHAP', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.PHIEU_NHAP (
        MaPhieuNhap  VARCHAR(20)    NOT NULL,
        MaNCC        VARCHAR(20)    NOT NULL,
        MaNV         VARCHAR(20)    NOT NULL,
        NgayNhap     DATETIME2      NOT NULL CONSTRAINT DF_PHIEU_NHAP_NgayNhap DEFAULT SYSDATETIME(),
        TongTien     DECIMAL(18,2)  NOT NULL CONSTRAINT DF_PHIEU_NHAP_TongTien DEFAULT 0,
        GhiChu       NVARCHAR(500)  NULL,
        CONSTRAINT PK_PHIEU_NHAP PRIMARY KEY (MaPhieuNhap),
        CONSTRAINT CK_PHIEU_NHAP_TongTien CHECK (TongTien >= 0),
        CONSTRAINT FK_PHIEU_NHAP_NCC FOREIGN KEY (MaNCC) REFERENCES dbo.NHA_CUNG_CAP(MaNCC),
        CONSTRAINT FK_PHIEU_NHAP_NHAN_VIEN FOREIGN KEY (MaNV) REFERENCES dbo.NHAN_VIEN(MaNV)
    );
END
GO

/* 9. CHI_TIET_PHIEU_NHAP */
IF OBJECT_ID(N'dbo.CHI_TIET_PHIEU_NHAP', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.CHI_TIET_PHIEU_NHAP (
        MaPhieuNhap  VARCHAR(20)   NOT NULL,
        MaChiTietSP  VARCHAR(20)   NOT NULL,
        SoLuongNhap  INT           NOT NULL,
        DonGiaNhap   DECIMAL(18,2) NOT NULL,
        ThanhTien    DECIMAL(18,2) NOT NULL,
        CONSTRAINT PK_CHI_TIET_PHIEU_NHAP PRIMARY KEY (MaPhieuNhap, MaChiTietSP),
        CONSTRAINT CK_CTPN_SoLuong CHECK (SoLuongNhap > 0),
        CONSTRAINT CK_CTPN_DonGia CHECK (DonGiaNhap >= 0),
        CONSTRAINT CK_CTPN_ThanhTien CHECK (ThanhTien >= 0),
        CONSTRAINT FK_CTPN_PHIEU_NHAP FOREIGN KEY (MaPhieuNhap) REFERENCES dbo.PHIEU_NHAP(MaPhieuNhap),
        CONSTRAINT FK_CTPN_CTSP FOREIGN KEY (MaChiTietSP) REFERENCES dbo.CHI_TIET_SAN_PHAM(MaChiTietSP)
    );
END
GO

/* 10. KHACH_HANG */
IF OBJECT_ID(N'dbo.KHACH_HANG', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.KHACH_HANG (
        MaKH          VARCHAR(20)    NOT NULL,
        HoTen         NVARCHAR(100) NOT NULL,
        SoDienThoai   VARCHAR(15)   NULL,
        Email         VARCHAR(100)  NULL,
        DiaChi        NVARCHAR(255) NULL,
        NgayTao       DATETIME2     NOT NULL CONSTRAINT DF_KHACH_HANG_NgayTao DEFAULT SYSDATETIME(),
        CONSTRAINT PK_KHACH_HANG PRIMARY KEY (MaKH)
    );
END
GO

/* 11. TAI_KHOAN_KHACH_HANG: moi khach hang toi da mot tai khoan */
IF OBJECT_ID(N'dbo.TAI_KHOAN_KHACH_HANG', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.TAI_KHOAN_KHACH_HANG (
        MaTKKH        VARCHAR(20)   NOT NULL,
        MaKH          VARCHAR(20)   NOT NULL,
        TenDangNhap   VARCHAR(50)   NOT NULL,
        MatKhau       VARCHAR(255)  NOT NULL,
        NgayDangKy    DATETIME2     NOT NULL CONSTRAINT DF_TKKH_NgayDangKy DEFAULT SYSDATETIME(),
        TrangThai     NVARCHAR(30) NOT NULL CONSTRAINT DF_TKKH_TrangThai DEFAULT N'Hoat dong',
        CONSTRAINT PK_TAI_KHOAN_KHACH_HANG PRIMARY KEY (MaTKKH),
        CONSTRAINT UQ_TKKH_MaKH UNIQUE (MaKH),
        CONSTRAINT UQ_TKKH_TenDangNhap UNIQUE (TenDangNhap),
        CONSTRAINT FK_TKKH_KHACH_HANG FOREIGN KEY (MaKH) REFERENCES dbo.KHACH_HANG(MaKH)
    );
END
GO

/* 12. GIO_HANG */
IF OBJECT_ID(N'dbo.GIO_HANG', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.GIO_HANG (
        MaGioHang  VARCHAR(20)   NOT NULL,
        MaKH       VARCHAR(20)   NOT NULL,
        NgayTao    DATETIME2     NOT NULL CONSTRAINT DF_GIO_HANG_NgayTao DEFAULT SYSDATETIME(),
        TrangThai  NVARCHAR(30) NOT NULL CONSTRAINT DF_GIO_HANG_TrangThai DEFAULT N'Dang hoat dong',
        CONSTRAINT PK_GIO_HANG PRIMARY KEY (MaGioHang),
        CONSTRAINT FK_GIO_HANG_KHACH_HANG FOREIGN KEY (MaKH) REFERENCES dbo.KHACH_HANG(MaKH)
    );
END
GO

/* 13. CHI_TIET_GIO_HANG */
IF OBJECT_ID(N'dbo.CHI_TIET_GIO_HANG', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.CHI_TIET_GIO_HANG (
        MaGioHang     VARCHAR(20)   NOT NULL,
        MaChiTietSP   VARCHAR(20)   NOT NULL,
        SoLuong       INT           NOT NULL,
        DonGia        DECIMAL(18,2) NOT NULL,
        CONSTRAINT PK_CHI_TIET_GIO_HANG PRIMARY KEY (MaGioHang, MaChiTietSP),
        CONSTRAINT CK_CTGH_SoLuong CHECK (SoLuong > 0),
        CONSTRAINT CK_CTGH_DonGia CHECK (DonGia >= 0),
        CONSTRAINT FK_CTGH_GIO_HANG FOREIGN KEY (MaGioHang) REFERENCES dbo.GIO_HANG(MaGioHang),
        CONSTRAINT FK_CTGH_CTSP FOREIGN KEY (MaChiTietSP) REFERENCES dbo.CHI_TIET_SAN_PHAM(MaChiTietSP)
    );
END
GO

/* 14. DON_HANG */
IF OBJECT_ID(N'dbo.DON_HANG', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.DON_HANG (
        MaDonHang       VARCHAR(20)    NOT NULL,
        MaKH            VARCHAR(20)    NOT NULL,
        MaNV            VARCHAR(20)    NULL,
        NgayDat         DATETIME2      NOT NULL CONSTRAINT DF_DON_HANG_NgayDat DEFAULT SYSDATETIME(),
        DiaChiGiaoHang  NVARCHAR(255)  NOT NULL,
        SoDienThoaiNhan VARCHAR(15)    NOT NULL,
        TongTien        DECIMAL(18,2)  NOT NULL CONSTRAINT DF_DON_HANG_TongTien DEFAULT 0,
        GiamGia         DECIMAL(18,2)  NOT NULL CONSTRAINT DF_DON_HANG_GiamGia DEFAULT 0,
        ThanhToan       DECIMAL(18,2)  NOT NULL CONSTRAINT DF_DON_HANG_ThanhToan DEFAULT 0,
        TrangThai       NVARCHAR(40)   NOT NULL CONSTRAINT DF_DON_HANG_TrangThai DEFAULT N'Chờ xác nhận',
        GhiChu          NVARCHAR(500)  NULL,
        CONSTRAINT PK_DON_HANG PRIMARY KEY (MaDonHang),
        CONSTRAINT CK_DON_HANG_Tien CHECK (TongTien >= 0 AND GiamGia >= 0 AND ThanhToan >= 0),
        CONSTRAINT FK_DON_HANG_KHACH_HANG FOREIGN KEY (MaKH) REFERENCES dbo.KHACH_HANG(MaKH),
        CONSTRAINT FK_DON_HANG_NHAN_VIEN FOREIGN KEY (MaNV) REFERENCES dbo.NHAN_VIEN(MaNV)
    );
END
GO

/* 15. CHI_TIET_DON_HANG */
IF OBJECT_ID(N'dbo.CHI_TIET_DON_HANG', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.CHI_TIET_DON_HANG (
        MaDonHang    VARCHAR(20)   NOT NULL,
        MaChiTietSP  VARCHAR(20)   NOT NULL,
        SoLuong      INT           NOT NULL,
        DonGia       DECIMAL(18,2) NOT NULL,
        GiamGia      DECIMAL(18,2) NOT NULL CONSTRAINT DF_CTDH_GiamGia DEFAULT 0,
        ThanhTien    DECIMAL(18,2) NOT NULL,
        CONSTRAINT PK_CHI_TIET_DON_HANG PRIMARY KEY (MaDonHang, MaChiTietSP),
        CONSTRAINT CK_CTDH_SoLuong CHECK (SoLuong > 0),
        CONSTRAINT CK_CTDH_Tien CHECK (DonGia >= 0 AND GiamGia >= 0 AND ThanhTien >= 0),
        CONSTRAINT FK_CTDH_DON_HANG FOREIGN KEY (MaDonHang) REFERENCES dbo.DON_HANG(MaDonHang),
        CONSTRAINT FK_CTDH_CTSP FOREIGN KEY (MaChiTietSP) REFERENCES dbo.CHI_TIET_SAN_PHAM(MaChiTietSP)
    );
END
GO

/* 16. LICH_SU_TRANG_THAI */
IF OBJECT_ID(N'dbo.LICH_SU_TRANG_THAI', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.LICH_SU_TRANG_THAI (
        MaLichSu          VARCHAR(20)    NOT NULL,
        MaDonHang         VARCHAR(20)    NOT NULL,
        MaNV              VARCHAR(20)    NULL,
        TrangThaiCu       NVARCHAR(40)   NULL,
        TrangThaiMoi      NVARCHAR(40)   NOT NULL,
        ThoiGianCapNhat   DATETIME2      NOT NULL CONSTRAINT DF_LSTT_ThoiGian DEFAULT SYSDATETIME(),
        GhiChu            NVARCHAR(500)  NULL,
        CONSTRAINT PK_LICH_SU_TRANG_THAI PRIMARY KEY (MaLichSu),
        CONSTRAINT FK_LSTT_DON_HANG FOREIGN KEY (MaDonHang) REFERENCES dbo.DON_HANG(MaDonHang),
        CONSTRAINT FK_LSTT_NHAN_VIEN FOREIGN KEY (MaNV) REFERENCES dbo.NHAN_VIEN(MaNV)
    );
END
GO

/* 17. THANH_TOAN */
IF OBJECT_ID(N'dbo.THANH_TOAN', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.THANH_TOAN (
        MaThanhToan  VARCHAR(20)    NOT NULL,
        MaDonHang    VARCHAR(20)    NOT NULL,
        PhuongThuc   NVARCHAR(50)   NOT NULL,
        SoTien       DECIMAL(18,2)  NOT NULL,
        NgayThanhToan DATETIME2     NULL,
        TrangThai    NVARCHAR(30)   NOT NULL CONSTRAINT DF_THANH_TOAN_TrangThai DEFAULT N'Chua thanh toan',
        MaGiaoDich   VARCHAR(100)   NULL,
        CONSTRAINT PK_THANH_TOAN PRIMARY KEY (MaThanhToan),
        CONSTRAINT CK_THANH_TOAN_SoTien CHECK (SoTien >= 0),
        CONSTRAINT FK_THANH_TOAN_DON_HANG FOREIGN KEY (MaDonHang) REFERENCES dbo.DON_HANG(MaDonHang)
    );
END
GO

/* Tao index ho tro cac chuc nang tim kiem va lich su mua hang */
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'IX_KHACH_HANG_SoDienThoai' AND object_id = OBJECT_ID(N'dbo.KHACH_HANG'))
    CREATE INDEX IX_KHACH_HANG_SoDienThoai ON dbo.KHACH_HANG(SoDienThoai);
GO

IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'IX_DON_HANG_MaKH_NgayDat' AND object_id = OBJECT_ID(N'dbo.DON_HANG'))
    CREATE INDEX IX_DON_HANG_MaKH_NgayDat ON dbo.DON_HANG(MaKH, NgayDat DESC);
GO

IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'IX_CTDH_MaDonHang' AND object_id = OBJECT_ID(N'dbo.CHI_TIET_DON_HANG'))
    CREATE INDEX IX_CTDH_MaDonHang ON dbo.CHI_TIET_DON_HANG(MaDonHang);
GO

PRINT N'Da tao/kiem tra xong database va 17 bang cua He thong quan ly cua hang ao dai.';
GO

/* KIEM TRA DANH SACH BANG */
SELECT TABLE_NAME
FROM INFORMATION_SCHEMA.TABLES
WHERE TABLE_TYPE = 'BASE TABLE'
ORDER BY TABLE_NAME;
GO

/*
    DU LIEU MAU DE KIEM THU:
    Chi bo comment va chay neu cac bang dang rong.
    Can tao NHAN_VIEN, VAI_TRO, LOAI_SAN_PHAM, SAN_PHAM,
    CHI_TIET_SAN_PHAM, KHACH_HANG theo dung thu tu FK truoc.
*/
