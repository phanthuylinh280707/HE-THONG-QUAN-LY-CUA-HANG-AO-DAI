from __future__ import annotations

from dataclasses import dataclass
from typing import Optional
import pyodbc # type: ignore


@dataclass
class LowStockAlert:
    ma_chi_tiet_sp: str
    ma_sp: str
    ten_sp: str
    ten_loai: str
    chat_lieu: str
    kich_co: str
    mau_sac: str
    so_luong_ton: int
    so_luong_toi_thieu: int
    so_luong_thieu_hut: int
    goi_y_so_luong_nhap: int
    muc_do_canh_bao: str
    trang_thai_kinh_doanh: str


class LowStockAlertService:
    def __init__(self, connection_string: str) -> None:
        self.connection_string = connection_string

    def _connect(self) -> pyodbc.Connection:
        return pyodbc.connect(self.connection_string, autocommit=False)

    def lay_thong_ke_canh_bao(self) -> dict[str, int]:
        with self._connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT
                    COUNT(*) AS TongBienTheCanhBao,
                    SUM(CASE WHEN ct.SoLuongTon = 0 THEN 1 ELSE 0 END) AS SoBienTheHetHang,
                    SUM(CASE WHEN ct.SoLuongTon > 0 AND ct.SoLuongTon <= ct.SoLuongToiThieu THEN 1 ELSE 0 END) AS SoBienTheSapHetHang
                FROM dbo.CHI_TIET_SAN_PHAM ct
                INNER JOIN dbo.SAN_PHAM sp ON ct.MaSP = sp.MaSP
                WHERE ct.SoLuongTon <= ct.SoLuongToiThieu
                  AND sp.TrangThai = N'Đang kinh doanh'
                """
            )
            row = cursor.fetchone()

        return {
            "tong_canh_bao": int(row.TongBienTheCanhBao or 0) if row else 0,
            "het_hang": int(row.SoBienTheHetHang or 0) if row else 0,
            "sap_het_hang": int(row.SoBienTheSapHetHang or 0) if row else 0,
        }

    def lay_danh_sach_canh_bao(
        self,
        ma_loai: Optional[str] = None,
        chi_lay_dang_kinh_doanh: bool = True,
    ) -> list[LowStockAlert]:
        query = """
            SELECT
                ct.MaChiTietSP,
                sp.MaSP,
                sp.TenSP,
                lsp.TenLoai,
                sp.ChatLieu,
                ct.KichCo,
                ct.MauSac,
                ct.SoLuongTon,
                ct.SoLuongToiThieu,
                (ct.SoLuongToiThieu - ct.SoLuongTon) AS SoLuongThieuHut,
                CASE
                    WHEN ct.SoLuongTon = 0 THEN (ct.SoLuongToiThieu * 2)
                    ELSE (ct.SoLuongToiThieu * 2 - ct.SoLuongTon)
                END AS GoiYSoLuongNhap,
                CASE
                    WHEN ct.SoLuongTon = 0 THEN N'KHẨN CẤP - Hết hàng'
                    ELSE N'CẢNH BÁO - Sắp hết hàng'
                END AS MucDoCanhBao,
                sp.TrangThai AS TrangThaiKinhDoanh
            FROM dbo.CHI_TIET_SAN_PHAM ct
            INNER JOIN dbo.SAN_PHAM sp ON ct.MaSP = sp.MaSP
            INNER JOIN dbo.LOAI_SAN_PHAM lsp ON sp.MaLoai = lsp.MaLoai
            WHERE ct.SoLuongTon <= ct.SoLuongToiThieu
              AND (? IS NULL OR lsp.MaLoai = ?)
              AND (? = 0 OR sp.TrangThai = N'Đang kinh doanh')
            ORDER BY
                CASE WHEN ct.SoLuongTon = 0 THEN 0 ELSE 1 END ASC,
                (ct.SoLuongToiThieu - ct.SoLuongTon) DESC,
                ct.SoLuongTon ASC,
                sp.MaSP ASC
        """
        trang_thai_flag = 1 if chi_lay_dang_kinh_doanh else 0

        with self._connect() as conn:
            cursor = conn.cursor()
            cursor.execute(query, (ma_loai, ma_loai, trang_thai_flag))
            rows = cursor.fetchall()

        return [
            LowStockAlert(
                ma_chi_tiet_sp=row.MaChiTietSP,
                ma_sp=row.MaSP,
                ten_sp=row.TenSP,
                ten_loai=row.TenLoai,
                chat_lieu=row.ChatLieu,
                kich_co=row.KichCo,
                mau_sac=row.MauSac,
                so_luong_ton=int(row.SoLuongTon),
                so_luong_toi_thieu=int(row.SoLuongToiThieu),
                so_luong_thieu_hut=int(row.SoLuongThieuHut),
                goi_y_so_luong_nhap=int(row.GoiYSoLuongNhap),
                muc_do_canh_bao=row.MucDoCanhBao,
                trang_thai_kinh_doanh=row.TrangThaiKinhDoanh,
            )
            for row in rows
        ]

    def cap_nhat_nguong_toi_thieu(
        self,
        ma_chi_tiet_sp: str,
        so_luong_toi_thieu_moi: int,
    ) -> dict:
        if so_luong_toi_thieu_moi < 0:
            raise ValueError("Ngưỡng tồn kho tối thiểu không được âm.")

        with self._connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                UPDATE dbo.CHI_TIET_SAN_PHAM
                SET SoLuongToiThieu = ?
                WHERE MaChiTietSP = ?
                """,
                (so_luong_toi_thieu_moi, ma_chi_tiet_sp),
            )
            if cursor.rowcount == 0:
                conn.rollback()
                raise ValueError("Không tìm thấy mã chi tiết sản phẩm.")

            cursor.execute(
                """
                SELECT MaChiTietSP, SoLuongTon, SoLuongToiThieu
                FROM dbo.CHI_TIET_SAN_PHAM
                WHERE MaChiTietSP = ?
                """,
                (ma_chi_tiet_sp,),
            )
            row = cursor.fetchone()
            conn.commit()

        return {
            "ma_chi_tiet_sp": row.MaChiTietSP if row else ma_chi_tiet_sp,
            "so_luong_ton": int(row.SoLuongTon) if row else 0,
            "so_luong_toi_thieu": int(row.SoLuongToiThieu) if row else so_luong_toi_thieu_moi,
        }
