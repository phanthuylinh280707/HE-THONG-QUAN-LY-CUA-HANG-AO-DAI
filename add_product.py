
import sqlite3
from decimal import Decimal, InvalidOperation


# ==============================
# 1. KET NOI DATABASE
# ==============================

def ket_noi_database():
    try:
        conn = sqlite3.connect("aodai_dev.db")
        return conn
    except sqlite3.Error as e:
        print("Loi ket noi database:", e)
        return None


# ==============================
# 2. TAO BANG SAN PHAM
# ==============================

def tao_bang_san_pham():
    conn = ket_noi_database()

    if conn is None:
        return

    try:
        cursor = conn.cursor()

        sql = """
            CREATE TABLE IF NOT EXISTS SanPham (
                MaSanPham TEXT PRIMARY KEY,
                TenSanPham TEXT NOT NULL,
                LoaiAoDai TEXT NOT NULL,
                ChatLieu TEXT,
                MauSac TEXT,
                KichThuoc TEXT,
                GiaBan NUMERIC NOT NULL,
                SoLuong INTEGER NOT NULL,
                MoTa TEXT
            )
        """

        cursor.execute(sql)
        conn.commit()

    except sqlite3.Error as e:
        print("Loi tao bang:", e)

    finally:
        conn.close()


# ==============================
# 3. NHAP THONG TIN SAN PHAM
# ==============================

def nhap_thong_tin_san_pham():

    print("\n========== THEM SAN PHAM AO DAI ==========")

    ma_sp = input("Nhap ma san pham: ").strip()
    ten_sp = input("Nhap ten ao dai: ").strip()
    loai_sp = input("Nhap loai ao dai: ").strip()
    chat_lieu = input("Nhap chat lieu: ").strip()
    mau_sac = input("Nhap mau sac: ").strip()
    kich_thuoc = input("Nhap kich thuoc: ").strip()

    while True:
        try:
            gia_ban = Decimal(input("Nhap gia ban: ").strip())

            if not gia_ban.is_finite() or gia_ban <= 0:
                print("Gia ban phai la so duong!")
                continue

            break

        except InvalidOperation:
            print("Gia ban khong hop le! Hay nhap lai.")

    while True:
        try:
            so_luong = int(input("Nhap so luong: ").strip())

            if so_luong < 0:
                print("So luong khong duoc am!")
                continue

            break

        except ValueError:
            print("So luong phai la so nguyen!")

    mo_ta = input("Nhap mo ta san pham: ").strip()

    if not ma_sp or not ten_sp or not loai_sp:
        print("Ma san pham, ten san pham va loai ao dai khong duoc de trong!")
        return None

    return (
        ma_sp, ten_sp, loai_sp, chat_lieu,
        mau_sac, kich_thuoc, str(gia_ban),
        so_luong, mo_ta
    )


# ==============================
# 4. THEM SAN PHAM VAO DATABASE
# ==============================

def them_san_pham():

    san_pham = nhap_thong_tin_san_pham()

    if san_pham is None:
        print("Khong the them san pham!")
        return

    conn = ket_noi_database()

    if conn is None:
        return

    try:
        cursor = conn.cursor()

        sql = """
            INSERT INTO SanPham
            (
                MaSanPham, TenSanPham, LoaiAoDai,
                ChatLieu, MauSac, KichThuoc,
                GiaBan, SoLuong, MoTa
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """

        cursor.execute(sql, san_pham)
        conn.commit()

        print("\nTHEM SAN PHAM THANH CONG!")
        print("Ma san pham:", san_pham[0])
        print("Ten san pham:", san_pham[1])

    except sqlite3.IntegrityError:
        conn.rollback()
        print("Ma san pham da ton tai! Vui long nhap ma khac.")

    except sqlite3.Error as e:
        conn.rollback()
        print("Loi khi them san pham:", e)

    finally:
        conn.close()


# ==============================
# 5. XEM DANH SACH SAN PHAM
# ==============================

def xem_san_pham():

    conn = ket_noi_database()

    if conn is None:
        return

    try:
        cursor = conn.cursor()

        cursor.execute("SELECT * FROM SanPham")

        danh_sach = cursor.fetchall()

        if not danh_sach:
            print("Chua co san pham nao!")

        else:
            print("\n========== DANH SACH SAN PHAM ==========")

            for sp in danh_sach:
                print("Ma san pham:", sp[0])
                print("Ten san pham:", sp[1])
                print("Loai ao dai:", sp[2])
                print("Chat lieu:", sp[3])
                print("Mau sac:", sp[4])
                print("Kich thuoc:", sp[5])
                print("Gia ban:", sp[6])
                print("So luong:", sp[7])
                print("Mo ta:", sp[8])
                print("--------------------------------")

    except sqlite3.Error as e:
        print("Loi khi xem san pham:", e)

    finally:
        conn.close()


# ==============================
# 6. CHUONG TRINH CHINH
# ==============================

if __name__ == "__main__":

    tao_bang_san_pham()

    while True:

        print("\n========== QUAN LY CUA HANG AO DAI ==========")
        print("1. Them san pham ao dai")
        print("2. Xem danh sach san pham")
        print("0. Thoat")

        lua_chon = input("Nhap lua chon: ").strip()

        if lua_chon == "1":
            them_san_pham()

        elif lua_chon == "2":
            xem_san_pham()

        elif lua_chon == "0":
            print("Ket thuc chuong trinh!")
            break

        else:
            print("Lua chon khong hop le!")
