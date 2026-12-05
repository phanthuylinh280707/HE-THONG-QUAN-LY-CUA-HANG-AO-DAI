
import pyodbc
from datetime import datetime
import uuid


# ==========================================
# 1. KET NOI SQL SERVER
# ==========================================

def ket_noi_database():
    connection_string = (
        "DRIVER={ODBC Driver 18 for SQL Server};"
        r"SERVER=.\SQLEXPRESS;"
        "DATABASE=QuanLyCuaHangAoDai;"
        "Trusted_Connection=yes;"
        "TrustServerCertificate=yes;"
    )

    try:
        conn = pyodbc.connect(connection_string)
        print("\nKet noi SQL Server thanh cong!")
        return conn

    except pyodbc.Error as e:
        print("\nLoi ket noi database:", e)
        return None

# ==========================================
# 2. KIEM TRA KHACH HANG
# ==========================================

def kiem_tra_khach_hang(cursor, ma_kh):
    cursor.execute("""
        SELECT MaKH, HoTen, SoDienThoai, DiaChi
        FROM KHACH_HANG
        WHERE MaKH = ?
    """, (ma_kh,))

    return cursor.fetchone()


# ==========================================
# 3. HIEN THI SAN PHAM
# ==========================================

def hien_thi_san_pham(cursor):
    cursor.execute("""
        SELECT
            ct.MaChiTietSP,
            sp.TenSP,
            ct.KichCo,
            ct.MauSac,
            sp.GiaBan,
            ct.SoLuongTon
        FROM CHI_TIET_SAN_PHAM ct
        INNER JOIN SAN_PHAM sp
            ON ct.MaSP = sp.MaSP
        WHERE sp.TrangThai = N'Dang kinh doanh'
        ORDER BY sp.TenSP
    """)

    danh_sach = cursor.fetchall()

    print("\n========== DANH SACH SAN PHAM ==========")
    print(
        "{:<15} {:<25} {:<10} {:<15} {:<15} {:<10}".format(
            "Ma CTSP", "Ten san pham", "Kich co",
            "Mau sac", "Gia ban", "Ton kho"
        )
    )

    for sp in danh_sach:
        print(
            "{:<15} {:<25} {:<10} {:<15} {:<15,.0f} {:<10}".format(
                sp.MaChiTietSP,
                sp.TenSP[:24],
                sp.KichCo,
                sp.MauSac,
                sp.GiaBan,
                sp.SoLuongTon
            )
        )

    return danh_sach


# ==========================================
# 4. TAO MA DON HANG
# ==========================================

def tao_ma_don_hang():
    return "DH" + uuid.uuid4().hex[:18].upper()


# ==========================================
# 5. TAO DON HANG MOI
# ==========================================

def tao_don_hang(conn):
    cursor = conn.cursor()

    try:
        print("\n========== TAO DON HANG MOI ==========")

        # Nhap ma khach hang
        ma_kh = input("Nhap ma khach hang: ").strip()

        khach_hang = kiem_tra_khach_hang(cursor, ma_kh)

        if khach_hang is None:
            print("Khong tim thay khach hang!")
            return

        print("\nThong tin khach hang:")
        print("Ma khach hang:", khach_hang.MaKH)
        print("Ho ten:", khach_hang.HoTen)
        print("So dien thoai:", khach_hang.SoDienThoai)

        # Nhap thong tin giao hang
        dia_chi = input(
            "\nNhap dia chi giao hang (Enter de dung dia chi khach hang): "
        ).strip()

        if not dia_chi:
            dia_chi = khach_hang.DiaChi

        if not dia_chi:
            print("Khach hang chua co dia chi giao hang!")
            return

        so_dien_thoai = input(
            "Nhap SDT nhan hang (Enter de dung SDT khach hang): "
        ).strip()

        if not so_dien_thoai:
            so_dien_thoai = khach_hang.SoDienThoai

        if not so_dien_thoai:
            print("Chua co so dien thoai nhan hang!")
            return

        # Hien thi danh sach san pham
        danh_sach = hien_thi_san_pham(cursor)

        if not danh_sach:
            print("Chua co san pham trong cua hang!")
            return

        gio_hang = {}

        # Chon san pham
        while True:
            print("\nNhap 0 de ket thuc chon san pham.")

            ma_ctsp = input("Nhap ma chi tiet san pham: ").strip()

            if ma_ctsp == "0":
                break

            cursor.execute("""
                SELECT
                    ct.MaChiTietSP,
                    sp.TenSP,
                    sp.GiaBan,
                    ct.SoLuongTon
                FROM CHI_TIET_SAN_PHAM ct
                INNER JOIN SAN_PHAM sp
                    ON ct.MaSP = sp.MaSP
                WHERE ct.MaChiTietSP = ?
                    AND sp.TrangThai = N'Dang kinh doanh'
            """, (ma_ctsp,))

            san_pham = cursor.fetchone()

            if san_pham is None:
                print("Ma san pham khong ton tai!")
                continue

            if san_pham.SoLuongTon <= 0:
                print("San pham da het hang!")
                continue

            try:
                so_luong = int(input("Nhap so luong mua: "))

                if so_luong <= 0:
                    print("So luong phai lon hon 0!")
                    continue

                so_luong_cu = gio_hang.get(
                    ma_ctsp, {}
                ).get("so_luong", 0)

                if so_luong_cu + so_luong > san_pham.SoLuongTon:
                    print("So luong vuot qua ton kho!")
                    continue

                if ma_ctsp not in gio_hang:
                    gio_hang[ma_ctsp] = {
                        "ten_sp": san_pham.TenSP,
                        "so_luong": 0,
                        "don_gia": san_pham.GiaBan
                    }

                gio_hang[ma_ctsp]["so_luong"] += so_luong

                print("Da them san pham vao gio hang!")

            except ValueError:
                print("Vui long nhap so nguyen!")

        if not gio_hang:
            print("Don hang chua co san pham!")
            return

        # Tinh tong tien
        tong_tien = sum(
            item["so_luong"] * item["don_gia"]
            for item in gio_hang.values()
        )

        # Hien thi don hang
        print("\n========== THONG TIN DON HANG ==========")

        for ma_ctsp, item in gio_hang.items():
            thanh_tien = item["so_luong"] * item["don_gia"]

            print("\nMa san pham:", ma_ctsp)
            print("Ten san pham:", item["ten_sp"])
            print("So luong:", item["so_luong"])
            print("Don gia:", f"{item['don_gia']:,.0f} VND")
            print("Thanh tien:", f"{thanh_tien:,.0f} VND")

        print("\nTong tien:", f"{tong_tien:,.0f} VND")

        xac_nhan = input(
            "\nXac nhan tao don hang? (Y/N): "
        ).strip().upper()

        if xac_nhan != "Y":
            print("Da huy tao don hang!")
            return

        # Kiem tra lai ton kho trong giao dich
        for ma_ctsp, item in gio_hang.items():

            cursor.execute("""
                SELECT SoLuongTon
                FROM CHI_TIET_SAN_PHAM WITH (UPDLOCK, ROWLOCK)
                WHERE MaChiTietSP = ?
            """, (ma_ctsp,))

            ton_kho = cursor.fetchone()

            if ton_kho is None or ton_kho.SoLuongTon < item["so_luong"]:
                raise Exception(
                    f"San pham {ma_ctsp} khong du ton kho!"
                )

        # Tao ma don hang
        ma_dh = tao_ma_don_hang()

        # Luu don hang
        cursor.execute("""
            INSERT INTO DON_HANG (
                MaDonHang,
                MaKH,
                NgayDat,
                DiaChiGiaoHang,
                SoDienThoaiNhan,
                TongTien,
                GiamGia,
                ThanhToan,
                TrangThai
            )
            VALUES (
                ?, ?, ?, ?, ?, ?, 0, 0, N'Chờ xác nhận'
            )
        """, (
            ma_dh,
            ma_kh,
            datetime.now(),
            dia_chi,
            so_dien_thoai,
            tong_tien
        ))

        # Luu chi tiet don hang va cap nhat ton kho
        for ma_ctsp, item in gio_hang.items():

            so_luong = item["so_luong"]
            don_gia = item["don_gia"]
            thanh_tien = so_luong * don_gia

            cursor.execute("""
                INSERT INTO CHI_TIET_DON_HANG (
                    MaDonHang,
                    MaChiTietSP,
                    SoLuong,
                    DonGia,
                    GiamGia,
                    ThanhTien
                )
                VALUES (?, ?, ?, ?, 0, ?)
            """, (
                ma_dh,
                ma_ctsp,
                so_luong,
                don_gia,
                thanh_tien
            ))

            cursor.execute("""
                UPDATE CHI_TIET_SAN_PHAM
                SET SoLuongTon = SoLuongTon - ?
                WHERE MaChiTietSP = ?
            """, (so_luong, ma_ctsp))

        # Luu lich su trang thai
        ma_ls = "LS" + uuid.uuid4().hex[:18].upper()

        cursor.execute("""
            INSERT INTO LICH_SU_TRANG_THAI (
                MaLichSu,
                MaDonHang,
                TrangThaiCu,
                TrangThaiMoi,
                GhiChu
            )
            VALUES (?, ?, NULL, N'Chờ xác nhận', N'Tao don hang moi')
        """, (ma_ls, ma_dh))

        # Luu thong tin thanh toan
        ma_tt = "TT" + uuid.uuid4().hex[:18].upper()

        cursor.execute("""
            INSERT INTO THANH_TOAN (
                MaThanhToan,
                MaDonHang,
                PhuongThuc,
                SoTien,
                TrangThai
            )
            VALUES (
                ?, ?, N'Thanh toan khi nhan hang', ?,
                N'Chua thanh toan'
            )
        """, (ma_tt, ma_dh, tong_tien))

        # Hoan tat giao dich
        conn.commit()

        print("\n========== TAO DON HANG THANH CONG ==========")
        print("Ma don hang:", ma_dh)
        print("Ma khach hang:", ma_kh)
        print("Ten khach hang:", khach_hang.HoTen)
        print("Dia chi giao hang:", dia_chi)
        print("So dien thoai:", so_dien_thoai)
        print("Tong tien:", f"{tong_tien:,.0f} VND")
        print("Trang thai: Cho xac nhan")
        print("Trang thai thanh toan: Chua thanh toan")

    except Exception as e:
        conn.rollback()
        print("\nKhong the tao don hang:", e)
        print("Da huy cac thay doi trong giao dich.")

    finally:
        cursor.close()


# ==========================================
# 6. CHUONG TRINH CHINH
# ==========================================

def main():
    conn = ket_noi_database()

    if conn is None:
        return

    try:
        while True:
            print("\n================================")
            print("   QUAN LY CUA HANG AO DAI")
            print("================================")
            print("1. Tao don hang moi")
            print("0. Thoat")
            print("================================")

            lua_chon = input("Nhap lua chon: ").strip()

            if lua_chon == "1":
                tao_don_hang(conn)

            elif lua_chon == "0":
                print("Da thoat chuong trinh!")
                break

            else:
                print("Lua chon khong hop le!")

    finally:
        conn.close()


if __name__ == "__main__":
    main()
