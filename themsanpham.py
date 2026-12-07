"""
Chức năng: Thêm sản phẩm vào đơn hàng trong SQL Server.
Dùng các bảng:
- DON_HANG(MaDonHang, TrangThai, TongTien)
- CHI_TIET_DON_HANG(MaDonHang, MaChiTietSP, SoLuong, DonGia, GiamGia, ThanhTien)
- CHI_TIET_SAN_PHAM(MaChiTietSP, SoLuongTon, MaSP)
- SAN_PHAM(MaSP, GiaBan, TrangThai)
"""
from decimal import Decimal
from flask import Blueprint, jsonify, request
from database import get_connection

# Đăng ký blueprint này trong app.py để dùng API thêm sản phẩm.
them_san_pham_bp = Blueprint("them_san_pham_bp", __name__)


def them_san_pham_vao_don_hang(ma_don_hang, ma_chi_tiet_sp, so_luong):
    """
    Thêm sản phẩm vào đơn hàng.
    Trả về (True, thông_báo, dữ_liệu) nếu thành công;
    trả về (False, thông_báo, None) nếu thất bại.
    """
    if not isinstance(so_luong, int) or so_luong <= 0:
        return False, "Số lượng phải là số nguyên lớn hơn 0.", None

    conn = None
    try:
        conn = get_connection()
        conn.autocommit = False
        cur = conn.cursor()

        # Khóa đơn hàng trong giao dịch để tránh sửa cùng lúc.
        cur.execute("""
            SELECT TrangThai
            FROM dbo.DON_HANG WITH (UPDLOCK, ROWLOCK)
            WHERE MaDonHang = ?
        """, ma_don_hang)
        don_hang = cur.fetchone()

        if don_hang is None:
            conn.rollback()
            return False, "Không tìm thấy đơn hàng.", None

        trang_thai = don_hang[0]
        if trang_thai not in ("Chờ xác nhận", "Đang xử lý"):
            conn.rollback()
            return False, "Chỉ được thêm sản phẩm khi đơn hàng đang chờ xác nhận hoặc đang xử lý.", None

        # Đọc giá bán và khóa dòng tồn kho để tránh bán vượt số lượng tồn.
        cur.execute("""
            SELECT ctsp.SoLuongTon, sp.GiaBan, sp.TrangThai
            FROM dbo.CHI_TIET_SAN_PHAM AS ctsp WITH (UPDLOCK, ROWLOCK)
            INNER JOIN dbo.SAN_PHAM AS sp ON sp.MaSP = ctsp.MaSP
            WHERE ctsp.MaChiTietSP = ?
        """, ma_chi_tiet_sp)
        san_pham = cur.fetchone()

        if san_pham is None:
            conn.rollback()
            return False, "Không tìm thấy chi tiết sản phẩm (mã size/màu).", None

        ton_kho, gia_ban, trang_thai_sp = san_pham
        if trang_thai_sp != "Dang kinh doanh":
            conn.rollback()
            return False, "Sản phẩm hiện không kinh doanh.", None

        if ton_kho < so_luong:
            conn.rollback()
            return False, f"Tồn kho không đủ. Số lượng còn lại: {ton_kho}.", None

        # Nếu sản phẩm đã có trong đơn thì cộng số lượng; nếu chưa thì thêm dòng mới.
        cur.execute("""
            SELECT SoLuong, DonGia, ISNULL(GiamGia, 0)
            FROM dbo.CHI_TIET_DON_HANG
            WHERE MaDonHang = ? AND MaChiTietSP = ?
        """, ma_don_hang, ma_chi_tiet_sp)
        dong_cu = cur.fetchone()

        if dong_cu:
            so_luong_moi = dong_cu[0] + so_luong
            don_gia = Decimal(str(dong_cu[1]))
            giam_gia = Decimal(str(dong_cu[2]))
            thanh_tien = (Decimal(so_luong_moi) * don_gia) - giam_gia

            cur.execute("""
                UPDATE dbo.CHI_TIET_DON_HANG
                SET SoLuong = ?, ThanhTien = ?
                WHERE MaDonHang = ? AND MaChiTietSP = ?
            """, so_luong_moi, thanh_tien, ma_don_hang, ma_chi_tiet_sp)
        else:
            don_gia = Decimal(str(gia_ban))
            giam_gia = Decimal("0")
            thanh_tien = Decimal(so_luong) * don_gia

            cur.execute("""
                INSERT INTO dbo.CHI_TIET_DON_HANG