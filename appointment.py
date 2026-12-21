from dataclasses import dataclass
from typing import Optional
from datetime import date


# Lop luu tru thong tin lich hen thu do
@dataclass
class LichHen:
    ma_lich_hen: str
    ma_kh: str
    ngay_thu_do: date
    ngay_hen_giao_ao: Optional[date] = None
    trang_thai: str = "Đã đặt"
    ghi_chu: Optional[str] = None
