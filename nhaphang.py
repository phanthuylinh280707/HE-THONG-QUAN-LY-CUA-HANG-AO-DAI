
import pyodbc
from datetime import datetime
from decimal import Decimal, InvalidOperation


# ==========================================
# 1. KET NOI DATABASE SQL SERVER
# ==========================================

def ket_noi_database():
    try:
        conn = pyodbc.connect(
            "DRIVER={ODBC Driver 17 for SQL Server};"
            "SERVER=localhost;"
            "DATABASE=QuanLyCuaHangAoDai;"
            "Trusted_Connection=yes;"
            "TrustServerCertificate=yes;"
        )
        return conn

    except pyodbc.Error as e:
        print("Loi ket noi database:", e)
        return None


# ==========================================
# 2. HIEN THI DANH SACH NHA CUNG CAP
# ==========================================

def hien_thi_nha_cung_cap(cursor):
    cursor.execute("""
        SELECT MaNCC, TenNCC
        FROM NHA_CUNG_CAP
        ORDER BY MaNCC
    """)

    danh_sach = cursor.fetchall()

    print("\n===== DANH SACH NHA CUNG CAP =====")
    for ncc in danh_sach:
        print(f"{ncc.MaNCC} - {ncc.TenNCC}")

    return danh_sach


# ==========================================
# 3. HIEN THI DANH SACH NHAN VIEN
# ==========================================

def hien_thi_nhan_vien(cursor):
    cursor.execute("""
        SELECT MaNV, HoTen
        FROM NHAN_VIEN
        WHERE TrangThai = N'Dang lam'
        ORDER BY MaNV
    """)

    danh_sach = cursor.fetchall()

    print("\n===== DANH SACH NHAN VIEN =====")
    for nv in danh_sach:
        print(f"{nv.MaNV} - {nv.HoTen}")

    return danh_sach


# ==========================================
# 4. HIEN THI DANH SACH SAN PHAM
# ==========================================

def hien_thi_san_pham(cursor):
    cursor.execute("""
        SELECT
            ct.MaChiTietSP,
            sp.TenSP,
            ct.KichCo,
            ct.MauSac,
            ct.SoLuongTon
        FROM CHI_TIET_SAN_PHAM ct
        JOIN SAN_PHAM sp ON ct.MaSP = sp.MaSP
        WHERE sp.TrangThai = N'Dang kinh doanh'
        ORDER BY sp.TenSP
    """)

    danh_sach = cursor.fetchall()

    print("\n===== DANH SACH SAN PHAM =====")

    for sp in danh_sach:
        print(
            f"Ma CT: {sp.MaChiTietSP} | "
            f"Ten: {sp.TenSP} | "
            f"Size: {sp.KichCo} | "
            f"Mau: {sp.MauSac} | "
            f"Ton kho: {sp.SoLuongTon}"
        )

    return danh_sach


# ==========================================
# 5. NHAP THONG TIN SAN PHAM
# ==========================================

def nhap_chi_tiet_phieu_nhap(cursor):

    danh_sach_san_pham = hien_thi_san_pham(cursor)

    if not danh_sach_san_pham:
        raise ValueError("Chua co san pham nao trong kho!")

    cac_ma_hop_le = {
        sp.MaChiTietSP for sp in danh_sach_san_pham
    }

    danh_sach_nhap = {}

    print("\n===== NHAP CHI TIET PHIEU NHAP =====")
    print("Nhap 0 de ket thuc nhap san pham.")

    while True:
        ma_ct = input("\nNhap ma chi tiet san pham: ").strip()

        if ma_ct == "0":
            break

        if ma_ct not in cac_ma_hop_le:
            print("Ma chi tiet san pham khong ton tai!")
            continue

        try:
            so_luong = int(input("Nhap so luong: "))

            if so_luong <= 0:
                print("So luong phai lon hon 0!")
                continue

            don_gia = Decimal(
                input("Nhap don gia nhap: ").strip()
            )

            if not don_gia.is_finite() or don_gia < 0:
                print("Don gia phai la so hop le va khong am!")
                continue

            don_gia = don_gia.quantize(Decimal("0.01"))

            # Neu san pham da duoc nhap truoc do
            # thi cong don so luong vao cung mot dong
            if ma_ct in danh_sach_nhap:
                dong_cu = danh_sach_nhap[ma_ct]

                if dong_cu["don_gia"] != don_gia:
                    print(
                        "San pham da co trong phieu voi "
                        "don gia khac. Hay ket thuc hoac "
                        "kiem tra lai don gia!"
                    )
                    continue

                dong_cu["so_luong"] += so_luong

            else:
                danh_sach_nhap[ma_ct] = {
                    "so_luong": so_luong,
                    "don_gia": don_gia
                }

            print("Da them san pham vao danh sach!")

        except ValueError:
            print("So luong hoac don gia khong hop le!")

        except InvalidOperation:
            print("Don gia khong hop le!")

    if not danh_sach_nhap:
        raise ValueError("Phieu nhap phai co it nhat mot san pham!")

    return danh_sach_nhap


# ==========================================
# 6. CHUC NANG LAP PHIEU NHAP HANG
# ==========================================

def nhap_hang():

    conn = ket_noi_database()

    if conn is None:
        return

    try:
        cursor = conn.cursor()

        print("\n================================")
        print("       NHAP HANG VAO KHO")
        print("================================")

        # Chon nha cung cap
        danh_sach_ncc = hien_thi_nha_cung_cap(cursor)

        if not danh_sach_ncc:
            raise ValueError("Chua co nha cung cap!")

        ma_ncc = input("\nNhap ma nha cung cap: ").strip()

        if ma_ncc not in {n.MaNCC for n in danh_sach_ncc}:
            raise ValueError("Ma nha cung cap khong hop le!")

        # Chon nhan vien
        danh_sach_nv = hien_thi_nhan_vien(cursor)

        if not danh_sach_nv:
            raise ValueError("Khong co nhan vien dang lam!")

        ma_nv = input("\nNhap ma nhan vien: ").strip()

        if ma_nv not in {n.MaNV for n in danh_sach_nv}:
            raise ValueError("Ma nhan vien khong hop le!")

        # Nhap ghi chu
        ghi_chu = input("Nhap ghi chu: ").strip()

        # Nhap danh sach san pham
        danh_sach_nhap = nhap_chi_tiet_phieu_nhap(cursor)

        # Tinh tong tien
        tong_tien = sum(
            Decimal(d["so_luong"]) * d["don_gia"]
            for d in danh_sach_nhap.values()
        )

        print("\n========== XAC NHAN PHIEU NHAP ==========")

        for ma_ct, data in danh_sach_nhap.items():
            thanh_tien = (
                data["so_luong"] * data["don_gia"]
            )

            print(
                f"{ma_ct} | "
                f"So luong: {data['so_luong']} | "
                f"Don gia: {data['don_gia']:,.2f} | "
                f"Thanh tien: {thanh_tien:,.2f}"
            )

        print("----------------------------------------")
        print(f"TONG TIEN: {tong_tien:,.2f} VND")

        xac_nhan = input(
            "\nBan co chac chan muon luu phieu nhap? (Y/N): "
        ).strip().upper()

        if xac_nhan != "Y":
            conn.rollback()
            print("Da huy phieu nhap!")
            return

        # ==================================
        # 7. BAT DAU TRANSACTION
        # ==================================

        # Tao ma phieu nhap tu dong
        ma_phieu = "PN" + datetime.now().strftime(
            "%Y%m%d%H%M%S"
        )

        ngay_nhap = datetime.now()

        # Kiem tra ma phieu khong bi trung
        cursor.execute("""
            SELECT COUNT(*)
            FROM PHIEU_NHAP
            WHERE MaPhieuNhap = ?
        """, ma_phieu)

        if cursor.fetchone()[0] > 0:
            raise ValueError("Ma phieu nhap da ton tai!")

        # Them phieu nhap
        cursor.execute("""
            INSERT INTO PHIEU_NHAP
            (
                MaPhieuNhap,
                MaNCC,
                MaNV,
                NgayNhap,
                TongTien,
                GhiChu
            )
            VALUES (?, ?, ?, ?, ?, ?)
        """, (
            ma_phieu,
            ma_ncc,
            ma_nv,
            ngay_nhap,
            tong_tien,
            ghi_chu
        ))

        # ==================================
        # 8. THEM CHI TIET PHIEU NHAP
        # ==================================

        for ma_ct, data in danh_sach_nhap.items():

            so_luong = data["so_luong"]
            don_gia = data["don_gia"]

            thanh_tien = (
                Decimal(so_luong) * don_gia
            )

            # Kiem tra san pham ton tai va khoa
            # dong de cap nhat ton kho an toan
            cursor.execute("""
                SELECT SoLuongTon
                FROM CHI_TIET_SAN_PHAM
                    WITH (UPDLOCK, HOLDLOCK)
                WHERE MaChiTietSP = ?
            """, ma_ct)

            san_pham = cursor.fetchone()

            if san_pham is None:
                raise ValueError(
                    f"Khong tim thay san pham {ma_ct}"
                )

            # Them chi tiet phieu nhap
            cursor.execute("""
                INSERT INTO CHI_TIET_PHIEU_NHAP
                (
                    MaPhieuNhap,
                    MaChiTietSP,
                    SoLuongNhap,
                    DonGiaNhap,
                    ThanhTien
                )
                VALUES (?, ?, ?, ?, ?)
            """, (
                ma_phieu,
                ma_ct,
                so_luong,
                don_gia,
                thanh_tien
            ))

            # Cap nhat so luong ton kho
            cursor.execute("""
                UPDATE CHI_TIET_SAN_PHAM
                SET SoLuongTon = SoLuongTon + ?
                WHERE MaChiTietSP = ?
            """, (
                so_luong,
                ma_ct
            ))

        # ==================================
        # 9. HOAN TAT TRANSACTION
        # ==================================

        conn.commit()

        print("\n================================")
        print("       NHAP HANG THANH CONG!")
        print("================================")
        print("Ma phieu nhap:", ma_phieu)
        print("Ngay nhap:", ngay_nhap)
        print(f"Tong tien: {tong_tien:,.2f} VND")
        print("Da cap nhat so luong ton kho!")

    except Exception as e:

        conn.rollback()

        print("\nNHAP HANG THAT BAI!")
        print("Ly do:", e)
        print("Du lieu da duoc rollback.")

    finally:
        conn.close()


# ==========================================
# 10. CHUONG TRINH CHINH
# ==========================================

if __name__ == "__main__":

    while True:

        print("\n================================")
        print("   QUAN LY CUA HANG AO DAI")
        print("================================")
        print("1. Nhap hang vao kho")
        print("0. Thoat")

        lua_chon = input("Nhap lua chon: ").strip()

        if lua_chon == "1":
            nhap_hang()

        elif lua_chon == "0":
            print("Da thoat chuong trinh!")
            break

        else:
            print("Lua chon khong hop le!")
