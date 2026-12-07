from decimal import Decimal, InvalidOperation
from flask import Blueprint, jsonify, request

from database import get_connection

order_item_total_bp = Blueprint("order_item_total", __name__)


def _to_decimal(value, default="0"):
    if value is None or value == "":
        return Decimal(str(default))
    return Decimal(str(value))


def _recalculate_order_totals(cursor, ma_don_hang):
    """
    Tính lại TongTien và ThanhToan của DON_HANG dựa trên CHI_TIET_DON_HANG.
    """
    cursor.execute(
        """
        SELECT COALESCE(SUM(ThanhTien), 0)
        FROM dbo.CHI_TIET_DON_HANG
        WHERE MaDonHang = ?
        """,
        (ma_don_hang,),
    )
    tong_tien = _to_decimal(cursor.fetchone()[0], "0")

    cursor.execute(
        """
        SELECT COALESCE(GiamGia, 0)
        FROM dbo.DON_HANG
        WHERE MaDonHang = ?
        """,
        (ma_don_hang,),
    )
    giam_gia_don = _to_decimal(cursor.fetchone()[0], "0")

    thanh_toan = tong_tien - giam_gia_don
    if thanh_toan < Decimal("0"):
        thanh_toan = Decimal("0")

    cursor.execute(
        """
        UPDATE dbo.DON_HANG
        SET TongTien = ?,
            ThanhToan = ?
        WHERE MaDonHang = ?
        """,
        (tong_tien, thanh_toan, ma_don_hang),
    )

    return tong_tien, giam_gia_don, thanh_toan


@order_item_total_bp.route("/api/orders/<ma_don_hang>/items", methods=["POST"])
def add_product_to_order_and_calc(ma_don_hang):
    """
    Thêm sản phẩm (MaChiTietSP) vào đơn hàng (MaDonHang), cập nhật tồn kho
    và tính lại tổng tiền đơn hàng trong cùng một transaction.
    """
    ma_don_hang = (ma_don_hang or "").strip()
    data = request.get_json(silent=True) or {}

    ma_ctsp = (data.get("MaChiTietSP") or "").strip()
    if not ma_don_hang or not ma_ctsp:
        return jsonify({
            "success": False,
            "message": "Thiếu thông tin bắt buộc: MaDonHang hoặc MaChiTietSP."
        }), 400

    try:
        so_luong = int(data.get("SoLuong", 0))
        giam_gia_item = _to_decimal(data.get("GiamGia"), "0")
    except (ValueError, TypeError, InvalidOperation):
        return jsonify({
            "success": False,
            "message": "SoLuong phải là số nguyên và GiamGia phải là số hợp lệ."
        }), 400

    if so_luong <= 0:
        return jsonify({
            "success": False,
            "message": "SoLuong phải lớn hơn 0."
        }), 400

    if giam_gia_item < Decimal("0"):
        return jsonify({
            "success": False,
            "message": "GiamGia cho sản phẩm không được nhỏ hơn 0."
        }), 400

    conn = None
    cursor = None
    try:
        conn = get_connection()
        cursor = conn.cursor()

        # 1. Kiểm tra đơn hàng
        cursor.execute(
            "SELECT TrangThai FROM dbo.DON_HANG WHERE MaDonHang = ?",
            (ma_don_hang,),
        )
        order_row = cursor.fetchone()
        if not order_row:
            return jsonify({
                "success": False,
                "message": f"Không tìm thấy đơn hàng '{ma_don_hang}'."
            }), 404

        if order_row[0] in {"Hoàn thành", "Đã hủy"}:
            return jsonify({
                "success": False,
                "message": f"Không thể thêm sản phẩm vào đơn hàng đang ở trạng thái '{order_row[0]}'."
            }), 400

        # 2. Kiểm tra biến thể sản phẩm, giá bán và trạng thái kinh doanh
        cursor.execute(
            """
            SELECT
                ctsp.SoLuongTon,
                sp.GiaBan,
                sp.TrangThai,
                sp.TenSP,
                ctsp.KichCo,
                ctsp.MauSac
            FROM dbo.CHI_TIET_SAN_PHAM ctsp
            INNER JOIN dbo.SAN_PHAM sp ON ctsp.MaSP = sp.MaSP
            WHERE ctsp.MaChiTietSP = ?
            """,
            (ma_ctsp,),
        )
        prod_row = cursor.fetchone()
        if not prod_row:
            return jsonify({
                "success": False,
                "message": f"Không tìm thấy chi tiết sản phẩm '{ma_ctsp}'."
            }), 404

        so_luong_ton, gia_ban_raw, trang_thai_sp, ten_sp, kich_co, mau_sac = prod_row
        don_gia = _to_decimal(gia_ban_raw, "0")

        if trang_thai_sp != "Đang kinh doanh":
            return jsonify({
                "success": False,
                "message": f"Sản phẩm '{ten_sp}' đang ngừng kinh doanh."
            }), 400

        if so_luong_ton < so_luong:
            return jsonify({
                "success": False,
                "message": f"Tồn kho không đủ (còn {so_luong_ton}, yêu cầu {so_luong})."
            }), 400

        # 3. Thêm mới hoặc cộng dồn vào CHI_TIET_DON_HANG
        cursor.execute(
            """
            SELECT SoLuong, DonGia, GiamGia
            FROM dbo.CHI_TIET_DON_HANG
            WHERE MaDonHang = ? AND MaChiTietSP = ?
            """,
            (ma_don_hang, ma_ctsp),
        )
        existing_item = cursor.fetchone()

        if existing_item:
            so_luong_moi = int(existing_item[0]) + so_luong
            don_gia_luu = _to_decimal(existing_item[1], str(don_gia))
            giam_gia_moi = _to_decimal(existing_item[2], "0") + giam_gia_item
            thanh_tien_moi = (don_gia_luu * Decimal(so_luong_moi)) - giam_gia_moi
            if thanh_tien_moi < Decimal("0"):
                return jsonify({
                    "success": False,
                    "message": "Giảm giá vượt quá thành tiền của dòng sản phẩm."
                }), 400

            cursor.execute(
                """
                UPDATE dbo.CHI_TIET_DON_HANG
                SET SoLuong = ?,
                    GiamGia = ?,
                    ThanhTien = ?
                WHERE MaDonHang = ? AND MaChiTietSP = ?
                """,
                (so_luong_moi, giam_gia_moi, thanh_tien_moi, ma_don_hang, ma_ctsp),
            )
        else:
            thanh_tien_moi = (don_gia * Decimal(so_luong)) - giam_gia_item
            if thanh_tien_moi < Decimal("0"):
                return jsonify({
                    "success": False,
                    "message": "Giảm giá vượt quá thành tiền của sản phẩm."
                }), 400

            cursor.execute(
                """
                INSERT INTO dbo.CHI_TIET_DON_HANG (
                    MaDonHang,
                    MaChiTietSP,
                    SoLuong,
                    DonGia,
                    GiamGia,
                    ThanhTien
                )
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (ma_don_hang, ma_ctsp, so_luong, don_gia, giam_gia_item, thanh_tien_moi),
            )

        # 4. Trừ tồn kho trên CHI_TIET_SAN_PHAM
        cursor.execute(
            """
            UPDATE dbo.CHI_TIET_SAN_PHAM
            SET SoLuongTon = SoLuongTon - ?
            WHERE MaChiTietSP = ? AND SoLuongTon >= ?
            """,
            (so_luong, ma_ctsp, so_luong),
        )
        if cursor.rowcount == 0:
            raise ValueError("Không đủ số lượng tồn kho khi cập nhật.")

        # 5. Tính lại TongTien và ThanhToan cho DON_HANG
        tong_tien, giam_gia_don, thanh_toan = _recalculate_order_totals(cursor, ma_don_hang)

        conn.commit()
        return jsonify({
            "success": True,
            "message": "Thêm sản phẩm vào đơn hàng và cập nhật tổng tiền thành công.",
            "data": {
                "MaDonHang": ma_don_hang,
                "MaChiTietSP": ma_ctsp,
                "TenSP": ten_sp,
                "KichCo": kich_co,
                "MauSac": mau_sac,
                "ThanhTienDongSanPham": str(thanh_tien_moi),
                "TongTienDonHang": str(tong_tien),
                "GiamGiaDonHang": str(giam_gia_don),
                "ThanhToanDonHang": str(thanh_toan),
            }
        }), 201

    except Exception as exc:
        if conn is not None:
            conn.rollback()
        return jsonify({
            "success": False,
            "message": "Lỗi khi thêm sản phẩm vào đơn hàng.",
            "error": str(exc),
        }), 500

    finally:
        if cursor is not None:
            cursor.close()
        if conn is not None:
            conn.close()