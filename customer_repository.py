import os
from contextlib import closing

try:
    import pyodbc
except ImportError:
    pyodbc = None

try:
    from dotenv import load_dotenv
except ImportError:
    def load_dotenv(*args, **kwargs):
        return False

from customer import KhachHang

load_dotenv()

# Lop xu ly du lieu khach hang
class KhoKhachHang:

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

    # Kiem tra khach hang co thong tin so do hay khong
    def co_so_do(self, khach_hang):
        return any(
            gia_tri is not None
            for gia_tri in (
                khach_hang.chieu_cao,
                khach_hang.vong_nguc,
                khach_hang.vong_eo,
                khach_hang.vong_mong,
                khach_hang.dai_ao
            )
        )

    # Them so do khach hang
    def them_so_do(self, con_tro, khach_hang):
        if not self.co_so_do(khach_hang):
            return

        cau_lenh = """
            INSERT INTO dbo.SO_DO_KHACH_HANG
                (
                    MaKH,
                    ChieuCao,
                    VongNguc,
                    VongEo,
                    VongMong,
                    DaiAo
                )
            VALUES (?, ?, ?, ?, ?, ?)
        """

        con_tro.execute(
            cau_lenh,
            khach_hang.ma_kh,
            khach_hang.chieu_cao,
            khach_hang.vong_nguc,
            khach_hang.vong_eo,
            khach_hang.vong_mong,
            khach_hang.dai_ao
        )

    # Them thong tin khach hang
    def them_khach_hang(self, khach_hang):
        cau_lenh = """
            INSERT INTO dbo.khach_hang
                (
                    ma_kh,
                    ho_ten,
                    so_dien_thoai,
                    email,
                    dia_chi,
                    created_at
                )
            VALUES (?, ?, ?, ?, ?, GETDATE())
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
                    khach_hang.dia_chi
                )

                self.them_so_do(con_tro, khach_hang)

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
                kh.ma_kh,
                kh.ho_ten,
                kh.so_dien_thoai,
                kh.email,
                kh.dia_chi,
                sd.ChieuCao,
                sd.VongNguc,
                sd.VongEo,
                sd.VongMong,
                sd.DaiAo
            FROM dbo.khach_hang AS kh
            LEFT JOIN dbo.SO_DO_KHACH_HANG AS sd
                ON kh.ma_kh = sd.MaKH
            WHERE kh.ma_kh = ?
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
                chieu_cao=(
                    float(dong_du_lieu[5])
                    if dong_du_lieu[5] is not None else None
                ),
                vong_nguc=(
                    float(dong_du_lieu[6])
                    if dong_du_lieu[6] is not None else None
                ),
                vong_eo=(
                    float(dong_du_lieu[7])
                    if dong_du_lieu[7] is not None else None
                ),
                vong_mong=(
                    float(dong_du_lieu[8])
                    if dong_du_lieu[8] is not None else None
                ),
                dai_ao=(
                    float(dong_du_lieu[9])
                    if dong_du_lieu[9] is not None else None
                )
            )

    # Chinh sua thong tin co ban cua khach hang
    def cap_nhat_khach_hang(self, khach_hang):
        cau_lenh = """
            UPDATE dbo.khach_hang
            SET
                ho_ten = ?,
                so_dien_thoai = ?,
                email = ?,
                dia_chi = ?
            WHERE ma_kh = ?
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
                    khach_hang.ma_kh
                )

                so_dong_cap_nhat = con_tro.rowcount
                ket_noi.commit()
                con_tro.close()

                return so_dong_cap_nhat > 0

            except Exception:
                ket_noi.rollback()
                raise

    # Them hoac cap nhat so do khach hang
    def cap_nhat_so_do_khach_hang(self, khach_hang):
        if not self.co_so_do(khach_hang):
            return False

        cau_lenh = """
            IF EXISTS (
                SELECT 1
                FROM dbo.SO_DO_KHACH_HANG
                    WITH (UPDLOCK, HOLDLOCK)
                WHERE MaKH = ?
            )
            BEGIN
                UPDATE dbo.SO_DO_KHACH_HANG
                SET
                    ChieuCao = COALESCE(?, ChieuCao),
                    VongNguc = COALESCE(?, VongNguc),
                    VongEo = COALESCE(?, VongEo),
                    VongMong = COALESCE(?, VongMong),
                    DaiAo = COALESCE(?, DaiAo),
                    NgayCapNhat = SYSDATETIME()
                WHERE MaKH = ?
            END
            ELSE
            BEGIN
                INSERT INTO dbo.SO_DO_KHACH_HANG
                    (
                        MaKH,
                        ChieuCao,
                        VongNguc,
                        VongEo,
                        VongMong,
                        DaiAo
                    )
                VALUES (?, ?, ?, ?, ?, ?)
            END
        """

        with closing(self.ket_noi()) as ket_noi:
            try:
                con_tro = ket_noi.cursor()

                con_tro.execute(
                    cau_lenh,
                    khach_hang.ma_kh,
                    khach_hang.chieu_cao,
                    khach_hang.vong_nguc,
                    khach_hang.vong_eo,
                    khach_hang.vong_mong,
                    khach_hang.dai_ao,
                    khach_hang.ma_kh,
                    khach_hang.ma_kh,
                    khach_hang.chieu_cao,
                    khach_hang.vong_nguc,
                    khach_hang.vong_eo,
                    khach_hang.vong_mong,
                    khach_hang.dai_ao
                )

                ket_noi.commit()
                con_tro.close()

                return True

            except Exception:
                ket_noi.rollback()
                raise
