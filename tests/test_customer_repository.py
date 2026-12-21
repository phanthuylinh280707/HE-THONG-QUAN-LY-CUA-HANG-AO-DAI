
import unittest
from unittest.mock import Mock, patch

from customer import KhachHang
from customer_repository import KhoKhachHang


class TestKhoKhachHang(unittest.TestCase):

    def setUp(self):
        self.kho = KhoKhachHang()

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

        self.ket_noi = Mock()
        self.con_tro = Mock()

        self.ket_noi.cursor.return_value = self.con_tro

    # Kiem tra them khach hang va so do thanh cong
    @patch("customer_repository.pyodbc.connect")
    def test_them_khach_hang_va_so_do_thanh_cong(self, mock_connect):
        mock_connect.return_value = self.ket_noi

        ket_qua = self.kho.them_khach_hang(self.khach_hang)

        self.assertTrue(ket_qua)
        self.assertEqual(self.con_tro.execute.call_count, 2)
        self.ket_noi.commit.assert_called_once()
        self.ket_noi.rollback.assert_not_called()
        self.ket_noi.close.assert_called_once()

    # Kiem tra rollback neu them so do bi loi
    @patch("customer_repository.pyodbc.connect")
    def test_them_khach_hang_rollback_khi_loi_so_do(self, mock_connect):
        mock_connect.return_value = self.ket_noi

        self.con_tro.execute.side_effect = [
            None,
            Exception("Loi them so do")
        ]

        with self.assertRaises(Exception):
            self.kho.them_khach_hang(self.khach_hang)

        self.ket_noi.rollback.assert_called_once()
        self.ket_noi.commit.assert_not_called()
        self.ket_noi.close.assert_called_once()

    # Kiem tra chi them khach hang khi khong co so do
    @patch("customer_repository.pyodbc.connect")
    def test_them_khach_hang_khong_co_so_do(self, mock_connect):
        mock_connect.return_value = self.ket_noi

        khach_hang = KhachHang(
            ma_kh="KH_TEST",
            ho_ten="Nguyen Van An"
        )

        ket_qua = self.kho.them_khach_hang(khach_hang)

        self.assertTrue(ket_qua)
        self.con_tro.execute.assert_called_once()
        self.ket_noi.commit.assert_called_once()
        self.ket_noi.rollback.assert_not_called()

    # Kiem tra cap nhat so do thanh cong
    @patch("customer_repository.pyodbc.connect")
    def test_cap_nhat_so_do_thanh_cong(self, mock_connect):
        mock_connect.return_value = self.ket_noi

        ket_qua = self.kho.cap_nhat_so_do_khach_hang(
            self.khach_hang
        )

        self.assertTrue(ket_qua)
        self.con_tro.execute.assert_called_once()
        self.ket_noi.commit.assert_called_once()
        self.ket_noi.rollback.assert_not_called()

        tham_so = self.con_tro.execute.call_args[0][1:]

        self.assertEqual(len(tham_so), 13)
        self.assertEqual(tham_so[0], "KH_TEST")
        self.assertEqual(tham_so[1:6], (160, 85, 65, 90, 100))

    # Kiem tra khong ket noi database khi tat ca so do deu trong
    @patch("customer_repository.pyodbc.connect")
    def test_khong_cap_nhat_khi_so_do_deu_trong(self, mock_connect):
        khach_hang = KhachHang(
            ma_kh="KH_TEST",
            ho_ten="Nguyen Van An"
        )

        ket_qua = self.kho.cap_nhat_so_do_khach_hang(
            khach_hang
        )

        self.assertFalse(ket_qua)
        mock_connect.assert_not_called()

    # Kiem tra tim khach hang thanh cong
    @patch("customer_repository.pyodbc.connect")
    def test_tim_khach_hang_theo_ma_thanh_cong(self, mock_connect):
        mock_connect.return_value = self.ket_noi

        self.con_tro.fetchone.return_value = (
            "KH_TEST",
            "Nguyen Van An",
            "0912345678",
            "an@example.com",
            "Hue",
            160,
            85,
            65,
            90,
            100
        )

        ket_qua = self.kho.tim_khach_hang_theo_ma("KH_TEST")

        self.assertIsNotNone(ket_qua)
        self.assertEqual(ket_qua.ma_kh, "KH_TEST")
        self.assertEqual(ket_qua.ho_ten, "Nguyen Van An")
        self.assertEqual(ket_qua.so_dien_thoai, "0912345678")
        self.assertEqual(ket_qua.email, "an@example.com")
        self.assertEqual(ket_qua.dia_chi, "Hue")
        self.assertEqual(ket_qua.chieu_cao, 160.0)
        self.assertEqual(ket_qua.vong_nguc, 85.0)
        self.assertEqual(ket_qua.vong_eo, 65.0)
        self.assertEqual(ket_qua.vong_mong, 90.0)
        self.assertEqual(ket_qua.dai_ao, 100.0)

        self.con_tro.execute.assert_called_once()
        self.ket_noi.close.assert_called_once()

    # Kiem tra khong tim thay khach hang
    @patch("customer_repository.pyodbc.connect")
    def test_tim_khach_hang_theo_ma_khong_ton_tai(self, mock_connect):
        mock_connect.return_value = self.ket_noi
        self.con_tro.fetchone.return_value = None

        ket_qua = self.kho.tim_khach_hang_theo_ma("KH_KHONG_TON_TAI")

        self.assertIsNone(ket_qua)
        self.con_tro.execute.assert_called_once()
        self.ket_noi.close.assert_called_once()
    
    # Kiem tra cap nhat thong tin co ban thanh cong
    @patch("customer_repository.pyodbc.connect")
    def test_cap_nhat_khach_hang_thanh_cong(self, mock_connect):
        mock_connect.return_value = self.ket_noi
        self.con_tro.rowcount = 1

        ket_qua = self.kho.cap_nhat_khach_hang(
            self.khach_hang
        )

        self.assertTrue(ket_qua)
        self.con_tro.execute.assert_called_once()
        self.ket_noi.commit.assert_called_once()
        self.ket_noi.rollback.assert_not_called()

        tham_so = self.con_tro.execute.call_args[0][1:]

        self.assertEqual(
            tham_so,
            (
                "Nguyen Van An",
                "0912345678",
                "an@example.com",
                "Hue",
                "KH_TEST"
            )
        )

    # Kiem tra khong cap nhat khi khong co khach hang
    @patch("customer_repository.pyodbc.connect")
    def test_cap_nhat_khach_hang_khong_tim_thay(self, mock_connect):
        mock_connect.return_value = self.ket_noi
        self.con_tro.rowcount = 0

        ket_qua = self.kho.cap_nhat_khach_hang(
            self.khach_hang
        )

        self.assertFalse(ket_qua)
        self.con_tro.execute.assert_called_once()
        self.ket_noi.commit.assert_called_once()
        self.ket_noi.rollback.assert_not_called()


if __name__ == "__main__":
    unittest.main()
