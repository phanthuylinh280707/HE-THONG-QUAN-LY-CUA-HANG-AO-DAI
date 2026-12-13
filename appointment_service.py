from datetime import date

from appointment import LichHen


# Lop xu ly nghiep vu lich hen
class DichVuLichHen:

    def __init__(self, kho_lich_hen):
        self.kho_lich_hen = kho_lich_hen

    # Them lich hen va kiem tra thong tin
    def them_lich_hen(self, lich_hen):

        # 1. Kiem tra doi tuong lich hen
        if not isinstance(lich_hen, LichHen):
            return False, "Thong tin lich hen khong hop le!"

        # 2. Kiem tra ma lich hen
        if not isinstance(lich_hen.ma_lich_hen, str):
            return False, "Ma lich hen khong hop le!"

        if not lich_hen.ma_lich_hen.strip():
            return False, "Ma lich hen khong duoc de trong!"

        # 3. Kiem tra ma khach hang
        if not isinstance(lich_hen.ma_kh, str):
            return False, "Ma khach hang khong hop le!"

        if not lich_hen.ma_kh.strip():
            return False, "Ma khach hang khong duoc de trong!"

        # 4. Kiem tra ngay thu do
        if not isinstance(lich_hen.ngay_thu_do, date):
            return False, "Ngay thu do khong hop le!"

        # 5. Kiem tra ngay hen giao ao
        if lich_hen.ngay_hen_giao_ao is not None:
            if not isinstance(lich_hen.ngay_hen_giao_ao, date):
                return False, "Ngay hen giao ao khong hop le!"

        # 6. Kiem tra trang thai
        if not isinstance(lich_hen.trang_thai, str):
            return False, "Trang thai lich hen khong hop le!"

        if not lich_hen.trang_thai.strip():
            return False, "Trang thai lich hen khong duoc de trong!"

        # 7. Luu lich hen vao repository
        self.kho_lich_hen.them_lich_hen(lich_hen)

        return True, "Them lich hen thanh cong!"
    
    # Tim lich hen theo ma
    def tim_lich_hen_theo_ma(self, ma_lich_hen):

        if not isinstance(ma_lich_hen, str):
            return False, "Ma lich hen khong hop le!"

        if not ma_lich_hen.strip():
            return False, "Ma lich hen khong duoc de trong!"

        lich_hen = self.kho_lich_hen.tim_lich_hen_theo_ma(
            ma_lich_hen
        )

        if lich_hen is None:
            return False, "Khong tim thay lich hen!"

        return True, lich_hen
    # Cap nhat thong tin lich hen
    def cap_nhat_lich_hen(self, lich_hen):

        if not isinstance(lich_hen, LichHen):
            return False, "Thong tin lich hen khong hop le!"

        if not isinstance(lich_hen.ma_lich_hen, str):
            return False, "Ma lich hen khong hop le!"

        if not lich_hen.ma_lich_hen.strip():
            return False, "Ma lich hen khong duoc de trong!"

        if not isinstance(lich_hen.ma_kh, str):
            return False, "Ma khach hang khong hop le!"

        if not lich_hen.ma_kh.strip():
            return False, "Ma khach hang khong duoc de trong!"

        if not isinstance(lich_hen.ngay_thu_do, date):
            return False, "Ngay thu do khong hop le!"

        if lich_hen.ngay_hen_giao_ao is not None:
            if not isinstance(lich_hen.ngay_hen_giao_ao, date):
                return False, "Ngay hen giao ao khong hop le!"

        if not isinstance(lich_hen.trang_thai, str):
            return False, "Trang thai lich hen khong hop le!"

        if not lich_hen.trang_thai.strip():
            return False, "Trang thai lich hen khong duoc de trong!"

        ket_qua = self.kho_lich_hen.cap_nhat_lich_hen(lich_hen)

        if not ket_qua:
            return False, "Khong tim thay lich hen de cap nhat!"

        return True, "Cap nhat lich hen thanh cong!"

# Tim lich hen theo ma
def tim_lich_hen_theo_ma(self, ma_lich_hen):

    if not ma_lich_hen or not ma_lich_hen.strip():
        return False, "Ma lich hen khong duoc de trong!"

    lich_hen = self.kho_lich_hen.tim_lich_hen_theo_ma(
        ma_lich_hen
    )

    if lich_hen is None:
        return False, "Khong tim thay lich hen!"

    return True, lich_hen

    # Cap nhat thong tin lich hen
def cap_nhat_lich_hen(self, lich_hen):

    if not isinstance(lich_hen, LichHen):
        return False, "Thong tin lich hen khong hop le!"

    if not isinstance(lich_hen.ma_lich_hen, str):
        return False, "Ma lich hen khong hop le!"
    
    if not lich_hen.ma_lich_hen.strip():
        return False, "Ma lich hen khong duoc de trong!"

    if not isinstance(lich_hen.ma_kh, str):
        return False, "Ma khach hang khong hop le!"

    if not lich_hen.ma_kh.strip():
        return False, "Ma khach hang khong duoc de trong!"

    if not isinstance(lich_hen.ngay_thu_do, date):
        return False, "Ngay thu do khong hop le!"

    if lich_hen.ngay_hen_giao_ao is not None:
        if not isinstance(lich_hen.ngay_hen_giao_ao, date):
            return False, "Ngay hen giao ao khong hop le!"

    if not isinstance(lich_hen.trang_thai, str):
        return False, "Trang thai lich hen khong hop le!"

    if not lich_hen.trang_thai.strip():
        return False, "Trang thai lich hen khong duoc de trong!"

    ket_qua = self.kho_lich_hen.cap_nhat_lich_hen(lich_hen)

    if not ket_qua:
        return False, "Khong tim thay lich hen de cap nhat!"

    return True, "Cap nhat lich hen thanh cong!"