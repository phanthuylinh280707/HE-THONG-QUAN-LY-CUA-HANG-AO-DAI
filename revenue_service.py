"""Dịch vụ lưu trữ và tổng hợp doanh thu hàng ngày / hàng tháng vĩnh viễn trong DB."""

from __future__ import annotations

from datetime import date, datetime, timezone

from models import Order, OrderItem, RevenueSummary, db


def _is_pos_channel(raw_channel: str | None) -> bool:
    return (raw_channel or "").strip().lower() in ("tại quầy", "tai_quay", "pos")


def _order_date(order: Order) -> date | None:
    if not order.ngay_dat:
        return None
    return order.ngay_dat.date() if isinstance(order.ngay_dat, datetime) else order.ngay_dat


def sync_revenue_summaries(commit: bool = True) -> dict[str, int]:
    """
    Đồng bộ toàn bộ bảng `tong_hop_doanh_thu` (theo ngày & theo tháng) từ bảng `Order`.
    Được gọi tự động mỗi khi tạo đơn mới (Online/POS), đổi trạng thái hoặc hủy đơn
    để doanh thu ngày/tháng luôn được lưu trữ đầy đủ và khớp 100% với đơn hàng.
    """
    valid_orders = Order.query.filter(Order.trang_thai != "Đã hủy").all()

    buckets: dict[tuple[str, str], dict] = {}
    for o in valid_orders:
        od = _order_date(o)
        if not od:
            continue

        amount = float(o.thanh_toan or 0.0)
        discount = float(o.giam_gia or 0.0)
        is_completed = o.trang_thai == "Hoàn thành"
        is_pos = _is_pos_channel(o.kenh_ban)

        for p_type, p_key in (("day", od.strftime("%Y-%m-%d")), ("month", od.strftime("%Y-%m"))):
            entry = buckets.setdefault(
                (p_type, p_key),
                {
                    "order_count": 0,
                    "completed_order_count": 0,
                    "online_order_count": 0,
                    "pos_order_count": 0,
                    "total_revenue": 0.0,
                    "completed_revenue": 0.0,
                    "online_revenue": 0.0,
                    "pos_revenue": 0.0,
                    "total_discount": 0.0,
                },
            )
            entry["order_count"] += 1
            entry["total_revenue"] += amount
            entry["total_discount"] += discount
            if is_completed:
                entry["completed_order_count"] += 1
                entry["completed_revenue"] += amount
            if is_pos:
                entry["pos_order_count"] += 1
                entry["pos_revenue"] += amount
            else:
                entry["online_order_count"] += 1
                entry["online_revenue"] += amount

    now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
    existing_rows = {
        (row.period_type, row.period_key): row for row in RevenueSummary.query.all()
    }

    # Cập nhật hoặc tạo mới từng kỳ ngày / tháng
    for key, stats in buckets.items():
        p_type, p_key = key
        row = existing_rows.get(key)
        if not row:
            row = RevenueSummary(period_type=p_type, period_key=p_key)
            db.session.add(row)
        row.order_count = stats["order_count"]
        row.completed_order_count = stats["completed_order_count"]
        row.online_order_count = stats["online_order_count"]
        row.pos_order_count = stats["pos_order_count"]
        row.total_revenue = round(stats["total_revenue"], 2)
        row.completed_revenue = round(stats["completed_revenue"], 2)
        row.online_revenue = round(stats["online_revenue"], 2)
        row.pos_revenue = round(stats["pos_revenue"], 2)
        row.total_discount = round(stats["total_discount"], 2)
        row.updated_at = now_utc

    # Nếu 1 ngày/tháng trước đó có đơn nhưng tất cả đã bị hủy -> giữ bản ghi với giá trị 0 thay vì mất dấu
    for key, row in existing_rows.items():
        if key not in buckets:
            row.order_count = 0
            row.completed_order_count = 0
            row.online_order_count = 0
            row.pos_order_count = 0
            row.total_revenue = 0.0
            row.completed_revenue = 0.0
            row.online_revenue = 0.0
            row.pos_revenue = 0.0
            row.total_discount = 0.0
            row.updated_at = now_utc

    if commit:
        db.session.commit()

    return {
        "days": sum(1 for t, _ in buckets if t == "day"),
        "months": sum(1 for t, _ in buckets if t == "month"),
    }


def get_persisted_revenue_rows(
    group_by: str = "day",
    from_date: date | None = None,
    to_date: date | None = None,
    only_completed: bool = False,
) -> list[dict]:
    """Lấy danh sách doanh thu theo ngày hoặc theo tháng đã lưu trong bảng `tong_hop_doanh_thu`."""
    sync_revenue_summaries(commit=True)

    query = RevenueSummary.query.filter_by(period_type=group_by).order_by(
        RevenueSummary.period_key.asc()
    )
    rows = query.all()

    result = []
    for row in rows:
        if group_by == "day":
            try:
                d = datetime.strptime(row.period_key, "%Y-%m-%d").date()
            except ValueError:
                continue
            if from_date and d < from_date:
                continue
            if to_date and d > to_date:
                continue
        else:
            from_ym = from_date.strftime("%Y-%m") if from_date else None
            to_ym = to_date.strftime("%Y-%m") if to_date else None
            if from_ym and row.period_key < from_ym:
                continue
            if to_ym and row.period_key > to_ym:
                continue

        if row.order_count <= 0 and row.total_revenue <= 0:
            continue

        item = row.to_dict()
        if only_completed:
            item["revenue"] = item["completed_revenue"]
            item["order_count"] = item["completed_order_count"]
        result.append(item)

    return result


def get_channel_breakdown(
    from_date: date | None = None,
    to_date: date | None = None,
    only_completed: bool = False,
) -> list[dict]:
    """Thống kê tỷ trọng kênh bán (Online vs Tại quầy) từ toàn bộ đơn hợp lệ (không gồm hủy)."""
    query = Order.query.filter(Order.trang_thai != "Đã hủy")
    if only_completed:
        query = query.filter(Order.trang_thai == "Hoàn thành")
    orders = query.all()

    stats = {
        "Online": {"channel": "Online", "label": "Online", "order_count": 0, "revenue": 0.0},
        "Tại quầy": {"channel": "Tại quầy", "label": "Tại quầy", "order_count": 0, "revenue": 0.0},
    }

    for o in orders:
        od = _order_date(o)
        if not od:
            continue
        if from_date and od < from_date:
            continue
        if to_date and od > to_date:
            continue

        key = "Tại quầy" if _is_pos_channel(o.kenh_ban) else "Online"
        stats[key]["order_count"] += 1
        stats[key]["revenue"] += float(o.thanh_toan or 0.0)

    out = []
    for key in ("Online", "Tại quầy"):
        row = stats[key]
        row["revenue"] = round(row["revenue"], 2)
        out.append(row)
    return out


def get_top_selling_products(
    limit: int = 5,
    from_date: date | None = None,
    to_date: date | None = None,
    only_completed: bool = False,
) -> list[dict]:
    """Top sản phẩm bán chạy nhất từ tất cả đơn không bị hủy (hoặc chỉ đơn hoàn thành)."""
    query = (
        db.session.query(
            OrderItem.product_id,
            OrderItem.ma_sp,
            OrderItem.ten_sp,
            db.func.sum(OrderItem.so_luong).label("total_qty"),
            db.func.sum(OrderItem.thanh_tien).label("total_rev"),
        )
        .join(Order, Order.id == OrderItem.order_id)
        .filter(Order.trang_thai != "Đã hủy")
    )
    if only_completed:
        query = query.filter(Order.trang_thai == "Hoàn thành")
    if from_date:
        query = query.filter(db.func.cast(Order.ngay_dat, db.Date) >= from_date)
    if to_date:
        query = query.filter(db.func.cast(Order.ngay_dat, db.Date) <= to_date)

    rows = (
        query.group_by(OrderItem.product_id, OrderItem.ma_sp, OrderItem.ten_sp)
        .order_by(db.desc("total_qty"), db.desc("total_rev"))
        .limit(limit)
        .all()
    )
    return [
        {
            "rank": idx,
            "product_id": r.product_id,
            "ma_sp": r.ma_sp,
            "ten_sp": r.ten_sp,
            "so_luong_ban": int(r.total_qty or 0),
            "doanh_thu": round(float(r.total_rev or 0.0), 2),
        }
        for idx, r in enumerate(rows, start=1)
    ]

def _safe_revenue_amount(value) -> float:
    if value is None or isinstance(value, bool):
        return 0.0
    try:
        amount = float(value)
    except (TypeError, ValueError):
        return 0.0
    if amount != amount or amount in (float("inf"), float("-inf")):
        return 0.0
    return max(0.0, amount)


def get_revenue_overview_stats() -> dict:
    """Tổng hợp các chỉ số doanh thu tổng quan (tổng thu, tỷ lệ hoàn thành, đơn TB, ngày cao nhất, tăng trưởng tháng)."""
    sync_revenue_summaries(commit=False)
    day_rows = (
        RevenueSummary.query.filter_by(period_type="day")
        .order_by(RevenueSummary.period_key.asc())
        .all()
    )
    month_rows = (
        RevenueSummary.query.filter_by(period_type="month")
        .order_by(RevenueSummary.period_key.asc())
        .all()
    )

    total_revenue = round(sum(_safe_revenue_amount(r.total_revenue) for r in day_rows), 2)
    completed_revenue = round(sum(_safe_revenue_amount(r.completed_revenue) for r in day_rows), 2)
    total_orders = sum(max(0, int(r.order_count or 0)) for r in day_rows)
    completed_orders = sum(max(0, int(r.completed_order_count or 0)) for r in day_rows)

    completion_rate = round((completed_orders / total_orders) * 100.0, 2) if total_orders > 0 else 0.0
    avg_order_value = round(total_revenue / total_orders, 2) if total_orders > 0 else 0.0

    best_day = None
    if day_rows:
        top_day = max(day_rows, key=lambda r: (_safe_revenue_amount(r.total_revenue), r.period_key))
        best_day = {
            "period": top_day.period_key,
            "label": top_day.to_dict()["label"],
            "revenue": round(_safe_revenue_amount(top_day.total_revenue), 2),
            "order_count": max(0, int(top_day.order_count or 0)),
        }

    monthly_growth_percent = None
    if len(month_rows) >= 2:
        prev_rev = _safe_revenue_amount(month_rows[-2].total_revenue)
        curr_rev = _safe_revenue_amount(month_rows[-1].total_revenue)
        if prev_rev > 0:
            monthly_growth_percent = round(((curr_rev - prev_rev) / prev_rev) * 100.0, 2)

    return {
        "total_revenue": total_revenue,
        "completed_revenue": completed_revenue,
        "total_orders": total_orders,
        "completed_orders": completed_orders,
        "completion_rate": completion_rate,
        "avg_order_value": avg_order_value,
        "best_day": best_day,
        "monthly_growth_percent": monthly_growth_percent,
    }