
from models import db, StockLog


def ghi_nhan_bien_dong_kho(
    prod,
    loai_bien_dong,
    so_luong_thay_doi,
    ton_truoc,
    ma_tham_chieu=None,
    ghi_chu=None,
    user_id=None,
    kich_co=None
):
    """
    Ghi nhận một lần thay đổi số lượng tồn kho.
    Không commit tại đây để log và nghiệp vụ
    được lưu trong cùng một transaction.
    """

    log = StockLog(
        product_id=prod.id,

        ma_sp=prod.ma_sp,
        ten_sp=prod.ten_sp,

        kich_co=kich_co or prod.kich_co,
        mau_sac=prod.mau_sac,

        loai_bien_dong=loai_bien_dong,

        so_luong_thay_doi=so_luong_thay_doi,

        ton_truoc=ton_truoc,
        ton_sau=prod.so_luong_ton,

        ma_tham_chieu=ma_tham_chieu,

        ghi_chu=ghi_chu,

        user_id=user_id
    )

    db.session.add(log)

    return log
