from datetime import datetime
from decimal import Decimal, InvalidOperation
from flask import Blueprint, jsonify, request

from database import get_connection

order_create_bp = Blueprint("order_create", __name__)

ALLOWED_TRANG_THAI = {
    "Chờ xác nhận",
    "Đã xác nhận",
    "Đang chuẩn bị hàng",
    "Đang giao hàng",
    "Hoàn thành",
    "Đã hủy",
}


def _to_decimal(value, default="0"):
    if value is None or value == "":
        return Decimal(str(default))
    return Decimal(str(value))


@order_create_bp.route("/api/orders", methods=["POST"])
def create_order():
    """
    Tạo đơn hàng mới trên bảng dbo.DON_HANG.
    Kiểm tra sự tồn tại của MaKH (và MaNV nếu có), tính ThanhToan = TongTien - GiamGia,
    sử dụng transaction để đảm bảo an toàn dữ liệu.
    """
    data = request.get_json(silent=True) or {}

    ma_don_hang = (data.get("MaDonHang") or "").strip()
    ma_kh = (data.get("MaKH") or "").strip()
    ma_nv = data.get("MaNV")
    ma_nv = ma_nv.strip() if isinstance(ma_nv, str) and ma_nv.strip() else None

    dia_chi_giao_hang = (data.get("DiaChiGiaoHang") or "").strip()
    so_dien_thoai_nhan = (data.get("SoDienThoaiNhan") or "").strip()
    trang_thai = (data.get("TrangThai") or "Chờ xác nhận").strip()
    ghi_chu = data.get("GhiChu")
    ghi_chu = ghi_chu.strip() if isinstance(ghi_chu, str) and ghi_chu.strip() else None

    ngay_dat_raw = data.get("NgayDat")

    if not ma_don_hang or not ma_kh or not dia_chi_giao_hang or not so_dien_thoai_nhan:
        return jsonify({
            "success": False,
            "message": "Thiếu thông tin bắt buộc: MaDonHang, MaKH, DiaChiGiaoHang, SoDienThoaiNhan."
        }), 400

    if trang_thai not in ALLOWED_TRANG_THAI:
        return jsonify({
            "success": False,
            "message": f"Trạng thái đơn hàng không hợp lệ: {trang_thai}"
        }), 400

    try:
        tong_tien = _to_decimal(data.get("TongTien"), "0")
        giam_gia = _to_decimal(data.get("GiamGia"), "0")
    except InvalidOperation:
        return jsonify({
            "success": False,
            "message": "TongTien và GiamGia phải là số hợp lệ."
        }), 400

    if tong_tien < Decimal("0") or giam_gia < Decimal("0"):
        return jsonify({
            "success": False,
            "message": "TongTien và GiamGia không được nhỏ hơn 0."
        }), 400

    if giam_gia > tong_tien:
        return jsonify({
            "success": False,
            "message": "GiamGia không được lớn hơn TongTien."
        }), 400

    thanh_toan = tong_tien - giam_gia

    if ngay_dat_raw:
        try:
            ngay_dat = datetime.fromisoformat(str(ngay_dat_raw))
        except ValueError:
            return jsonify({
                "success": False,
                "message": "NgayDat không đúng định dạng ISO (VD: 2026-12-07T11:30:00)."
            }), 400
    else:
        ngay_dat = datetime.now()

    conn = None
    cursor = None
    try:
        conn = get_connection()
        cursor = conn.cursor()

        # Kiểm tra trùng mã đơn hàng
        cursor.execute(
            "SELECT 1 FROM dbo.DON_HANG WHERE MaDonHang = ?",
            (ma_don_hang,)
        )
        if cursor.fetchone():
            return jsonify({
                "success": False,
                "message": f"Mã đơn hàng '{ma_don_hang}' đã tồn tại."
            }), 409

        # Kiểm tra khách hàng tồn tại
        cursor.execute(
            "SELECT MaKH, DiaChi, SoDienThoai FROM dbo.KHACH_HANG WHERE MaKH = ?",
            (ma_kh,)
        )
        if not cursor.fetchone():
            return jsonify({
                "success": False,
                "message": f"Không tìm thấy khách hàng có mã '{ma_kh}'."
            }), 404

        # Nếu có MaNV (nhân viên lập/tiếp nhận), kiểm tra tồn tại
        if ma_nv is not None:
            cursor.execute(
                "SELECT 1 FROM dbo.NHAN_VIEN WHERE MaNV = ?",
                (ma_nv,)
            )
            if not cursor.fetchone():
                return jsonify({
                    "success": False,
                    "message": f"Không tìm thấy nhân viên có mã '{ma_nv}'."
                }), 404

        cursor.execute(
            """
            INSERT INTO dbo.DON_HANG (
                MaDonHang,
                MaKH,
                MaNV,
                NgayDat,
                DiaChiGiaoHang,
                SoDienThoaiNhan,
                TongTien,
                GiamGia,
                ThanhToan,
                TrangThai,
                GhiChu
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                ma_don_hang,
                ma_kh,
                ma_nv,
                ngay_dat,
                dia_chi_giao_hang,
                so_dien_thoai_nhan,
                tong_tien,
                giam_gia,
                thanh_toan,
                trang_thai,
                ghi_chu,
            ),
        )

        conn.commit()
        return jsonify({
            "success": True,
            "message": "Tạo đơn hàng mới thành công.",
            "data": {
                "MaDonHang": ma_don_hang,
                "MaKH": ma_kh,
                "MaNV": ma_nv,
                "NgayDat": ngay_dat.isoformat(),
                "DiaChiGiaoHang": dia_chi_giao_hang,
                "SoDienThoaiNhan": so_dien_thoai_nhan,
                "TongTien": str(tong_tien),
                "GiamGia": str(giam_gia),
                "ThanhToan": str(thanh_toan),
                "TrangThai": trang_thai,
                "GhiChu": ghi_chu,
            }
        }), 201

    except Exception as exc:
        if conn is not None:
            conn.rollback()
        return jsonify({
            "success": False,
            "message": "Lỗi khi tạo đơn hàng mới.",
            "error": str(exc),
        }), 500

    finally:
        if cursor is not None:
            cursor.close()
        if conn is not None:
            conn.close()