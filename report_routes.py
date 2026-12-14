from datetime import date
from flask import Blueprint, jsonify, render_template_string, request
import pyodbc

report_bp = Blueprint("report_bp", __name__)

# Nếu chạy bị báo lỗi không kết nối được SQL Server, đổi "localhost\\SQLEXPRESS" thành "localhost"
DB_CONFIG = {
    "driver": "{ODBC Driver 17 for SQL Server}",
    "server": "localhost\\SQLEXPRESS",
    "database": "QuanLyCuaHangAoDai",
    "trusted_connection": "yes",
}


def get_db_connection():
    conn_str = (
        f"DRIVER={DB_CONFIG['driver']};"
        f"SERVER={DB_CONFIG['server']};"
        f"DATABASE={DB_CONFIG['database']};"
        f"Trusted_Connection={DB_CONFIG['trusted_connection']};"
    )
    return pyodbc.connect(conn_str)


def _parse_date_range():
    today_str = date.today().strftime("%Y-%m-%d")
    first_of_month = date.today().replace(day=1).strftime("%Y-%m-%d")
    tu_ngay = request.args.get("tu_ngay") or first_of_month
    den_ngay = request.args.get("den_ngay") or today_str
    return tu_ngay, den_ngay, f"{tu_ngay} 00:00:00", f"{den_ngay} 23:59:59.9999999"


def query_revenue_by_day(start_dt, end_dt):
    sql = """
        SELECT
            CAST(dh.NgayDat AS DATE) AS Ngay,
            COUNT(DISTINCT dh.MaDonHang) AS SoDonHoanThanh,
            COALESCE(SUM(tt.SoTien), 0) AS DoanhThu
        FROM dbo.DON_HANG dh
        INNER JOIN dbo.THANH_TOAN tt
            ON dh.MaDonHang = tt.MaDonHang
        WHERE dh.TrangThai = N'Hoàn thành'
          AND dh.TrangThai <> N'Đã hủy'
          AND tt.TrangThai = N'Đã thanh toán'
          AND dh.NgayDat >= ?
          AND dh.NgayDat <= ?
        GROUP BY CAST(dh.NgayDat AS DATE)
        ORDER BY Ngay DESC;
    """
    with get_db_connection() as conn:
        cur = conn.cursor()
        cur.execute(sql, (start_dt, end_dt))
        return [
            {
                "ngay": str(row.Ngay),
                "so_don_hoan_thanh": int(row.SoDonHoanThanh),
                "doanh_thu": float(row.DoanhThu),
            }
            for row in cur.fetchall()
        ]


def query_revenue_by_month(start_dt, end_dt):
    sql = """
        SELECT
            YEAR(dh.NgayDat) AS Nam,
            MONTH(dh.NgayDat) AS Thang,
            COUNT(DISTINCT dh.MaDonHang) AS SoDonHoanThanh,
            COALESCE(SUM(tt.SoTien), 0) AS DoanhThu
        FROM dbo.DON_HANG dh
        INNER JOIN dbo.THANH_TOAN tt
            ON dh.MaDonHang = tt.MaDonHang
        WHERE dh.TrangThai = N'Hoàn thành'
          AND dh.TrangThai <> N'Đã hủy'
          AND tt.TrangThai = N'Đã thanh toán'
          AND dh.NgayDat >= ?
          AND dh.NgayDat <= ?
        GROUP BY YEAR(dh.NgayDat), MONTH(dh.NgayDat)
        ORDER BY Nam DESC, Thang DESC;
    """
    with get_db_connection() as conn:
        cur = conn.cursor()
        cur.execute(sql, (start_dt, end_dt))
        return [
            {
                "nam": int(row.Nam),
                "thang": int(row.Thang),
                "so_don_hoan_thanh": int(row.SoDonHoanThanh),
                "doanh_thu": float(row.DoanhThu),
            }
            for row in cur.fetchall()
        ]


def query_order_stats(start_dt, end_dt):
    sql = """
        SELECT
            COUNT(*) AS TongDonHang,
            SUM(CASE WHEN TrangThai = N'Hoàn thành' THEN 1 ELSE 0 END) AS DonHoanThanh,
            SUM(CASE WHEN TrangThai = N'Đã hủy' THEN 1 ELSE 0 END) AS DonDaHuy,
            SUM(CASE WHEN TrangThai NOT IN (N'Hoàn thành', N'Đã hủy') THEN 1 ELSE 0 END) AS DonDangXuLy
        FROM dbo.DON_HANG
        WHERE NgayDat >= ?
          AND NgayDat <= ?;
    """
    with get_db_connection() as conn:
        cur = conn.cursor()
        cur.execute(sql, (start_dt, end_dt))
        row = cur.fetchone()
        return {
            "tong_don_hang": int(row.TongDonHang or 0),
            "don_hoan_thanh": int(row.DonHoanThanh or 0),
            "don_da_huy": int(row.DonDaHuy or 0),
            "don_dang_xu_ly": int(row.DonDangXuLy or 0),
        }


def query_top_products(start_dt, end_dt, limit=10):
    sql = """
        SELECT TOP (?)
            sp.MaSP,
            sp.TenSP,
            ctsp.MaChiTietSP,
            ctsp.MauSac,
            ctsp.KichCo,
            COALESCE(SUM(ctdh.SoLuong), 0) AS SoLuongBan,
            COALESCE(SUM(ctdh.ThanhTien), 0) AS DoanhThuSanPham
        FROM dbo.CHI_TIET_DON_HANG ctdh
        INNER JOIN dbo.DON_HANG dh
            ON ctdh.MaDonHang = dh.MaDonHang
        INNER JOIN dbo.CHI_TIET_SAN_PHAM ctsp
            ON ctdh.MaChiTietSP = ctsp.MaChiTietSP
        INNER JOIN dbo.SAN_PHAM sp
            ON ctsp.MaSP = sp.MaSP
        WHERE dh.TrangThai <> N'Đã hủy'
          AND dh.NgayDat >= ?
          AND dh.NgayDat <= ?
        GROUP BY
            sp.MaSP, sp.TenSP, ctsp.MaChiTietSP, ctsp.MauSac, ctsp.KichCo
        ORDER BY SoLuongBan DESC, DoanhThuSanPham DESC;
    """
    with get_db_connection() as conn:
        cur = conn.cursor()
        cur.execute(sql, (limit, start_dt, end_dt))
        return [
            {
                "ma_sp": row.MaSP,
                "ten_sp": row.TenSP,
                "ma_chi_tiet_sp": row.MaChiTietSP,
                "mau_sac": row.MauSac,
                "kich_co": row.KichCo,
                "so_luong_ban": int(row.SoLuongBan),
                "doanh_thu_san_pham": float(row.DoanhThuSanPham),
            }
            for row in cur.fetchall()
        ]


@report_bp.route("/api/bao-cao/doanh-thu", methods=["GET"])
def api_doanh_thu():
    tu_ngay, den_ngay, start_dt, end_dt = _parse_date_range()
    try:
        return jsonify({
            "tu_ngay": tu_ngay,
            "den_ngay": den_ngay,
            "theo_ngay": query_revenue_by_day(start_dt, end_dt),
            "theo_thang": query_revenue_by_month(start_dt, end_dt),
        })
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


@report_bp.route("/api/thong-ke/don-hang-san-pham", methods=["GET"])
def api_thong_ke_don_hang_san_pham():
    tu_ngay, den_ngay, start_dt, end_dt = _parse_date_range()
    limit = int(request.args.get("limit", 10))
    try:
        return jsonify({
            "tu_ngay": tu_ngay,
            "den_ngay": den_ngay,
            "thong_ke_don_hang": query_order_stats(start_dt, end_dt),
            "san_pham_ban_chay": query_top_products(start_dt, end_dt, limit=limit),
        })
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


HTML_TEMPLATE = """
<!doctype html>
<html lang="vi">
<head>
  <meta charset="utf-8">
  <title>Báo cáo & Thống kê - Cửa hàng Áo dài</title>
  <style>
    body { font-family: Arial, sans-serif; margin: 24px; max-width: 1000px; }
    table { border-collapse: collapse; width: 100%; margin: 12px 0 24px; }
    th, td { border: 1px solid #ccc; padding: 8px; text-align: left; }
    th { background: #f4f4f4; }
    .cards { display: flex; gap: 16px; margin: 16px 0; }
    .card { border: 1px solid #ddd; padding: 12px 16px; border-radius: 6px; flex: 1; }
  </style>
</head>
<body>
  <h2>Báo cáo doanh thu & Thống kê đơn hàng, sản phẩm</h2>
  <form method="get">
    Từ ngày: <input type="date" name="tu_ngay" value="{{ tu_ngay }}">
    Đến ngày: <input type="date" name="den_ngay" value="{{ den_ngay }}">
    <button type="submit">Lọc</button>
  </form>

  <div class="cards">
    <div class="card"><b>Tổng đơn hàng:</b> {{ stats.tong_don_hang }}</div>
    <div class="card"><b>Hoàn thành:</b> {{ stats.don_hoan_thanh }}</div>
    <div class="card"><b>Đang xử lý:</b> {{ stats.don_dang_xu_ly }}</div>
    <div class="card"><b>Đã hủy:</b> {{ stats.don_da_huy }}</div>
  </div>

  <h3>1. Doanh thu theo ngày (N1HTQLCHAD-23)</h3>
  <table>
    <tr><th>Ngày</th><th>Số đơn hoàn thành</th><th>Doanh thu (VNĐ)</th></tr>
    {% for r in by_day %}
    <tr><td>{{ r.ngay }}</td><td>{{ r.so_don_hoan_thanh }}</td><td>{{ "{:,.0f}".format(r.doanh_thu) }}</td></tr>
    {% else %}
    <tr><td colspan="3">Chưa có dữ liệu</td></tr>
    {% endfor %}
  </table>

  <h3>2. Doanh thu theo tháng (N1HTQLCHAD-23)</h3>
  <table>
    <tr><th>Tháng/Năm</th><th>Số đơn hoàn thành</th><th>Doanh thu (VNĐ)</th></tr>
    {% for r in by_month %}
    <tr><td>{{ "%02d/%d"|format(r.thang, r.nam) }}</td><td>{{ r.so_don_hoan_thanh }}</td><td>{{ "{:,.0f}".format(r.doanh_thu) }}</td></tr>
    {% else %}
    <tr><td colspan="3">Chưa có dữ liệu</td></tr>
    {% endfor %}
  </table>

  <h3>3. Sản phẩm bán chạy (N1HTQLCHAD-24)</h3>
  <table>
    <tr><th>Mã SP</th><th>Tên sản phẩm</th><th>Màu / Size</th><th>SL bán</th><th>Doanh thu SP (VNĐ)</th></tr>
    {% for p in top_products %}
    <tr>
      <td>{{ p.ma_sp }}</td>
      <td>{{ p.ten_sp }}</td>
      <td>{{ p.mau_sac }} / {{ p.kich_co }}</td>
      <td>{{ p.so_luong_ban }}</td>
      <td>{{ "{:,.0f}".format(p.doanh_thu_san_pham) }}</td>
    </tr>
    {% else %}
    <tr><td colspan="5">Chưa có dữ liệu</td></tr>
    {% endfor %}
  </table>
</body>
</html>
"""


@report_bp.route("/bao-cao-thong-ke", methods=["GET"])
def page_bao_cao_thong_ke():
    tu_ngay, den_ngay, start_dt, end_dt = _parse_date_range()
    try:
        stats = query_order_stats(start_dt, end_dt)
        by_day = query_revenue_by_day(start_dt, end_dt)
        by_month = query_revenue_by_month(start_dt, end_dt)
        top_products = query_top_products(start_dt, end_dt)
        error = None
    except Exception as exc:
        stats = {"tong_don_hang": 0, "don_hoan_thanh": 0, "don_da_huy": 0, "don_dang_xu_ly": 0}
        by_day = []
        by_month = []
        top_products = []
        error = str(exc)

    if error:
        return f"<h3>Lỗi kết nối/truy vấn CSDL:</h3><pre>{error}</pre>", 500

    return render_template_string(
        HTML_TEMPLATE,
        tu_ngay=tu_ngay,
        den_ngay=den_ngay,
        stats=stats,
        by_day=by_day,
        by_month=by_month,
        top_products=top_products,
    )


if __name__ == "__main__":
    from flask import Flask

    test_app = Flask(__name__)
    test_app.register_blueprint(report_bp)
    test_app.run(debug=True, port=5001)