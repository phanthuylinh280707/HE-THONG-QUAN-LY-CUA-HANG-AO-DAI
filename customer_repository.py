import os
import pyodbc

from contextlib import closing
from customer import KhachHang


class KhoKhachHang:

    def __init__(self):
        ten_driver = os.getenv(
            "DB_DRIVER",
            "ODBC Driver 18 for SQL Server"
        )

        ten_server = os.getenv("DB_SERVER", "localhost")
        ten_database = os.getenv(
            "DB_NAME",
            "QuanLyCuaHangAoDai"
        )

        self.chuoi_ket_noi = (
            f"DRIVER={{{ten_driver}}};"
            f"SERVER={ten_server};"
            f"DATABASE={ten_database};"
            "Trusted_Connection=yes;"
            "TrustServerCertificate=yes;"
        )

    # Ket noi voi SQL Server
    def ket_noi(self):
        return pyodbc.connect(self.chuoi_ket_noi)

    # Them thong tin khach hang
    def them_khach_hang(self, khach_hang):

        cau_lenh = """
            INSERT INTO dbo.KHACH_HANG
                (
                    MaKH, HoTen, SoDienThoai, Email, DiaChi,
                    ChieuCao, VongNguc, VongEo, VongMong,
                    DaiAo, HangKhachHang
                )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """

        with closing(self.ket_noi()) as ket_noi:
            try:
                con_tro = ket_noi.cursor()

                con_tro.execute(
                    cau_lenh,
                    khach_hang.ma_kh,
                    khach_hang.ho_ten,
                    khach_hang.so_dien_thoai,
                    khach_hang.email,
                    khach_hang.dia_chi,
                    khach_hang.chieu_cao,
                    khach_hang.vong_nguc,
                    khach_hang.vong_eo,
                    khach_hang.vong_mong,
                    khach_hang.dai_ao,
                    khach_hang.hang_khach_hang
                )

                ket_noi.commit()
                con_tro.close()

            except Exception:
                ket_noi.rollback()
                raise

        return True

    # Tim khach hang theo ma
    def tim_khach_hang_theo_ma(self, ma_kh):

        cau_lenh = """
            SELECT
                MaKH, HoTen, SoDienThoai, Email, DiaChi,
                ChieuCao, VongNguc, VongEo, VongMong,
                DaiAo, HangKhachHang
            FROM dbo.KHACH_HANG
            WHERE MaKH = ?
        """

        with closing(self.ket_noi()) as ket_noi:
            con_tro = ket_noi.cursor()
            con_tro.execute(cau_lenh, ma_kh)

            dong_du_lieu = con_tro.fetchone()
            con_tro.close()

            if dong_du_lieu is None:
                return None

            return KhachHang(
                ma_kh=dong_du_lieu[0],
                ho_ten=dong_du_lieu[1],
                so_dien_thoai=dong_du_lieu[2],
                email=dong_du_lieu[3],
                dia_chi=dong_du_lieu[4],
                chieu_cao=dong_du_lieu[5],
                vong_nguc=dong_du_lieu[6],
                vong_eo=dong_du_lieu[7],
                vong_mong=dong_du_lieu[8],
                dai_ao=dong_du_lieu[9],
                hang_khach_hang=dong_du_lieu[10]
            )

    # Chinh sua thong tin khach hang
    def cap_nhat_khach_hang(self, khach_hang):

        cau_lenh = """
            UPDATE dbo.KHACH_HANG
            SET HoTen = ?,
                SoDienThoai = ?,
                Email = ?,
                DiaChi = ?,
                ChieuCao = ?,
                VongNguc = ?,
                VongEo = ?,
                VongMong = ?,
                DaiAo = ?,
                HangKhachHang = ?
            WHERE MaKH = ?
        """

        with closing(self.ket_noi()) as ket_noi:
            try:
                con_tro = ket_noi.cursor()

                con_tro.execute(
                    cau_lenh,
                    khach_hang.ho_ten,
                    khach_hang.so_dien_thoai,
                    khach_hang.email,
                    khach_hang.dia_chi,
                    khach_hang.chieu_cao,
                    khach_hang.vong_nguc,
                    khach_hang.vong_eo,
                    khach_hang.vong_mong,
                    khach_hang.dai_ao,
                    khach_hang.hang_khach_hang,
                    khach_hang.ma_kh
                )

                so_dong_cap_nhat = con_tro.rowcount

                ket_noi.commit()
                con_tro.close()

                return so_dong_cap_nhat > 0

            except Exception:
                ket_noi.rollback()
                raise
