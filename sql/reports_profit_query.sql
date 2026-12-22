@'
WITH GiaVonBinhQuan AS (
SELECT
    ctpn.MaChiTietSP,
    CASE
        WHEN SUM(ctpn.SoLuongNhap) > 0
            THEN CAST(SUM(ctpn.ThanhTien) AS DECIMAL(18,2)) / SUM(ctpn.SoLuongNhap)
        ELSE CAST(0 AS DECIMAL(18,2))
    END AS GiaVonBinhQuan
FROM dbo.CHI_TIET_PHIEU_NHAP ctpn
INNER JOIN dbo.PHIEU_NHAP pn ON pn.MaPhieuNhap = ctpn.MaPhieuNhap
GROUP BY ctpn.MaChiTietSP
),
DoanhThuTheoDong AS (
SELECT
    ctdh.MaChiTietSP,
    SUM(ctdh.SoLuong) AS SoLuongBan,
    SUM(ctdh.ThanhTien) AS DoanhThu,
    SUM(ctdh.SoLuong * ISNULL(gv.GiaVonBinhQuan, 0)) AS GiaVonUocTinh
FROM dbo.CHI_TIET_DON_HANG ctdh
INNER JOIN dbo.DON_HANG dh ON dh.MaDonHang = ctdh.MaDonHang
LEFT JOIN GiaVonBinhQuan gv ON gv.MaChiTietSP = ctdh.MaChiTietSP
WHERE dh.TrangThai NOT IN (N'Đã hủy', N'Da huy')
GROUP BY ctdh.MaChiTietSP
)
SELECT
sp.MaSP,
sp.TenSP,
ctsp.MaChiTietSP,
ctsp.KichCo,
ctsp.MauSac,
ISNULL(dt.SoLuongBan, 0) AS SoLuongBan,
ISNULL(dt.DoanhThu, 0) AS DoanhThu,
ISNULL(dt.GiaVonUocTinh, 0) AS GiaVonUocTinh,
ISNULL(dt.DoanhThu, 0) - ISNULL(dt.GiaVonUocTinh, 0) AS LoiNhuanUocTinh
FROM DoanhThuTheoDong dt
INNER JOIN dbo.CHI_TIET_SAN_PHAM ctsp ON ctsp.MaChiTietSP = dt.MaChiTietSP
INNER JOIN dbo.SAN_PHAM sp ON sp.MaSP = ctsp.MaSP
ORDER BY LoiNhuanUocTinh DESC;