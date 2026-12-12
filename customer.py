from dataclasses import dataclass
from typing import Optional


# Lop luu tru thong tin khach hang
@dataclass
class KhachHang:
    ma_kh: str
    ho_ten: str
    so_dien_thoai: Optional[str] = None
    email: Optional[str] = None
    dia_chi: Optional[str] = None

    # Thong tin so do khach hang
    chieu_cao: Optional[float] = None
    vong_nguc: Optional[float] = None
    vong_eo: Optional[float] = None
    vong_mong: Optional[float] = None
    dai_ao: Optional[float] = None

    # Phan hang khach hang
    hang_khach_hang: str = "Mới"
