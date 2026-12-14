
import pyodbc


# ==========================================
# 1. KET NOI SQL SERVER
# ==========================================

def connect_database():
    try:
        conn = pyodbc.connect(
            "DRIVER={ODBC Driver 17 for SQL Server};"
            "SERVER=.\\SQLEXPRESS;"
            "DATABASE=QuanLyCuaHangAoDai;"
            "Trusted_Connection=yes;"
            "TrustServerCertificate=yes;"
        )
        return conn

    except pyodbc.Error as e:
        print("Loi ket noi SQL Server:", e)
        return None


# ==========================================
# 2. HIEN THI DANH SACH LOAI SAN PHAM
# ==========================================

def show_categories(conn):
    cursor = conn.cursor()

    cursor.execute("""
        SELECT MaLoai, TenLoai
        FROM LOAI_SAN_PHAM
        ORDER BY MaLoai
    """)

    categories = cursor.fetchall()

    print("\n========== DANH SACH LOAI SAN PHAM ==========")

    if not categories:
        print("Chua co loai san pham nao!")
        return []

    for category in categories:
        print(f"{category.MaLoai} - {category.TenLoai}")

    return categories


# ==========================================
# 3. THEM SAN PHAM AO DAI
# ==========================================

def add_product(conn):
    cursor = conn.cursor()

    print("\n========== THEM SAN PHAM AO DAI ==========")

    try:
        # Nhap thong tin san pham
        ma_sp = input("Nhap ma san pham: ").strip()
        ten_sp = input("Nhap ten ao dai: ").strip()

        if not ma_sp or not ten_sp:
            print("Ma san pham va ten san pham khong duoc de trong!")
            return

        # Kiem tra ma san pham
        cursor.execute(
            "SELECT MaSP FROM SAN_PHAM WHERE MaSP = ?",
            (ma_sp,)
        )

        if cursor.fetchone():
            print("Ma san pham da ton tai!")
            return

        # Hien thi loai san pham
        categories = show_categories(conn)

        if not categories:
            print("Vui long tao loai san pham truoc!")
            return

        ma_loai = input("\nNhap ma loai san pham: ").strip()

        # Kiem tra ma loai
        if ma_loai not in [c.MaLoai for c in categories]:
            print("Ma loai san pham khong ton tai!")
            return

        chat_lieu = input("Nhap chat lieu: ").strip()
        mo_ta = input("Nhap mo ta: ").strip()

        gia_ban = float(input("Nhap gia ban: "))

        if gia_ban <= 0:
            print("Gia ban phai lon hon 0!")
            return

        # Thong tin chi tiet san pham
        print("\n========== CHI TIET SAN PHAM ==========")

        ma_chi_tiet = input("Nhap ma chi tiet san pham: ").strip()
        kich_co = input("Nhap kich co (S/M/L/XL): ").strip()
        mau_sac = input("Nhap mau sac: ").strip()
        so_luong = int(input("Nhap so luong ton: "))

        if not ma_chi_tiet or not kich_co or not mau_sac:
            print("Thong tin chi tiet khong duoc de trong!")
            return

        if so_luong < 0:
            print("So luong ton khong duoc am!")
            return

        # Kiem tra ma chi tiet
        cursor.execute(
            """
            SELECT MaChiTietSP
            FROM CHI_TIET_SAN_PHAM
            WHERE MaChiTietSP = ?
            """,
            (ma_chi_tiet,)
        )

        if cursor.fetchone():
            print("Ma chi tiet san pham da ton tai!")
            return

        # Them san pham va chi tiet san pham
        cursor.execute("""
            INSERT INTO SAN_PHAM
            (MaSP, TenSP, MaLoai, ChatLieu, MoTa, GiaBan)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (
            ma_sp, ten_sp, ma_loai,
            chat_lieu, mo_ta, gia_ban
        ))

        cursor.execute("""
            INSERT INTO CHI_TIET_SAN_PHAM
            (MaChiTietSP, MaSP, KichCo, MauSac, SoLuongTon)
            VALUES (?, ?, ?, ?, ?)
        """, (
            ma_chi_tiet, ma_sp,
            kich_co, mau_sac, so_luong
        ))

        conn.commit()

        print("\n========================================")
        print("THEM SAN PHAM THANH CONG!")
        print("Ma san pham:", ma_sp)
        print("Ten san pham:", ten_sp)
        print("Gia ban:", gia_ban)
        print("Kich co:", kich_co)
        print("Mau sac:", mau_sac)
        print("So luong ton:", so_luong)
        print("========================================")

    except ValueError:
        conn.rollback()
        print("Loi: Gia ban va so luong phai la so!")

    except pyodbc.Error as e:
        conn.rollback()
        print("Loi khi them san pham:", e)


# ==========================================
# 4. HIEN THI DANH SACH SAN PHAM
# ==========================================

def show_products(conn):
    cursor = conn.cursor()

    cursor.execute("""
        SELECT
            SP.MaSP,
            SP.TenSP,
            LSP.TenLoai,
            SP.ChatLieu,
            SP.GiaBan,
            CT.KichCo,
            CT.MauSac,
            CT.SoLuongTon
        FROM SAN_PHAM SP
        INNER JOIN LOAI_SAN_PHAM LSP
            ON SP.MaLoai = LSP.MaLoai
        INNER JOIN CHI_TIET_SAN_PHAM CT
            ON SP.MaSP = CT.MaSP
        ORDER BY SP.MaSP
    """)

    products = cursor.fetchall()

    print("\n========== DANH SACH SAN PHAM ==========")

    if not products:
        print("Chua co san pham nao!")
        return

    for p in products:
        print("----------------------------------------")
        print("Ma SP:", p.MaSP)
        print("Ten SP:", p.TenSP)
        print("Loai:", p.TenLoai)
        print("Chat lieu:", p.ChatLieu)
        print("Gia ban:", p.GiaBan)
        print("Kich co:", p.KichCo)
        print("Mau sac:", p.MauSac)
        print("So luong ton:", p.SoLuongTon)


# ==========================================
# 5. CHUONG TRINH CHINH
# ==========================================

def main():
    conn = connect_database()

    if conn is None:
        return

    while True:
        print("\n========================================")
        print("    QUAN LY CUA HANG AO DAI")
        print("========================================")
        print("1. Them san pham ao dai")
        print("2. Xem danh sach san pham")
        print("0. Thoat")
        print("========================================")

        choice = input("Nhap lua chon: ").strip()

        if choice == "1":
            add_product(conn)

        elif choice == "2":
            show_products(conn)

        elif choice == "0":
            print("Da thoat chuong trinh!")
            break

        else:
            print("Lua chon khong hop le!")

    conn.close()


if __name__ == "__main__":
    main()
