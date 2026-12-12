from __future__ import annotations

from dataclasses import dataclass
from typing import Optional
import pyodbc # type: ignore

<<<<<<< HEAD
=======
<<<<<<< HEAD
=======

>>>>>>> origin/develop
>>>>>>> 0ce3b2109aa9f41ea67e7b727b7b9d824b14808c
@dataclass
class InventoryItem:
    ma_chi_tiet_sp: str
    ma_sp: str
    ten_sp: str
    ten_loai: str
    chat_lieu: str
    kich_co: str
    mau_sac: str
    so_luong_ton: int
    so_luong_toi_thieu: int
    tong_ton_theo_mau_sp: int
    trang_thai_ton_kho: str
    can_canh_bao: bool


class InventoryRepository:
    def __init__(self, connection_string: str) -> None:
        self.connection_string = connection_string

    def _connect(self) -> pyodbc.Connection:
        return pyodbc.connect(self.connection_string, autocommit=False)

    def lay_danh_sach_ton_kho(
        self,
        tu_khoa: Optional[str] = None,
        ma_loai: Optional[str] = None,
        trang_thai_ton: Optional[str] = None,
    ) -> list[InventoryItem]:
        query = """
            SELECT
                MaChiTietSP, MaSP, TenSP, TenLoai, ChatLieu,
                KichCo, MauSac, SoLuongTon, SoLuongToiThieu,
                TongTonTheoMauSP, TrangThaiTonKho, CanCanhBao
            FROM dbo.vw_TheoDoiTonKho
            WHERE (? IS NULL OR MaSP LIKE ? OR TenSP LIKE ? OR MaChiTietSP LIKE ?)
              AND (? IS NULL OR TenLoai = ?)
              AND (? IS NULL OR TrangThaiTonKho = ?)
            ORDER BY CanCanhBao DESC, SoLuongTon ASC, MaChiTietSP ASC
        """
        like_pattern = f"%{tu_khoa.strip()}%" if tu_khoa and tu_khoa.strip() else None

        with self._connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
                query,
                (
                    like_pattern, like_pattern, like_pattern, like_pattern,
                    ma_loai, ma_loai,
                    trang_thai_ton, trang_thai_ton,
                ),
            )
            rows = cursor.fetchall()

        return [
            InventoryItem(
                ma_chi_tiet_sp=row.MaChiTietSP,
                ma_sp=row.MaSP,
                ten_sp=row.TenSP,
                ten_loai=row.TenLoai,
                chat_lieu=row.ChatLieu,
                kich_co=row.KichCo,
                mau_sac=row.MauSac,
                so_luong_ton=int(row.SoLuongTon),
                so_luong_toi_thieu=int(row.SoLuongToiThieu),
                tong_ton_theo_mau_sp=int(row.TongTonTheoMauSP),
                trang_thai_ton_kho=row.TrangThaiTonKho,
                can_canh_bao=bool(row.CanCanhBao),
            )
            for row in rows
        ]

    def lay_canh_bao_het_hang(self) -> list[InventoryItem]:
        """Lấy các biến thể có tồn kho <= mức tối thiểu hoặc đã hết hàng."""
        with self._connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT
                    MaChiTietSP, MaSP, TenSP, TenLoai, ChatLieu,
                    KichCo, MauSac, SoLuongTon, SoLuongToiThieu,
                    TongTonTheoMauSP, TrangThaiTonKho, CanCanhBao
                FROM dbo.vw_TheoDoiTonKho
                WHERE CanCanhBao = 1
                ORDER BY SoLuongTon ASC, MaChiTietSP ASC
                """
            )
            rows = cursor.fetchall()

        return [
            InventoryItem(
                ma_chi_tiet_sp=row.MaChiTietSP,
                ma_sp=row.MaSP,
                ten_sp=row.TenSP,
                ten_loai=row.TenLoai,
                chat_lieu=row.ChatLieu,
                kich_co=row.KichCo,
                mau_sac=row.MauSac,
                so_luong_ton=int(row.SoLuongTon),
                so_luong_toi_thieu=int(row.SoLuongToiThieu),
                tong_ton_theo_mau_sp=int(row.TongTonTheoMauSP),
                trang_thai_ton_kho=row.TrangThaiTonKho,
                can_canh_bao=bool(row.CanCanhBao),
            )
            for row in rows
        ]

    def cap_nhat_ton_kho(
        self,
        ma_chi_tiet_sp: str,
        so_luong_thay_doi: int,
        loai_giao_dich: str,
    ) -> dict:
        if so_luong_thay_doi == 0:
            raise ValueError("Số lượng thay đổi phải khác 0.")

        with self._connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "EXEC dbo.sp_CapNhatTonKhoTheoGiaoDich ?, ?, ?",
                (ma_chi_tiet_sp, so_luong_thay_doi, loai_giao_dich),
            )
            row = cursor.fetchone()
            conn.commit()

        if not row:
            raise RuntimeError("Không nhận được dữ liệu tồn kho sau khi cập nhật.")

        return {
            "ma_chi_tiet_sp": row.MaChiTietSP,
            "ten_sp": row.TenSP,
            "kich_co": row.KichCo,
            "mau_sac": row.MauSac,
            "so_luong_ton": int(row.SoLuongTon),
            "trang_thai_ton_kho": row.TrangThaiTonKho,
            "can_canh_bao": bool(row.CanCanhBao),
        }


if __name__ == "__main__":
    CONN_STR = (
        "DRIVER={ODBC Driver 17 for SQL Server};"
        "SERVER=localhost;"
        "DATABASE=QuanLyCuaHangAoDai;"
        "Trusted_Connection=yes;"
    )
    repo = InventoryRepository(CONN_STR)

    # Ví dụ 1: Xem cảnh báo sắp hết hàng / hết hàng
    alerts = repo.lay_canh_bao_het_hang()
    for item in alerts:
        print(f"[CẢNH BÁO] {item.ma_chi_tiet_sp} - {item.ten_sp} ({item.kich_co}/{item.mau_sac}): tồn {item.so_luong_ton}/{item.so_luong_toi_thieu}")

    # Ví dụ 2: Nhập thêm 10 áo vào kho
    # print(repo.cap_nhat_ton_kho("CT001", 10, "NHAP_KHO"))

    # Ví dụ 3: Trừ 2 áo khi bán hàng
    # print(repo.cap_nhat_ton_kho("CT001", -2, "BAN_HANG"))