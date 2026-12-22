from datetime import datetime, time, timedelta
from typing import Optional, Tuple


def parse_date_range(
    start_str: Optional[str],
    end_str: Optional[str],
    default_days: int = 30,
) -> Tuple[datetime, datetime]:
    """Chuẩn hóa tham số lọc ngày [start_dt, end_dt) cho báo cáo.

    - Nếu thiếu cả 2: lấy `default_days` ngày gần nhất tính đến cuối hôm nay.
    - Nếu start > end: ném ValueError để route trả về 400.
    - end_dt được cộng thêm 1 ngày ở mốc 00:00:00 để dùng thuận tiện với `< @end_dt`.
    """
    today = datetime.now().date()

    if not start_str and not end_str:
        end_date = today
        start_date = today - timedelta(days=default_days - 1)
    else:
        try:
            start_date = datetime.strptime(start_str, "%Y-%m-%d").date() if start_str else today - timedelta(days=default_days - 1)
            end_date = datetime.strptime(end_str, "%Y-%m-%d").date() if end_str else today
        except ValueError as exc:
            raise ValueError("Định dạng ngày phải là YYYY-MM-DD.") from exc

    if start_date > end_date:
        raise ValueError("Ngày bắt đầu không được lớn hơn ngày kết thúc.")

    start_dt = datetime.combine(start_date, time.min)
    end_exclusive_dt = datetime.combine(end_date + timedelta(days=1), time.min)
    return start_dt, end_exclusive_dt