"""Điểm tương tác (Affinity) và hộp quà: các quy tắc thuần tính toán, không phụ thuộc giao diện.

- Mỗi tương tác hợp lệ (nhấp 1-5 lần liên tiếp, hoặc nhấn giữ Pledge) cộng +1 điểm cho nhân vật.
- Bậc thoại ``Affinity`` khi nhấp 5 lần liên tiếp theo điểm của nhân vật:
      0 - 49 Stranger | 50 - 99 Friendly | 100 - 149 Like | từ 150 Love
  Trang phục cưới (Oath Skin) luôn dùng bậc cao nhất (Love) mà không cần tích điểm.
- Hộp quà ``Present`` xuất hiện ở mỗi mốc 1000, 2000, 3000... điểm.
"""
from __future__ import annotations

from dataclasses import dataclass

from .models import (
    VOICE_AFFINITY_FRIENDLY,
    VOICE_AFFINITY_LIKE,
    VOICE_AFFINITY_STRANGER,
    VOICE_LOVE,
)

STRANGER, FRIENDLY, LIKE, LOVE = "stranger", "friendly", "like", "love"

LOVE_POINTS = 150  # mốc để mở khóa Love (và để hiện Nhẫn Tuyên Thệ ở giai đoạn sau)
MILESTONES = (50, 100, 150)  # các mốc thăng cấp có thông báo
GIFT_STEP = 1000

# (điểm tối thiểu, bậc) từ cao xuống thấp
_TIERS = ((LOVE_POINTS, LOVE), (100, LIKE), (50, FRIENDLY), (0, STRANGER))

TIER_VOICES: dict[str, tuple[str, ...]] = {
    STRANGER: VOICE_AFFINITY_STRANGER,
    FRIENDLY: VOICE_AFFINITY_FRIENDLY,
    LIKE: VOICE_AFFINITY_LIKE,
    LOVE: VOICE_LOVE,
}
TIER_NAMES = {STRANGER: "Stranger", FRIENDLY: "Friendly", LIKE: "Like", LOVE: "Love"}
TIER_FROM_POINTS = {STRANGER: 0, FRIENDLY: 50, LIKE: 100, LOVE: LOVE_POINTS}


def tier_for_points(points: int) -> str:
    """Bậc thân mật theo điểm (không xét trang phục cưới)."""
    for minimum, tier in _TIERS:
        if points >= minimum:
            return tier
    return STRANGER


def effective_tier(points: int, oath_skin: bool) -> str:
    """Bậc thoại thực sự được dùng: trang phục cưới luôn là Love."""
    return LOVE if oath_skin else tier_for_points(points)


def tier_label(points: int, oath_skin: bool) -> str:
    """Nhãn hiển thị: "Friendly", hoặc "Love (Oath Skin)" khi đang mặc trang phục cưới."""
    name = TIER_NAMES[effective_tier(points, oath_skin)]
    return f"{name} (Oath Skin)" if oath_skin else name


def milestone_reached(points: int) -> int | None:
    """Điểm vừa tăng lên ``points``: có phải vừa chạm đúng mốc thăng cấp 50 / 100 / 150 không?"""
    return points if points in MILESTONES else None


def milestone_text(points: int) -> str:
    """"Friendly (50)" cho mốc 50, "Like (100)", "Love (150)"."""
    return f"{TIER_NAMES[tier_for_points(points)]} ({points})"


def gift_milestone(points: int) -> int | None:
    """Điểm vừa tăng lên ``points``: có chạm mốc hộp quà (1000, 2000...) không?"""
    return points if points >= GIFT_STEP and points % GIFT_STEP == 0 else None


def next_gift_milestone(points: int) -> int:
    """Mốc hộp quà kế tiếp: ((điểm // 1000) + 1) * 1000."""
    return (max(0, points) // GIFT_STEP + 1) * GIFT_STEP


@dataclass(frozen=True)
class CharacterStatus:
    """Ảnh chụp trạng thái tương tác của nhân vật đang hiển thị (cho khung trạng thái ở cửa sổ Cài đặt)."""

    ship_name: str = ""  # rỗng = chưa có nhân vật
    points: int = 0
    tier: str = STRANGER  # bậc thoại đang áp dụng (đã tính trang phục cưới)
    oath_skin: bool = False  # đang mặc trang phục cưới
    next_gift: int = GIFT_STEP
    pending: tuple[int, ...] = ()  # các mốc hộp quà đang chờ mở
    oathed: bool = False  # nhân vật đã được trao Nhẫn Tuyên Thệ


def oath_status_key(oathed: bool, oath_skin: bool) -> str:
    """Khoá chuỗi hiển thị "Trạng thái Tuyên thệ": chưa trao nhẫn / đã trao nhẫn / đang mặc Oath Skin
    (vừa đã trao nhẫn vừa đang mặc Oath Skin thì ghi cả hai)."""
    if oathed and oath_skin:
        return "settings.oath_done_skin"
    if oathed:
        return "settings.oath_done"
    if oath_skin:
        return "settings.oath_skin"
    return "settings.oath_none"


def build_status(
    ship_name: str,
    points: int,
    oath_skin: bool,
    pending: tuple[int, ...] | list[int] = (),
    oathed: bool = False,
) -> CharacterStatus:
    return CharacterStatus(
        ship_name=ship_name,
        points=points,
        tier=effective_tier(points, oath_skin),
        oath_skin=oath_skin,
        next_gift=next_gift_milestone(points),
        pending=tuple(pending),
        oathed=oathed,
    )
