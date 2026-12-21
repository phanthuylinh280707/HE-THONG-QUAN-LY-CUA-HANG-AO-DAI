
import unittest
from datetime import date
from unittest.mock import Mock

from appointment import LichHen
from appointment_service import DichVuLichHen


class TestDichVuLichHen(unittest.TestCase):

    def setUp(self):
        self.kho_lich_hen = Mock()
        self.dich_vu = DichVuLichHen(self.kho_lich_hen)

        self.lich_hen = LichHen(
            ma_lich_hen="LH001",
            ma_kh="KH001",
            ngay_thu_do=date(2026, 12, 13),
            ngay_hen_giao_ao=date(2026, 12, 20),
            trang_thai="Đã đặt",
            ghi_chu="Thu do ao dai"
        )

    # Kiem tra trang thai mac dinh cua lich hen
    def test_trang_thai_mac_dinh(self):
        lich_hen_moi = LichHen(
            ma_lich_hen="LH002",
            ma_kh="KH001",
            ngay_thu_do=date(2026, 12, 21)
        )

        self.assertEqual(lich_hen_moi.trang_thai, "Đã đặt")

    # Kiem tra them lich hen
    def test_them_lich_hen_thanh_cong(self):
        ket_qua, thong_bao = self.dich_vu.them_lich_hen(
            self.lich_hen
        )

        self.assertTrue(ket_qua)
        self.kho_lich_hen.them_lich_hen.assert_called_once_with(
            self.lich_hen
        )

    # Kiem tra ma lich hen rong
    def test_them_lich_hen_thieu_ma(self):
        self.lich_hen.ma_lich_hen = ""

        ket_qua, thong_bao = self.dich_vu.them_lich_hen(
            self.lich_hen
        )

        self.assertFalse(ket_qua)

    # Kiem tra tim lich hen
    def test_tim_lich_hen_thanh_cong(self):
        self.kho_lich_hen.tim_lich_hen_theo_ma.return_value = (
            self.lich_hen
        )

        ket_qua, du_lieu = self.dich_vu.tim_lich_hen_theo_ma(
            "LH001"
        )

        self.assertTrue(ket_qua)
        self.assertEqual(du_lieu, self.lich_hen)

    # Kiem tra tim lich hen voi ma rong
    def test_tim_lich_hen_thieu_ma(self):
        ket_qua, thong_bao = self.dich_vu.tim_lich_hen_theo_ma("")

        self.assertFalse(ket_qua)

    # Kiem tra cap nhat lich hen
    def test_cap_nhat_lich_hen_thanh_cong(self):
        self.kho_lich_hen.cap_nhat_lich_hen.return_value = True

        ket_qua, thong_bao = self.dich_vu.cap_nhat_lich_hen(
            self.lich_hen
        )

        self.assertTrue(ket_qua)
        self.kho_lich_hen.cap_nhat_lich_hen.assert_called_once_with(
            self.lich_hen
        )


if __name__ == "__main__":
    unittest.main()
