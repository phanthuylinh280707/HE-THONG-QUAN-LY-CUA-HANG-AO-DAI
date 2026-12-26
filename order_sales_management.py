from datetime import datetime
from decimal import Decimal, InvalidOperation
from flask import Blueprint, jsonify, request

from database import get_connection

order_sales_bp = Blueprint("order_sales", __name__)

VALID_ORDER_STATUSES = {
    "Chờ xác nhận",
    "Đã xác nhận",
    "Đang chuẩn bị hàng",
    "Đang giao hàng",
    "Hoàn thành",
    "Đã hủy",
}

VALID_PAYMENT_METHODS = {
    "Thanh toán khi nhận hàng (COD)",
    "Chuyển khoản ngân hàng",
    "Thanh toán trực tuyến qua cổng thanh toán",
}

VALID_PAYMENT_STATUSES = {
    "Chưa thanh toán",
    "Đã thanh toán",
    "Thất bại",
    "Hoàn tiền",
}
order_item_total_bp = Blueprint("order_item_total", __name__)


def _to_decimal(value, default="0"):
    if value is None or value == "":
        return Decimal(str(default))
    return Decimal(str(value))


@order_sales_bp.route("/api/orders", methods=["GET"])
def list_orders():
    """
    Lấy danh sách đơn hàng kèm lọc theo trạng thái hoặc mã khách hàng.
    """
    trang_thai = (request.args.get("trang_thai") or "").strip()
    ma_kh = (request.args.get("ma_kh") or "").strip()

    query = """
        SELECT
            dh.MaDonHang,
            dh.MaKH,
            kh.HoTen AS TenKhachHang,
            dh.MaNV,
            nv.HoTen AS TenNhanVien,
            dh.NgayDat,
            dh.DiaChiGiaoHang,
            dh.SoDienThoaiNhan,
            dh.TongTien,
            dh.GiamGia,
            dh.ThanhToan,
            dh.TrangThai,
            dh.GhiChu
        FROM dbo.DON_HANG dh
        INNER JOIN dbo.KHACH_HANG kh ON dh.MaKH = kh.MaKH
        LEFT JOIN dbo.NHAN_VIEN nv ON dh.MaNV = nv.MaNV
        WHERE 1 = 1
    """
    params = []

    if trang_thai:
        query += " AND dh.TrangThai = ?"
        params.append(trang_thai)

    if ma_kh:
        query += " AND dh.MaKH = ?"
        params.append(ma_kh)

    query += " ORDER BY dh.NgayDat DESC"

    conn = None
    cursor = None
    try:
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute(query, tuple(params))
        rows = cursor.fetchall()

        orders = []
        for r in rows:
            orders.append({
                "MaDonHang": r[0],
                "MaKH": r[1],
                "TenKhachHang": r[2],
                "MaNV": r[3],
                "TenNhanVien": r[4],
                "NgayDat": r[5].isoformat() if r[5] else None,
                "DiaChiGiaoHang": r[6],
                "SoDienThoaiNhan": r[7],
                "TongTien": str(r[8]),
                "GiamGia": str(r[9]),
                "ThanhToan": str(r[10]),
                "TrangThai": r[11],
                "GhiChu": r[12],
            })

        return jsonify({
            "success": True,
            "count": len(orders),
            "data": orders,
        }), 200

    except Exception as exc:
        return jsonify({
            "success": False,
            "message": "Lỗi khi lấy danh sách đơn hàng.",
            "error": str(exc),
        }), 500

    finally:
        if cursor is not None:
            cursor.close()
        if conn is not None:
            conn.close()


@order_sales_bp.route("/api/orders/<ma_don_hang>", methods=["GET"])
def get_order_detail(ma_don_hang):
    """
    Lấy chi tiết đơn hàng gồm thông tin đơn, danh sách sản phẩm, lịch sử trạng thái và thanh toán.
    """
    ma_don_hang = (ma_don_hang or "").strip()
    if not ma_don_hang:
        return jsonify({"success": False, "message": "Mã đơn hàng không hợp lệ."}), 400

    conn = None
    cursor = None
    try:
        conn = get_connection()
        cursor = conn.cursor()

        cursor.execute(
            """
            SELECT
                dh.MaDonHang, dh.MaKH, kh.HoTen, dh.MaNV, nv.HoTen,
                dh.NgayDat, dh.DiaChiGiaoHang, dh.SoDienThoaiNhan,
                dh.TongTien, dh.GiamGia, dh.ThanhToan, dh.TrangThai, dh.GhiChu
            FROM dbo.DON_HANG dh
            INNER JOIN dbo.KHACH_HANG kh ON dh.MaKH = kh.MaKH
            LEFT JOIN dbo.NHAN_VIEN nv ON dh.MaNV = nv.MaNV
            WHERE dh.MaDonHang = ?
            """,
            (ma_don_hang,),
        )
        order_row = cursor.fetchone()
        if not order_row:
            return jsonify({
                "success": False,
                "message": f"Không tìm thấy đơn hàng '{ma_don_hang}'."
            }), 404

        cursor.execute(
            """
            SELECT
                ctdh.MaChiTietSP,
                sp.MaSP,
                sp.TenSP,
                ctsp.KichCo,
                ctsp.MauSac,
                ctdh.SoLuong,
                ctdh.DonGia,
                ctdh.GiamGia,
                ctdh.ThanhTien
            FROM dbo.CHI_TIET_DON_HANG ctdh
            INNER JOIN dbo.CHI_TIET_SAN_PHAM ctsp ON ctdh.MaChiTietSP = ctsp.MaChiTietSP
            INNER JOIN dbo.SAN_PHAM sp ON ctsp.MaSP = sp.MaSP
            WHERE ctdh.MaDonHang = ?
            """,
            (ma_don_hang,),
        )
        items = [
            {
                "MaChiTietSP": r[0],
                "MaSP": r[1],
                "TenSP": r[2],
                "KichCo": r[3],
                "MauSac": r[4],
                "SoLuong": r[5],
                "DonGia": str(r[6]),
                "GiamGia": str(r[7]),
                "ThanhTien": str(r[8]),
            }
            for r in cursor.fetchall()
        ]

        cursor.execute(
            """
            SELECT MaThanhToan, PhuongThuc, SoTien, NgayThanhToan, TrangThai, MaGiaoDich
            FROM dbo.THANH_TOAN
            WHERE MaDonHang = ?
            ORDER BY NgayThanhToan DESC
            """,
            (ma_don_hang,),
        )
        payments = [
            {
                "MaThanhToan": r[0],
                "PhuongThuc": r[1],
                "SoTien": str(r[2]),
                "NgayThanhToan": r[3].isoformat() if r[3] else None,
                "TrangThai": r[4],
                "MaGiaoDich": r[5],
            }
            for r in cursor.fetchall()
        ]

        return jsonify({
            "success": True,
            "data": {
                "MaDonHang": order_row[0],
                "MaKH": order_row[1],
                "TenKhachHang": order_row[2],
                "MaNV": order_row[3],
                "TenNhanVien": order_row[4],
                "NgayDat": order_row[5].isoformat() if order_row[5] else None,
                "DiaChiGiaoHang": order_row[6],
                "SoDienThoaiNhan": order_row[7],
                "TongTien": str(order_row[8]),
                "GiamGia": str(order_row[9]),
                "ThanhToan": str(order_row[10]),
                "TrangThai": order_row[11],
                "GhiChu": order_row[12],
                "ChiTietSanPham": items,
                "ThanhToanList": payments,
            }
        }), 200

    except Exception as exc:
        return jsonify({
            "success": False,
            "message": "Lỗi khi lấy chi tiết đơn hàng.",
            "error": str(exc),
        }), 500

    finally:
        if cursor is not None:
            cursor.close()
        if conn is not None:
            conn.close()


@order_sales_bp.route("/api/orders/<ma_don_hang>/payments", methods=["POST"])
def record_payment(ma_don_hang):
    """
    Ghi nhận thanh toán cho đơn hàng vào bảng dbo.THANH_TOAN.
    """
    ma_don_hang = (ma_don_hang or "").strip()
    data = request.get_json(silent=True) or {}

    ma_thanh_toan = (data.get("MaThanhToan") or "").strip()
    phuong_thuc = (data.get("PhuongThuc") or "").strip()
    trang_thai = (data.get("TrangThai") or "Đã thanh toán").strip()
    ma_giao_dich = data.get("MaGiaoDich")
    ma_giao_dich = (
        ma_giao_dich.strip()
        if isinstance(ma_giao_dich, str) and ma_giao_dich.strip()
        else None
    )

    if not ma_don_hang or not ma_thanh_toan or not phuong_thuc:
        return jsonify({
            "success": False,
            "message": "Thiếu thông tin bắt buộc: MaThanhToan, PhuongThuc."
        }), 400

    if phuong_thuc not in VALID_PAYMENT_METHODS:
        return jsonify({
            "success": False,
            "message": f"Phương thức thanh toán không hợp lệ: {phuong_thuc}"
        }), 400

    if trang_thai not in VALID_PAYMENT_STATUSES:
        return jsonify({
            "success": False,
            "message": f"Trạng thái thanh toán không hợp lệ: {trang_thai}"
        }), 400

    try:
        so_tien = _to_decimal(data.get("SoTien"))
    except InvalidOperation:
        return jsonify({
            "success": False,
            "message": "SoTien phải là số hợp lệ."
        }), 400

    if so_tien < Decimal("0"):
        return jsonify({
            "success": False,
            "message": "SoTien không được nhỏ hơn 0."
        }), 400

    conn = None
    cursor = None
    try:
        conn = get_connection()
        cursor = conn.cursor()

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

        if order_row[0] == "Đã hủy":
            return jsonify({
                "success": False,
                "message": "Không thể ghi nhận thanh toán cho đơn hàng đã hủy."
            }), 400

        cursor.execute(
            "SELECT 1 FROM dbo.THANH_TOAN WHERE MaThanhToan = ?",
            (ma_thanh_toan,),
        )
        if cursor.fetchone():
            return jsonify({
                "success": False,
                "message": f"Mã thanh toán '{ma_thanh_toan}' đã tồn tại."
            }), 409

        ngay_thanh_toan = datetime.now()
        cursor.execute(
            """
            INSERT INTO dbo.THANH_TOAN (
                MaThanhToan,
                MaDonHang,
                PhuongThuc,
                SoTien,
                NgayThanhToan,
                TrangThai,
                MaGiaoDich
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                ma_thanh_toan,
                ma_don_hang,
                phuong_thuc,
                so_tien,
                ngay_thanh_toan,
                trang_thai,
                ma_giao_dich,
            ),
        )

        conn.commit()
        return jsonify({
            "success": True,
            "message": "Ghi nhận thanh toán thành công.",
            "data": {
                "MaThanhToan": ma_thanh_toan,
                "MaDonHang": ma_don_hang,
                "PhuongThuc": phuong_thuc,
                "SoTien": str(so_tien),
                "NgayThanhToan": ngay_thanh_toan.isoformat(),
                "TrangThai": trang_thai,
                "MaGiaoDich": ma_giao_dich,
            }
        }), 201

    except Exception as exc:
        if conn is not None:
            conn.rollback()
        return jsonify({
            "success": False,
            "message": "Lỗi khi ghi nhận thanh toán.",
            "error": str(exc),
        }), 500

    finally:
        if cursor is not None:
            cursor.close()
        if conn is not None:
            conn.close()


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


@order_sales_bp.route("/api/orders/<ma_don_hang>/cancel", methods=["POST"])
def cancel_order(ma_don_hang):
    """
    Hủy đơn hàng, hoàn lại tồn kho (CHI_TIET_SAN_PHAM.SoLuongTon) nếu hàng đã trừ
    và ghi lịch sử vào LICH_SU_TRANG_THAI.
    """
    ma_don_hang = (ma_don_hang or "").strip()
    data = request.get_json(silent=True) or {}

    ma_nv = data.get("MaNV")
    ma_nv = ma_nv.strip() if isinstance(ma_nv, str) and ma_nv.strip() else None
    ghi_chu = (data.get("GhiChu") or "Hủy đơn hàng").strip()
    ma_lich_su = (data.get("MaLichSu") or "").strip()

    if not ma_lich_su:
        ma_lich_su = f"LS{datetime.now().strftime('%Y%m%d%H%M%S%f')[:18]}"

    conn = None
    cursor = None
    try:
        conn = get_connection()
        cursor = conn.cursor()

        cursor.execute(
            "SELECT TrangThai FROM dbo.DON_HANG WHERE MaDonHang = ?",
            (ma_don_hang,),
        )
        row = cursor.fetchone()
        if not row:
            return jsonify({
                "success": False,
                "message": f"Không tìm thấy đơn hàng '{ma_don_hang}'."
            }), 404

        trang_thai_cu = row[0]
        if trang_thai_cu == "Đã hủy":
            return jsonify({
                "success": False,
                "message": "Đơn hàng đã ở trạng thái 'Đã hủy'."
            }), 400

        if trang_thai_cu == "Hoàn thành":
            return jsonify({
                "success": False,
                "message": "Không thể hủy đơn hàng đã hoàn thành."
            }), 400

        if ma_nv is not None:
            cursor.execute(
                "SELECT 1 FROM dbo.NHAN_VIEN WHERE MaNV = ?",
                (ma_nv,),
            )
            if not cursor.fetchone():
                return jsonify({
                    "success": False,
                    "message": f"Không tìm thấy nhân viên '{ma_nv}'."
                }), 404

        # Hoàn trả tồn kho nếu đơn đã từng qua bước xác nhận/chuẩn bị/giao hàng
        if trang_thai_cu in {"Đã xác nhận", "Đang chuẩn bị hàng", "Đang giao hàng"}:
            cursor.execute(
                """
                SELECT MaChiTietSP, SoLuong
                FROM dbo.CHI_TIET_DON_HANG
                WHERE MaDonHang = ?
                """,
                (ma_don_hang,),
            )
            details = cursor.fetchall()
            for ma_ctsp, so_luong in details:
                cursor.execute(
                    """
                    UPDATE dbo.CHI_TIET_SAN_PHAM
                    SET SoLuongTon = SoLuongTon + ?
                    WHERE MaChiTietSP = ?
                    """,
                    (so_luong, ma_ctsp),
                )

        cursor.execute(
            """
            UPDATE dbo.DON_HANG
            SET TrangThai = N'Đã hủy'
            WHERE MaDonHang = ?
            """,
            (ma_don_hang,),
        )

        cursor.execute(
            """
            INSERT INTO dbo.LICH_SU_TRANG_THAI (
                MaLichSu,
                MaDonHang,
                MaNV,
                TrangThaiCu,
                TrangThaiMoi,
                ThoiGianCapNhat,
                GhiChu
            )
            VALUES (?, ?, ?, ?, N'Đã hủy', ?, ?)
            """,
            (
                ma_lich_su,
                ma_don_hang,
                ma_nv,
                trang_thai_cu,
                datetime.now(),
                ghi_chu,
            ),
        )

        conn.commit()
        return jsonify({
            "success": True,
            "message": f"Đã hủy đơn hàng '{ma_don_hang}' thành công.",
            "data": {
                "MaDonHang": ma_don_hang,
                "TrangThaiCu": trang_thai_cu,
                "TrangThaiMoi": "Đã hủy",
                "MaLichSu": ma_lich_su,
            }
        }), 200

    except Exception as exc:
        if conn is not None:
            conn.rollback()
        return jsonify({
            "success": False,
            "message": "Lỗi khi hủy đơn hàng.",
            "error": str(exc),
        }), 500

    finally:
        if cursor is not None:
            cursor.close()
        if conn is not None:
            conn.close()