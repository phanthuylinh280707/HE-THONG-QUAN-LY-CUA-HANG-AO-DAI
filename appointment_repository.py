import os
try:
    import pyodbc
except ImportError:
    pyodbc = None

from dotenv import load_dotenv
from contextlib import closing
from appointment import LichHen

load_dotenv()


# Lop xu ly du lieu lich hen thu do
class KhoLichHen:

    def __init__(self):

        ten_driver = os.getenv(
            "DB_DRIVER",
            "ODBC Driver 18 for SQL Server"
        )

        ten_server = os.getenv(
            "DB_SERVER",
            r".\SQLEXPRESS"
        )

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
        if pyodbc is None:
            raise RuntimeError("SQL Server (pyodbc) không khả dụng trên môi trường này.")
        return pyodbc.connect(self.chuoi_ket_noi)

    # Chuyen du lieu SQL Server thanh doi tuong lich hen
    def chuyen_doi_lich_hen(self, dong_du_lieu):

        if dong_du_lieu is None:
            return None

        return LichHen(
            ma_lich_hen=dong_du_lieu[0],
            ma_kh=dong_du_lieu[1],
            ngay_thu_do=dong_du_lieu[2],
            ngay_hen_giao_ao=dong_du_lieu[3],
            trang_thai=dong_du_lieu[4],
            ghi_chu=dong_du_lieu[5]
        )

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

    # Lay danh sach lich hen
    def lay_danh_sach_lich_hen(self):

        cau_lenh = """
            SELECT MaLichHen, MaKH, NgayThuDo,
                   NgayHenGiaoAo, TrangThai, GhiChu
            FROM dbo.APPOINTMENT
            ORDER BY NgayThuDo ASC
        """

        with closing(self.ket_noi()) as ket_noi:

            con_tro = ket_noi.cursor()
            con_tro.execute(cau_lenh)

            danh_sach = [
                self.chuyen_doi_lich_hen(dong_du_lieu)
                for dong_du_lieu in con_tro.fetchall()
            ]

            con_tro.close()

        return danh_sach

    # Lay danh sach lich hen theo ma khach hang
    def lay_lich_hen_theo_ma_kh(self, ma_kh):

        cau_lenh = """
            SELECT MaLichHen, MaKH, NgayThuDo,
                   NgayHenGiaoAo, TrangThai, GhiChu
            FROM dbo.APPOINTMENT
            WHERE MaKH = ?
            ORDER BY NgayThuDo DESC
        """

        with closing(self.ket_noi()) as ket_noi:

            con_tro = ket_noi.cursor()
            con_tro.execute(cau_lenh, (ma_kh,))

            danh_sach = [
                self.chuyen_doi_lich_hen(dong_du_lieu)
                for dong_du_lieu in con_tro.fetchall()
            ]

            con_tro.close()

        return danh_sach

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
                con_tro.execute(
                    cau_lenh,
                    (ma_lich_hen,)
                )
                ket_qua = self.chuyen_doi_lich_hen(
                    con_tro.fetchone()
                )
                con_tro.close()
            return ket_qua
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
                    (
                        lich_hen.ma_kh,
                        lich_hen.ngay_thu_do,
                        lich_hen.ngay_hen_giao_ao,
                        lich_hen.trang_thai,
                        lich_hen.ghi_chu,
                        lich_hen.ma_lich_hen
                    )
                )

                so_dong_cap_nhat = con_tro.rowcount

                ket_noi.commit()
                con_tro.close()

            except Exception:

                ket_noi.rollback()
                raise

        return so_dong_cap_nhat > 0

    # Xoa lich hen theo ma
    def xoa_lich_hen(self, ma_lich_hen):

        cau_lenh = """
            DELETE FROM dbo.APPOINTMENT
            WHERE MaLichHen = ?
        """

        with closing(self.ket_noi()) as ket_noi:

            try:

                con_tro = ket_noi.cursor()

                con_tro.execute(
                    cau_lenh,
                    (ma_lich_hen,)
                )

                so_dong_xoa = con_tro.rowcount

                ket_noi.commit()
                con_tro.close()

            except Exception:

                ket_noi.rollback()
                raise

        return so_dong_xoa > 0

    # Loc lich hen theo ngay thu do
    def loc_lich_hen_theo_ngay(self, ngay_thu_do):

        cau_lenh = """
            SELECT MaLichHen, MaKH, NgayThuDo,
                   NgayHenGiaoAo, TrangThai, GhiChu
            FROM dbo.APPOINTMENT
            WHERE CAST(NgayThuDo AS DATE) = ?
            ORDER BY NgayThuDo ASC
        """

        with closing(self.ket_noi()) as ket_noi:

            con_tro = ket_noi.cursor()

            con_tro.execute(
                cau_lenh,
                (ngay_thu_do,)
            )

            danh_sach = [
                self.chuyen_doi_lich_hen(dong_du_lieu)
                for dong_du_lieu in con_tro.fetchall()
            ]

            con_tro.close()

        return danh_sach

    # Cap nhat trang thai lich hen
    def cap_nhat_trang_thai(self, ma_lich_hen, trang_thai):

        cau_lenh = """
            UPDATE dbo.APPOINTMENT
            SET TrangThai = ?
            WHERE MaLichHen = ?
        """

        with closing(self.ket_noi()) as ket_noi:

            try:

                con_tro = ket_noi.cursor()

                con_tro.execute(
                    cau_lenh,
                    (trang_thai, ma_lich_hen)
                )

                so_dong_cap_nhat = con_tro.rowcount

                ket_noi.commit()
                con_tro.close()

            except Exception:

                ket_noi.rollback()
                raise

        return so_dong_cap_nhat > 0
