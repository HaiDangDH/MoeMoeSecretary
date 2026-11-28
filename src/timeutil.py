"""Tiện ích thời gian thuần tính toán cho Focus Mode (không phụ thuộc giao diện)."""
from __future__ import annotations

import math

from .config import FOCUS_MAX


def split_hms(total: int) -> tuple[int, int, int]:
    total = max(0, min(FOCUS_MAX, int(total)))
    return total // 3600, total % 3600 // 60, total % 60


def join_hms(hours: int, minutes: int, seconds: int) -> int:
    return hours * 3600 + minutes * 60 + seconds


def format_hms(total: int) -> str:
    """3725 -> "01:02:05"."""
    h, m, s = split_hms(total)
    return f"{h:02d}:{m:02d}:{s:02d}"


def remaining_seconds(deadline: float, now: float) -> int:
    """Số giây còn lại (làm TRÒN LÊN, tối thiểu 0) so với thời điểm kết thúc ``deadline``.

    Tính từ đồng hồ đơn điệu thay vì trừ dần mỗi tick: không bị lệch khi timer chạy trễ, và khi máy ngủ
    / treo rồi chạy lại thì hết giờ ngay thay vì đếm tiếp phần đã trôi qua.
    """
    return max(0, math.ceil(deadline - now))
