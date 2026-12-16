
import pyodbc
import uuid

from flask import request, jsonify


def register_order_routes(
    app,
    login_required,
    role_required,
    current_user
):

    # KET NOI SQL SERVER
    def get_connection():
        return pyodbc.connect(
            "DRIVER={ODBC Driver 18 for SQL Server};"
            "SERVER=localhost\\SQLEXPRESS;"
            "DATABASE=QuanLyCuaHangAoDai;"
            "Trusted_Connection=yes;"
            "TrustServerCertificate=yes;"
        )

    # 1. LAY DANH SACH SAN PHAM CHO POS
    @app.route("/orders/products", methods=["GET"])
    @login_required
    def get_order_products():

        conn = get_connection()

        try:
            cursor = conn.cursor()

            cursor.execute("""
                SELECT
                    ct.MaChiTietSP,
                    sp.MaSP,
                    sp.TenSP,
                    ct.KichCo,
                    ct.MauSac,
                    sp.GiaBan,
                    ct.SoLuongTon
                FROM dbo.CHI_TIET_SAN_PHAM ct
                JOIN dbo.SAN_PHAM sp
                    ON ct.MaSP = sp.MaSP
                WHERE sp.TrangThai = N'Dang kinh doanh'
                ORDER BY sp.TenSP
            """)

            rows = cursor.fetchall()

            products = [
                {
                    "ma_chi_tiet_sp": row.MaChiTietSP,
                    "ma_sp": row.MaSP,
                    "ten_sp": row.TenSP,
                    "kich_co": row.KichCo,
                    "mau_sac": row.MauSac,
                    "gia_ban": float(row.GiaBan),
                    "so_luong_ton": row.SoLuongTon
                }
                for row in rows
            ]

            return jsonify({
                "success": True,
                "products": products
            })

        finally:
            conn.close()

    # 2. TAO DON HANG POS
    @app.route("/orders/pos", methods=["POST"])
    @login_required
    def create_pos_order():

        data = request.get_json(silent=True) or {}

        ma_kh = data.get("MaKH")
        items = data.get("items", [])
        dia_chi = data.get("DiaChiGiaoHang")
        so_dien_thoai = data.get("SoDienThoaiNhan")

        if not ma_kh or not items:
            return jsonify({
                "success": False,
                "message": "Vui lòng chọn khách hàng và sản phẩm."
            }), 400

        if not dia_chi or not so_dien_thoai:
            return jsonify({
                "success": False,
                "message": "Vui lòng nhập địa chỉ và số điện thoại nhận hàng."
            }), 400

        conn = get_connection()

        try:
            cursor = conn.cursor()

            # KIEM TRA KHACH HANG
            cursor.execute("""
                SELECT MaKH
                FROM dbo.KHACH_HANG
                WHERE MaKH = ?
            """, ma_kh)

            if cursor.fetchone() is None:
                return jsonify({
                    "success": False,
                    "message": "Không tìm thấy khách hàng."
                }), 404

            # TIM MA NHAN VIEN THEO TAI KHOAN DANG NHAP
            cursor.execute("""
                SELECT MaNV
                FROM dbo.TAI_KHOAN
                WHERE TenDangNhap = ?
            """, current_user.username)

            employee = cursor.fetchone()

            ma_nv = employee.MaNV if employee else None

            tong_tien = 0
            order_items = []

            ma_ctsp_da_chon = set()

            # KIEM TRA SAN PHAM VA TON KHO
            for item in items:

                ma_ctsp = item.get("MaChiTietSP")
                so_luong = item.get("SoLuong")

                if (
                    not ma_ctsp
                    or isinstance(so_luong, bool)
                    or not isinstance(so_luong, int)
                    or so_luong <= 0
                ):
                    return jsonify({
                        "success": False,
                        "message": "Thông tin sản phẩm không hợp lệ."
                    }), 400

                if ma_ctsp in ma_ctsp_da_chon:
                    return jsonify({
                        "success": False,
                        "message": "Sản phẩm bị trùng trong đơn hàng."
                    }), 400

                ma_ctsp_da_chon.add(ma_ctsp)

                ma_ctsp = item.get("MaChiTietSP")
                so_luong = item.get("SoLuong")

                if (
                    not ma_ctsp
                    or isinstance(so_luong, bool)
                    or not isinstance(so_luong, int)
                    or so_luong <= 0
                ):
                    return jsonify({
                        "success": False,
                        "message": "Thông tin sản phẩm không hợp lệ."
                    }), 400

                cursor.execute("""
                    SELECT
                        sp.GiaBan,
                        ct.SoLuongTon
                    FROM dbo.CHI_TIET_SAN_PHAM ct
                    JOIN dbo.SAN_PHAM sp
                        ON ct.MaSP = sp.MaSP
                    WHERE ct.MaChiTietSP = ?
                      AND sp.TrangThai = N'Dang kinh doanh'
                """, ma_ctsp)

                product = cursor.fetchone()

                if product is None:
                    return jsonify({
                        "success": False,
                        "message": "Sản phẩm không tồn tại."
                    }), 404

                if product.SoLuongTon < so_luong:
                    return jsonify({
                        "success": False,
                        "message": "Sản phẩm không đủ số lượng tồn kho.",
                        "ma_chi_tiet_sp": ma_ctsp
                    }), 400

                don_gia = product.GiaBan
                thanh_tien = don_gia * so_luong

                tong_tien += thanh_tien

                order_items.append((
                    ma_ctsp,
                    so_luong,
                    don_gia,
                    thanh_tien
                ))

            # TAO MA DON HANG
            ma_don_hang = "DH" + uuid.uuid4().hex[:10].upper()

            # LUU DON HANG
            cursor.execute("""
                INSERT INTO dbo.DON_HANG (
                    MaDonHang,
                    MaKH,
                    MaNV,
                    DiaChiGiaoHang,
                    SoDienThoaiNhan,
                    TongTien,
                    GiamGia,
                    ThanhToan,
                    TrangThai
                )
                VALUES (?, ?, ?, ?, ?, ?, 0, ?, N'Chờ xác nhận')
            """,
                ma_don_hang,
                ma_kh,
                ma_nv,
                dia_chi,
                so_dien_thoai,
                tong_tien,
                tong_tien
            )

            # LUU CHI TIET VA CAP NHAT TON KHO
            for item in order_items:

                ma_ctsp, so_luong, don_gia, thanh_tien = item

                cursor.execute("""
                    INSERT INTO dbo.CHI_TIET_DON_HANG (
                        MaDonHang,
                        MaChiTietSP,
                        SoLuong,
                        DonGia,
                        GiamGia,
                        ThanhTien
                    )
                    VALUES (?, ?, ?, ?, 0, ?)
                """,
                    ma_don_hang,
                    ma_ctsp,
                    so_luong,
                    don_gia,
                    thanh_tien
                )
                cursor.execute("""
                        UPDATE dbo.CHI_TIET_SAN_PHAM
                        SET SoLuongTon = SoLuongTon - ?
                        WHERE MaChiTietSP = ?
                        AND SoLuongTon >= ?
                    """, so_luong, ma_ctsp, so_luong)

                if cursor.rowcount != 1:
                    conn.rollback()
                    return jsonify({
                        "success": False,
                        "message": "Số lượng tồn kho đã thay đổi. Vui lòng thử lại."
                    }), 409

            # LUU LICH SU TRANG THAI
            cursor.execute("""
                INSERT INTO dbo.LICH_SU_TRANG_THAI (
                    MaLichSu,
                    MaDonHang,
                    MaNV,
                    TrangThaiCu,
                    TrangThaiMoi,
                    GhiChu
                )
                VALUES (?, ?, ?, NULL, N'Chờ xác nhận',
                        N'Tạo đơn hàng POS')
            """,
                "LS" + uuid.uuid4().hex[:10].upper(),
                ma_don_hang,
                ma_nv
            )

            conn.commit()

            return jsonify({
                "success": True,
                "message": "Tạo đơn hàng thành công.",
                "MaDonHang": ma_don_hang,
                "TongTien": float(tong_tien)
            }), 201

        except Exception as e:
            conn.rollback()

            return jsonify({
                "success": False,
                "message": "Không thể tạo đơn hàng.",
                "error": str(e)
            }), 500

        finally:
            conn.close()

    # 3. ADMIN XEM DANH SACH DON HANG
    @app.route("/admin/orders", methods=["GET"])
    @role_required("admin")
    def get_orders():

        conn = get_connection()

        try:
            cursor = conn.cursor()

            keyword = request.args.get("keyword", "").strip()
            trang_thai = request.args.get("status", "").strip()

            sql = """
                SELECT
                    dh.MaDonHang,
                    kh.HoTen,
                    dh.NgayDat,
                    dh.TongTien,
                    dh.TrangThai,
                    dh.DiaChiGiaoHang
                FROM dbo.DON_HANG dh
                JOIN dbo.KHACH_HANG kh
                    ON dh.MaKH = kh.MaKH
                WHERE (
                    dh.MaDonHang LIKE ?
                    OR kh.HoTen LIKE ?
                )
            """

            params = [f"%{keyword}%", f"%{keyword}%"]

            if trang_thai:
                sql += " AND dh.TrangThai = ?"
                params.append(trang_thai)

            sql += " ORDER BY dh.NgayDat DESC"

            cursor.execute(sql, params)

            orders = [
                {
                    "MaDonHang": row.MaDonHang,
                    "TenKhachHang": row.HoTen,
                    "NgayDat": str(row.NgayDat),
                    "TongTien": float(row.TongTien),
                    "TrangThai": row.TrangThai,
                    "DiaChiGiaoHang": row.DiaChiGiaoHang
                }
                for row in cursor.fetchall()
            ]

            return jsonify({
                "success": True,
                "total": len(orders),
                "orders": orders
            })

        finally:
            conn.close()

    # 4. ADMIN XEM CHI TIET DON HANG
    @app.route("/admin/orders/<ma_don_hang>", methods=["GET"])
    @role_required("admin")
    def get_order_detail(ma_don_hang):

        conn = get_connection()

        try:
            cursor = conn.cursor()

            cursor.execute("""
                SELECT
                    dh.MaDonHang,
                    kh.HoTen,
                    dh.NgayDat,
                    dh.DiaChiGiaoHang,
                    dh.SoDienThoaiNhan,
                    dh.TongTien,
                    dh.GiamGia,
                    dh.ThanhToan,
                    dh.TrangThai
                FROM dbo.DON_HANG dh
                JOIN dbo.KHACH_HANG kh
                    ON dh.MaKH = kh.MaKH
                WHERE dh.MaDonHang = ?
            """, ma_don_hang)

            order = cursor.fetchone()

            if order is None:
                return jsonify({
                    "success": False,
                    "message": "Không tìm thấy đơn hàng."
                }), 404

            cursor.execute("""
                SELECT
                    sp.TenSP,
                    ct.KichCo,
                    ct.MauSac,
                    ctdh.SoLuong,
                    ctdh.DonGia,
                    ctdh.ThanhTien
                FROM dbo.CHI_TIET_DON_HANG ctdh
                JOIN dbo.CHI_TIET_SAN_PHAM ct
                    ON ctdh.MaChiTietSP = ct.MaChiTietSP
                JOIN dbo.SAN_PHAM sp
                    ON ct.MaSP = sp.MaSP
                WHERE ctdh.MaDonHang = ?
            """, ma_don_hang)

            details = [
                {
                    "TenSP": row.TenSP,
                    "KichCo": row.KichCo,
                    "MauSac": row.MauSac,
                    "SoLuong": row.SoLuong,
                    "DonGia": float(row.DonGia),
                    "ThanhTien": float(row.ThanhTien)
                }
                for row in cursor.fetchall()
            ]

            return jsonify({
                "success": True,
                "order": {
                    "MaDonHang": order.MaDonHang,
                    "TenKhachHang": order.HoTen,
                    "NgayDat": str(order.NgayDat),
                    "DiaChiGiaoHang": order.DiaChiGiaoHang,
                    "SoDienThoaiNhan": order.SoDienThoaiNhan,
                    "TongTien": float(order.TongTien),
                    "GiamGia": float(order.GiamGia),
                    "ThanhToan": float(order.ThanhToan),
                    "TrangThai": order.TrangThai
                },
                "details": details
            })

        finally:
            conn.close()
