
import unittest
from unittest.mock import Mock, patch

from customer import KhachHang
from customer_service import DichVuKhachHang


class TestDichVuKhachHang(unittest.TestCase):

    def setUp(self):
        self.patch_kho = patch(
            "customer_service.KhoKhachHang"
        )
        self.mock_kho_class = self.patch_kho.start()

        self.kho_khach_hang = self.mock_kho_class.return_value
        self.dich_vu = DichVuKhachHang()

        self.khach_hang = KhachHang(
            ma_kh="KH_TEST",
            ho_ten="Nguyen Van An",
            so_dien_thoai="0912345678",
            email="an@example.com",
            dia_chi="Hue",
            chieu_cao=160,
            vong_nguc=85,
            vong_eo=65,
            vong_mong=90,
            dai_ao=100
        )

    def tearDown(self):
        self.patch_kho.stop()

    # Kiem tra thong tin khach hang hop le
    def test_thong_tin_khach_hang_hop_le(self):
        hop_le, thong_bao = (
            self.dich_vu.kiem_tra_thong_tin(
                self.khach_hang
            )
        )

        self.assertTrue(hop_le)

    # Kiem tra ma khach hang rong
    def test_ma_khach_hang_rong(self):
        self.khach_hang.ma_kh = ""

        hop_le, thong_bao = (
            self.dich_vu.kiem_tra_thong_tin(
                self.khach_hang
            )
        )

        self.assertFalse(hop_le)

    # Kiem tra ma khach hang vuot qua gioi han
    def test_ma_khach_hang_qua_dai(self):
        self.khach_hang.ma_kh = "K" * 31

        hop_le, thong_bao = (
            self.dich_vu.kiem_tra_thong_tin(
                self.khach_hang
            )
        )

        self.assertFalse(hop_le)

    # Kiem tra them khach hang thanh cong
    def test_them_khach_hang_thanh_cong(self):
        self.kho_khach_hang.tim_khach_hang_theo_ma.return_value = None

        ket_qua, thong_bao = (
            self.dich_vu.them_khach_hang(
                self.khach_hang
            )
        )

        self.assertTrue(ket_qua)
        self.kho_khach_hang.them_khach_hang.assert_called_once_with(
            self.khach_hang
        )

    # Kiem tra khong them khach hang trung ma
    def test_them_khach_hang_bi_trung_ma(self):
        self.kho_khach_hang.tim_khach_hang_theo_ma.return_value = (
            self.khach_hang
        )

        ket_qua, thong_bao = (
            self.dich_vu.them_khach_hang(
                self.khach_hang
            )
        )

        self.assertFalse(ket_qua)
        self.kho_khach_hang.them_khach_hang.assert_not_called()

    # Kiem tra cap nhat thong tin khach hang
    def test_cap_nhat_khach_hang_thanh_cong(self):
        self.kho_khach_hang.tim_khach_hang_theo_ma.return_value = (
            self.khach_hang
        )
        self.kho_khach_hang.cap_nhat_khach_hang.return_value = True

        ket_qua, thong_bao = (
            self.dich_vu.chinh_sua_khach_hang(
                self.khach_hang
            )
        )

        self.assertTrue(ket_qua)
        self.kho_khach_hang.cap_nhat_khach_hang.assert_called_once_with(
            self.khach_hang
        )

    # Kiem tra khong cap nhat khach hang khong ton tai
    def test_cap_nhat_khach_hang_khong_ton_tai(self):
        self.kho_khach_hang.tim_khach_hang_theo_ma.return_value = None

        ket_qua, thong_bao = (
            self.dich_vu.chinh_sua_khach_hang(
                self.khach_hang
            )
        )

        self.assertFalse(ket_qua)
        self.kho_khach_hang.cap_nhat_khach_hang.assert_not_called()


    # Kiem tra cap nhat so do thanh cong
    def test_cap_nhat_so_do_thanh_cong(self):
        self.kho_khach_hang.tim_khach_hang_theo_ma.return_value = (
            self.khach_hang
        )
        self.kho_khach_hang.cap_nhat_so_do_khach_hang.return_value = True

        ket_qua, thong_bao = (
            self.dich_vu.cap_nhat_so_do_khach_hang(
                self.khach_hang
            )
        )

        self.assertTrue(ket_qua)
        self.kho_khach_hang.cap_nhat_so_do_khach_hang.assert_called_once_with(
            self.khach_hang
        )

    # Kiem tra khong cap nhat so do khi khach hang khong ton tai
    def test_cap_nhat_so_do_khach_hang_khong_ton_tai(self):
        self.kho_khach_hang.tim_khach_hang_theo_ma.return_value = None

        ket_qua, thong_bao = (
            self.dich_vu.cap_nhat_so_do_khach_hang(
                self.khach_hang
            )
        )

        self.assertFalse(ket_qua)
        self.kho_khach_hang.cap_nhat_so_do_khach_hang.assert_not_called()

    # Kiem tra khong cho phep bo trong toan bo so do
    def test_cap_nhat_so_do_deu_trong(self):
        khach_hang = KhachHang(
            ma_kh="KH_TEST",
            ho_ten="Nguyen Van An"
        )

        ket_qua, thong_bao = (
            self.dich_vu.cap_nhat_so_do_khach_hang(
                khach_hang
            )
        )

        self.assertFalse(ket_qua)
        self.kho_khach_hang.cap_nhat_so_do_khach_hang.assert_not_called()

    # Kiem tra so do phai lon hon 0
    def test_cap_nhat_so_do_khong_hop_le(self):
        self.khach_hang.chieu_cao = -160

        ket_qua, thong_bao = (
            self.dich_vu.cap_nhat_so_do_khach_hang(
                self.khach_hang
            )
        )

        self.assertFalse(ket_qua)
        self.kho_khach_hang.cap_nhat_so_do_khach_hang.assert_not_called()

    # Kiem tra so do vuot gioi han decimal(6,2)
    def test_cap_nhat_so_do_vuot_gioi_han(self):
        self.khach_hang.chieu_cao = 10000

        ket_qua, thong_bao = (
            self.dich_vu.cap_nhat_so_do_khach_hang(
                self.khach_hang
            )
        )

        self.assertFalse(ket_qua)
        self.kho_khach_hang.cap_nhat_so_do_khach_hang.assert_not_called()

    # Kiem tra khong chap nhan gia tri NaN
    def test_cap_nhat_so_do_nan(self):
        self.khach_hang.chieu_cao = float("nan")

        ket_qua, thong_bao = (
            self.dich_vu.cap_nhat_so_do_khach_hang(
                self.khach_hang
            )
        )

        self.assertFalse(ket_qua)
        self.kho_khach_hang.cap_nhat_so_do_khach_hang.assert_not_called()

    # Kiem tra khong chap nhan gia tri vo cuc
    def test_cap_nhat_so_do_vo_cuc(self):
        self.khach_hang.chieu_cao = float("inf")

        ket_qua, thong_bao = (
            self.dich_vu.cap_nhat_so_do_khach_hang(
                self.khach_hang
            )
        )

        self.assertFalse(ket_qua)
        self.kho_khach_hang.cap_nhat_so_do_khach_hang.assert_not_called()

    # Kiem tra khong chap nhan True hoac False lam so do
    def test_cap_nhat_so_do_kieu_boolean(self):
        self.khach_hang.chieu_cao = True

        ket_qua, thong_bao = (
            self.dich_vu.cap_nhat_so_do_khach_hang(
                self.khach_hang
            )
        )

        self.assertFalse(ket_qua)
        self.kho_khach_hang.cap_nhat_so_do_khach_hang.assert_not_called()

    # Kiem tra khong chap nhan so do duoi dang chuoi
    def test_cap_nhat_so_do_kieu_chuoi(self):
        self.khach_hang.chieu_cao = "160cm"

        ket_qua, thong_bao = (
            self.dich_vu.cap_nhat_so_do_khach_hang(
                self.khach_hang
            )
        )

        self.assertFalse(ket_qua)
        self.kho_khach_hang.tim_khach_hang_theo_ma.assert_not_called()
        self.kho_khach_hang.cap_nhat_so_do_khach_hang.assert_not_called()

if __name__ == "__main__":
    unittest.main()
