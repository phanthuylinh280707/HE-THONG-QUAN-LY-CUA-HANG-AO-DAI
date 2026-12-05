
import pyodbc


# ==========================================
# 1. KET NOI SQL SERVER
# ==========================================

SERVER = r".\SQLEXPRESS"
DATABASE = "QuanLyCuaHangAoDai"

def ket_noi_database():
    try:
        connection = pyodbc.connect(
            "DRIVER={ODBC Driver 17 for SQL Server};"
            f"SERVER={SERVER};"
            f"DATABASE={DATABASE};"
            "Trusted_Connection=yes;"
        )
        return connection

    except pyodbc.Error as e:
        print("Loi ket noi SQL Server:", e)
        return None


# ==========================================
# 2. TIM KIEM KHACH HANG
# ==========================================

def tim_kiem_khach_hang():
    conn = ket_noi_database()

    if conn is None:
        return

    tu_khoa = input("Nhap ma KH, ho ten hoac SDT: ").strip()

    if not tu_khoa:
        print("Vui long nhap thong tin tim kiem!")
        conn.close()
        return

    cursor = conn.cursor()

    sql = """
        SELECT MaKH, HoTen, SoDienThoai, Email, DiaChi
        FROM KHACH_HANG
        WHERE MaKH LIKE ?
           OR HoTen LIKE ?
           OR SoDienThoai LIKE ?
        ORDER BY HoTen
    """

    gia_tri = f"%{tu_khoa}%"

    cursor.execute(sql, (gia_tri, gia_tri, gia_tri))
    danh_sach = cursor.fetchall()

    if not danh_sach:
        print("\nKhong tim thay khach hang!")
        conn.close()
        return

    print("\n========== DANH SACH KHACH HANG ==========")

    for i, kh in enumerate(danh_sach, 1):
        print(f"\n{i}. Ma KH: {kh.MaKH}")
        print(f"   Ho ten: {kh.HoTen}")
        print(f"   SDT: {kh.SoDienThoai}")
        print(f"   Email: {kh.Email}")
        print(f"   Dia chi: {kh.DiaChi}")

    if len(danh_sach) == 1:
        khach_hang = danh_sach[0]
    else:
        try:
            lua_chon = int(input("\nChon khach hang can xem (0 de huy): "))

            if lua_chon == 0:
                conn.close()
                return

            if lua_chon < 1 or lua_chon > len(danh_sach):
                print("Lua chon khong hop le!")
                conn.close()
                return

            khach_hang = danh_sach[lua_chon - 1]

        except ValueError:
            print("Vui long nhap so!")
            conn.close()
            return

    xem_lich_su_mua_hang(conn, khach_hang)


# ==========================================
# 3. XEM LICH SU MUA HANG
# ==========================================

def xem_lich_su_mua_hang(conn, khach_hang):

    cursor = conn.cursor()

    print("\n========== LICH SU MUA HANG ==========")
    print("Ma khach hang:", khach_hang.MaKH)
    print("Ho ten:", khach_hang.HoTen)
    print("So dien thoai:", khach_hang.SoDienThoai)

    sql = """
        SELECT
            MaDonHang,
            NgayDat,
            TongTien,
            GiamGia,
            ThanhToan,
            TrangThai
        FROM DON_HANG
        WHERE MaKH = ?
        ORDER BY NgayDat DESC
    """

    cursor.execute(sql, (khach_hang.MaKH,))
    danh_sach_don = cursor.fetchall()

    if not danh_sach_don:
        print("\nKhach hang chua co lich su mua hang.")
        conn.close()
        return

    for i, don in enumerate(danh_sach_don, 1):
        print(f"\n---------- DON HANG {i} ----------")
        print("Ma don hang:", don.MaDonHang)
        print("Ngay dat:", don.NgayDat)
        print("Tong tien:", f"{don.TongTien:,.0f} VND")
        print("Giam gia:", f"{don.GiamGia:,.0f} VND")
        print("Thanh toan:", f"{don.ThanhToan:,.0f} VND")
        print("Trang thai:", don.TrangThai)

    while True:
        ma_don = input(
            "\nNhap ma don hang de xem chi tiet (0 de quay lai): "
        ).strip()

        if ma_don == "0":
            break

        don_hang = next(
            (don for don in danh_sach_don
             if don.MaDonHang == ma_don),
            None
        )

        if don_hang is None:
            print("Ma don hang khong ton tai trong lich su khach hang!")
            continue

        xem_chi_tiet_don_hang(cursor, ma_don)


# ==========================================
# 4. XEM CHI TIET DON HANG
# ==========================================

def xem_chi_tiet_don_hang(cursor, ma_don):

    print("\n========== CHI TIET DON HANG ==========")
    print("Ma don hang:", ma_don)

    sql = """
        SELECT
            SP.MaSP,
            SP.TenSP,
            CTSP.KichCo,
            CTSP.MauSac,
            CT.SoLuong,
            CT.DonGia,
            CT.GiamGia,
            CT.ThanhTien
        FROM CHI_TIET_DON_HANG CT
        JOIN CHI_TIET_SAN_PHAM CTSP
            ON CT.MaChiTietSP = CTSP.MaChiTietSP
        JOIN SAN_PHAM SP
            ON CTSP.MaSP = SP.MaSP
        WHERE CT.MaDonHang = ?
    """

    cursor.execute(sql, (ma_don,))
    danh_sach = cursor.fetchall()

    if not danh_sach:
        print("Don hang chua co chi tiet san pham.")
        return

    for i, sp in enumerate(danh_sach, 1):
        print(f"\nSan pham {i}:")
        print("Ma san pham:", sp.MaSP)
        print("Ten san pham:", sp.TenSP)
        print("Kich co:", sp.KichCo)
        print("Mau sac:", sp.MauSac)
        print("So luong:", sp.SoLuong)
        print("Don gia:", f"{sp.DonGia:,.0f} VND")
        print("Giam gia:", f"{sp.GiamGia:,.0f} VND")
        print("Thanh tien:", f"{sp.ThanhTien:,.0f} VND")

    xem_lich_su_trang_thai(cursor, ma_don)


# ==========================================
# 5. XEM LICH SU TRANG THAI DON HANG
# ==========================================

def xem_lich_su_trang_thai(cursor, ma_don):

    print("\n========== LICH SU TRANG THAI ==========")

    sql = """
        SELECT
            TrangThaiCu,
            TrangThaiMoi,
            ThoiGianCapNhat,
            GhiChu
        FROM LICH_SU_TRANG_THAI
        WHERE MaDonHang = ?
        ORDER BY ThoiGianCapNhat ASC
    """

    cursor.execute(sql, (ma_don,))
    danh_sach = cursor.fetchall()

    if not danh_sach:
        print("Chua co lich su thay doi trang thai.")
        return

    for i, ls in enumerate(danh_sach, 1):
        print(f"\nLan cap nhat {i}:")
        print("Trang thai cu:", ls.TrangThaiCu)
        print("Trang thai moi:", ls.TrangThaiMoi)
        print("Thoi gian:", ls.ThoiGianCapNhat)
        print("Ghi chu:", ls.GhiChu)


# ==========================================
# 6. CHUONG TRINH CHINH
# ==========================================

def main():

    while True:
        print("\n========================================")
        print("    TIM KIEM VA XEM LICH SU MUA HANG")
        print("========================================")
        print("1. Tim kiem va xem lich su mua hang")
        print("0. Thoat")
        print("========================================")

        lua_chon = input("Nhap lua chon: ").strip()

        if lua_chon == "1":
            tim_kiem_khach_hang()

        elif lua_chon == "0":
            print("Da thoat chuong trinh!")
            break

        else:
            print("Lua chon khong hop le!")


if __name__ == "__main__":
    main()
