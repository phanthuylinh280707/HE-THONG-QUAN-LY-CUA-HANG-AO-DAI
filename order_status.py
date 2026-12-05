from datetime import datetime
from sqlalchemy import text

ALLOWED_STATUSES = {
    "chờ xác nhận",
    "đã xác nhận",
    "đang chuẩn bị hàng",
    "đang giao hàng",
    "hoàn thành",
    "đã hủy",
}

VALID_TRANSITIONS = {
    "chờ xác nhận": {"đã xác nhận", "đang chuẩn bị hàng", "đã hủy"},
    "đã xác nhận": {"đang chuẩn bị hàng", "đang giao hàng", "đã hủy"},
    "đang chuẩn bị hàng": {"đang giao hàng", "hoàn thành", "đã hủy"},
    "đang giao hàng": {"hoàn thành", "đã hủy"},
    "hoàn thành": set(),
    "đã hủy": set(),
}


def update_order_status(
    session,
    order_id: str,
    new_status: str,
    staff_id: str | None = None,
    note: str | None = None,
    restock_on_cancel: bool = True,
):
    if not isinstance(new_status, str) or not new_status.strip():
        return False, "Trạng thái đơn hàng không hợp lệ."

    normalized_new = " ".join(new_status.strip().casefold().split())

    if normalized_new not in ALLOWED_STATUSES:
        return False, f"Trạng thái '{new_status}' không hợp lệ."

    try:
        order = session.execute(
            text("""
                SELECT MaDonHang, TrangThai
                FROM DON_HANG
                WHERE MaDonHang = :order_id
            """),
            {"order_id": order_id},
        ).mappings().first()

        if order is None:
            return False, "Đơn hàng không tồn tại."

        old_raw_status = order["TrangThai"] or ""
        normalized_old = " ".join(old_raw_status.strip().casefold().split())

        if normalized_old == normalized_new:
            return False, "Đơn hàng đang ở trạng thái này."

        if (
            normalized_old in VALID_TRANSITIONS
            and normalized_new not in VALID_TRANSITIONS[normalized_old]
        ):
            return (
                False,
                f"Không thể chuyển trạng thái từ '{old_raw_status}' sang '{new_status.strip()}'.",
            )

        session.execute(
            text("""
                UPDATE DON_HANG
                SET TrangThai = :new_status
                WHERE MaDonHang = :order_id
            """),
            {
                "new_status": normalized_new,
                "order_id": order_id,
            },
        )

        restocked_items = 0
        if normalized_new == "đã hủy" and restock_on_cancel:
            items = session.execute(
                text("""
                    SELECT MaChiTietSP, SoLuong
                    FROM CHI_TIET_DON_HANG
                    WHERE MaDonHang = :order_id
                """),
                {"order_id": order_id},
            ).mappings().all()

            for item in items:
                session.execute(
                    text("""
                        UPDATE CHI_TIET_SAN_PHAM
                        SET SoLuongTon = SoLuongTon + :qty
                        WHERE MaChiTietSP = :detail_id
                    """),
                    {
                        "qty": item["SoLuong"],
                        "detail_id": item["MaChiTietSP"],
                    },
                )
                restocked_items += 1

        session.execute(
            text("""
                INSERT INTO LICH_SU_TRANG_THAI (
                    MaDonHang,
                    MaNV,
                    TrangThaiCu,
                    TrangThaiMoi,
                    ThoiGianCapNhat,
                    GhiChu
                )
                VALUES (
                    :order_id,
                    :staff_id,
                    :old_status,
                    :new_status,
                    :updated_at,
                    :note
                )
            """),
            {
                "order_id": order_id,
                "staff_id": staff_id,
                "old_status": old_raw_status,
                "new_status": normalized_new,
                "updated_at": datetime.now(),
                "note": note,
            },
        )

        session.commit()

        return True, {
            "MaDonHang": order_id,
            "MaNV": staff_id,
            "TrangThaiCu": old_raw_status,
            "TrangThaiMoi": normalized_new,
            "SoDongHoanKho": restocked_items,
        }

    except Exception as error:
        session.rollback()
        return False, f"Không thể cập nhật trạng thái đơn hàng: {error}"