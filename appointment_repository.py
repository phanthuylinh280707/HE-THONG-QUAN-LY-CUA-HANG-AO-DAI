import os
import pyodbc

from contextlib import closing
from appointment import LichHen


class KhoLichHen:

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
    # Cap nhat thong tin lich hen
    def cap_nhat_lich_hen(self, lich_hen):

        cau_lenh = """
            UPDATE dbo.APPOINTMENT
            SET MaKH = ?,
                NgayThuDo = ?,
                NgayHenGiaoAo = ?,
                TrangThai = ?,
                GhiChu = ?
            WHERE MaLichHen = ?
        """

        with closing(self.ket_noi()) as ket_noi:
            try:
                con_tro = ket_noi.cursor()

                con_tro.execute(
                    cau_lenh,
                    lich_hen.ma_kh,
                    lich_hen.ngay_thu_do,
                    lich_hen.ngay_hen_giao_ao,
                    lich_hen.trang_thai,
                    lich_hen.ghi_chu,
                    lich_hen.ma_lich_hen
                )

                ket_noi.commit()
                so_dong_cap_nhat = con_tro.rowcount
                con_tro.close()

            except Exception:
                ket_noi.rollback()
                raise

        return so_dong_cap_nhat > 0

    # Ket noi voi SQL Server
    def ket_noi(self):
        return pyodbc.connect(self.chuoi_ket_noi)

    # Them lich hen thu do
    def them_lich_hen(self, lich_hen):

        cau_lenh = """
            INSERT INTO dbo.APPOINTMENT
                (MaLichHen, MaKH, NgayThuDo,
                 NgayHenGiaoAo, TrangThai, GhiChu)
            VALUES (?, ?, ?, ?, ?, ?)
        """

        with closing(self.ket_noi()) as ket_noi:
            try:
                con_tro = ket_noi.cursor()

                con_tro.execute(
                    cau_lenh,
                    lich_hen.ma_lich_hen,
                    lich_hen.ma_kh,
                    lich_hen.ngay_thu_do,
                    lich_hen.ngay_hen_giao_ao,
                    lich_hen.trang_thai,
                    lich_hen.ghi_chu
                )

                ket_noi.commit()
                con_tro.close()

            except Exception:
                ket_noi.rollback()
                raise

        return True
    
        # Tim lich hen theo ma
    def tim_lich_hen_theo_ma(self, ma_lich_hen):

        cau_lenh = """
            SELECT MaLichHen, MaKH, NgayThuDo,
                   NgayHenGiaoAo, TrangThai, GhiChu
            FROM dbo.APPOINTMENT
            WHERE MaLichHen = ?
        """

        with closing(self.ket_noi()) as ket_noi:
            con_tro = ket_noi.cursor()
            con_tro.execute(cau_lenh, ma_lich_hen)
            ket_qua = con_tro.fetchone()
            con_tro.close()

        return ket_qua
