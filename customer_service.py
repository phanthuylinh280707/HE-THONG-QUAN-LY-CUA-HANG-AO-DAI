import math

try:
    import pyodbc
    _PYODBC_ERROR = pyodbc.Error
except ImportError:
    pyodbc = None
    _PYODBC_ERROR = OSError

from customer import KhachHang
from customer_repository import KhoKhachHang


class DichVuKhachHang:

    def __init__(self):
        self.kho_khach_hang = KhoKhachHang()

    # Kiem tra thong tin khach hang
    def kiem_tra_thong_tin(self, khach_hang):

        if not khach_hang.ma_kh:
            return False, "Ma khach hang khong duoc de trong!"

        if len(khach_hang.ma_kh) > 30:
            return False, "Ma khach hang toi da 30 ky tu!"

        if not khach_hang.ho_ten:
            return False, "Ho ten khach hang khong duoc de trong!"

        if len(khach_hang.ho_ten) > 120:
            return False, "Ho ten toi da 120 ky tu!"

        if khach_hang.so_dien_thoai:
            if len(khach_hang.so_dien_thoai) > 20:
                return False, "So dien thoai toi da 20 ky tu!"

            if not khach_hang.so_dien_thoai.isdigit():
                return False, "So dien thoai khong hop le!"

        if khach_hang.email:
            if len(khach_hang.email) > 120:
                return False, "Email toi da 120 ky tu!"

            if (
                "@" not in khach_hang.email
                or "." not in khach_hang.email.split("@")[-1]
            ):
                return False, "Email khong hop le!"

        if khach_hang.dia_chi:
            if len(khach_hang.dia_chi) > 255:
                return False, "Dia chi toi da 255 ky tu!"

        return True, "Thong tin hop le!"

    # Chuan hoa thong tin khach hang
    def chuan_hoa_thong_tin(self, khach_hang):

        khach_hang.ma_kh = khach_hang.ma_kh.strip()
        khach_hang.ho_ten = khach_hang.ho_ten.strip()

        khach_hang.so_dien_thoai = (
            khach_hang.so_dien_thoai.strip()
            if khach_hang.so_dien_thoai else None
        )

        khach_hang.email = (
            khach_hang.email.strip()
            if khach_hang.email else None
        )

        khach_hang.dia_chi = (
            khach_hang.dia_chi.strip()
            if khach_hang.dia_chi else None
        )

        return khach_hang

    # Chuc nang them khach hang
    def them_khach_hang(self, khach_hang):

        khach_hang = self.chuan_hoa_thong_tin(khach_hang)

        hop_le, thong_bao = self.kiem_tra_thong_tin(khach_hang)

        if not hop_le:
            return False, thong_bao

        try:
            khach_hang_cu = (
                self.kho_khach_hang.tim_khach_hang_theo_ma(
                    khach_hang.ma_kh
                )
            )

            if khach_hang_cu is not None:
                return False, "Ma khach hang da ton tai!"

            self.kho_khach_hang.them_khach_hang(khach_hang)

            return True, "Them khach hang thanh cong!"

        except _PYODBC_ERROR as loi:
            return False, f"Loi co so du lieu: {loi}"

    # Chuc nang chinh sua khach hang
    def chinh_sua_khach_hang(self, khach_hang):

        khach_hang = self.chuan_hoa_thong_tin(khach_hang)

        hop_le, thong_bao = self.kiem_tra_thong_tin(khach_hang)

        if not hop_le:
            return False, thong_bao

        try:
            khach_hang_cu = (
                self.kho_khach_hang.tim_khach_hang_theo_ma(
                    khach_hang.ma_kh
                )
            )

            if khach_hang_cu is None:
                return False, "Khong tim thay khach hang!"

            ket_qua = (
                self.kho_khach_hang.cap_nhat_khach_hang(
                    khach_hang
                )
            )

            if ket_qua:
                return True, "Chinh sua thong tin thanh cong!"

            return False, "Khong co thong tin nao duoc cap nhat!"

        except _PYODBC_ERROR as loi:
            return False, f"Loi co so du lieu: {loi}"


    # Chuc nang cap nhat so do khach hang
    def cap_nhat_so_do_khach_hang(self, khach_hang):

        if not khach_hang.ma_kh:
            return False, "Ma khach hang khong duoc de trong!"

        ma_kh = khach_hang.ma_kh.strip()

        cac_so_do = (
            khach_hang.chieu_cao,
            khach_hang.vong_nguc,
            khach_hang.vong_eo,
            khach_hang.vong_mong,
            khach_hang.dai_ao
        )

        if all(gia_tri is None for gia_tri in cac_so_do):
            return False, "Vui long nhap it nhat mot thong so do!"

        for gia_tri in cac_so_do:
            if gia_tri is not None:
                if isinstance(gia_tri, bool) or not isinstance(
                    gia_tri, (int, float)
                ):
                    return False, "So do phai la gia tri so!"

                if not math.isfinite(gia_tri):
                    return False, "So do phai la so huu han!"

                if gia_tri <= 0 or gia_tri > 9999.99:
                    return False, (
                        "So do phai lon hon 0 "
                        "va khong vuot qua 9999.99!"
                    )

        khach_hang.ma_kh = ma_kh

        try:
            khach_hang_cu = (
                self.kho_khach_hang.tim_khach_hang_theo_ma(
                    ma_kh
                )
            )

            if khach_hang_cu is None:
                return False, "Khong tim thay khach hang!"

            ket_qua = (
                self.kho_khach_hang.cap_nhat_so_do_khach_hang(
                    khach_hang
                )
            )

            if ket_qua:
                return True, "Cap nhat so do thanh cong!"

            return False, "Khong co thong tin so do duoc cap nhat!"

        except _PYODBC_ERROR as loi:
            return False, f"Loi co so du lieu: {loi}"

# Nhap thong tin khach hang
def nhap_thong_tin_khach_hang():

    return KhachHang(
        ma_kh=input("Ma khach hang: ").strip(),
        ho_ten=input("Ho ten: ").strip(),
        so_dien_thoai=input("So dien thoai: ").strip() or None,
        email=input("Email: ").strip() or None,
        dia_chi=input("Dia chi: ").strip() or None
    )


# Chuong trinh kiem thu hai chuc nang
def main():

    dich_vu = DichVuKhachHang()

    while True:

        print("\n===== QUAN LY KHACH HANG =====")
        print("1. Them thong tin khach hang")
        print("2. Chinh sua thong tin khach hang")
        print("0. Thoat chuong trinh")

        lua_chon = input("Nhap lua chon: ").strip()

        if lua_chon == "1":

            print("\n--- THEM THONG TIN KHACH HANG ---")

            khach_hang = nhap_thong_tin_khach_hang()

            thanh_cong, thong_bao = (
                dich_vu.them_khach_hang(khach_hang)
            )

            print(thong_bao)

        elif lua_chon == "2":

            print("\n--- CHINH SUA THONG TIN KHACH HANG ---")

            ma_kh = input(
                "Nhap ma khach hang can chinh sua: "
            ).strip()

            try:
                khach_hang_cu = (
                    dich_vu.kho_khach_hang.tim_khach_hang_theo_ma(
                        ma_kh
                    )
                )

                if khach_hang_cu is None:
                    print("Khong tim thay khach hang!")
                    continue

                print("\nThong tin hien tai:")
                print("Ho ten:", khach_hang_cu.ho_ten)
                print("So dien thoai:", khach_hang_cu.so_dien_thoai)
                print("Email:", khach_hang_cu.email)
                print("Dia chi:", khach_hang_cu.dia_chi)

                print("\nNhap thong tin moi.")
                print("De trong neu muon giu nguyen thong tin cu.")

                ho_ten = input("Ho ten moi: ").strip()
                so_dien_thoai = input("So dien thoai moi: ").strip()
                email = input("Email moi: ").strip()
                dia_chi = input("Dia chi moi: ").strip()

                khach_hang_moi = KhachHang(
                    ma_kh=ma_kh,
                    ho_ten=ho_ten or khach_hang_cu.ho_ten,
                    so_dien_thoai=(
                        so_dien_thoai
                        or khach_hang_cu.so_dien_thoai
                    ),
                    email=email or khach_hang_cu.email,
                    dia_chi=dia_chi or khach_hang_cu.dia_chi
                )

                thanh_cong, thong_bao = (
                    dich_vu.chinh_sua_khach_hang(
                        khach_hang_moi
                    )
                )

                print(thong_bao)

            except _PYODBC_ERROR as loi:
                print(f"Loi co so du lieu: {loi}")

        elif lua_chon == "0":

            print("Da thoat chuong trinh!")
            break

        else:
            print("Lua chon khong hop le!")


if __name__ == "__main__":
    main()
