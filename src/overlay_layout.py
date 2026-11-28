"""Bố cục (hình học thuần) của cửa sổ nhân vật: không phụ thuộc Qt nên kiểm thử được.

Cửa sổ lớn hơn ảnh nhân vật để chứa các thành phần vẽ thêm, xếp CHỒNG THEO CHIỀU DỌC phía trên đầu
nhân vật (toạ độ cục bộ, y hướng xuống)::

        +--------------------------+  <- 0
        |  [ ⏳ 01:25:30 ]         |  hàng đếm ngược (Focus Mode): bong bóng + mũi nhọn chỉ xuống
        |        \\/                |
        |   (nhẫn)   (hộp quà)     |  hàng biểu tượng: nhẫn lệch trái, hộp quà lệch phải; một mình thì ở giữa
        |   .---- nhân vật ----.   |  <- sprite.y (đường cơ sở); nhân vật lơ lửng quanh đường này
        |   |                  |   |
        +--------------------------+

- Các hàng có chiều cao CỐ ĐỊNH (``TOP_PAD``) dù có hiện hay không, nên cửa sổ không bao giờ đổi kích
  thước khi biểu tượng xuất hiện / biến mất (không giật, điểm "chân" nhân vật đứng yên).
- Hai hàng không bao giờ đè lên nhau; hàng đếm ngược nằm trên hàng biểu tượng, nên khung đếm ngược
  không đè hộp quà / nhẫn. Cả hai nằm trong cửa sổ nên không thể bị cắt mép.
- Cửa sổ rộng hơn ảnh khi ảnh hẹp (``MIN_CONTENT_W``) để khung đếm ngược luôn lọt vào, cộng thêm
  ``SIDE_PAD`` mỗi bên làm chỗ cho hạt sáng / cánh hoa bay ra ngoài thân nhân vật.
- ``used_top`` là cạnh trên của phần đang dùng, để bong bóng phụ đề (cửa sổ riêng) neo NGAY PHÍA TRÊN
  mà không đè lên hàng nào.
"""
from __future__ import annotations

import math
from typing import NamedTuple

ICON = 38  # cạnh biểu tượng (hộp quà / nhẫn)
ICON_GAP = 10  # khoảng cách giữa hai biểu tượng khi cùng hiện
ICON_BOB = 3  # biên độ nhấp nhô
ICON_ROW_H = ICON + 2 * ICON_BOB + 4

COUNTDOWN_W = 136
COUNTDOWN_H = 30
TAIL_H = 9
COUNTDOWN_ROW_H = COUNTDOWN_H + TAIL_H + 8

TOP_PAD = ICON_ROW_H + COUNTDOWN_ROW_H  # luôn dành đủ chỗ cho cả hai hàng
SIDE_PAD = 24
MIN_CONTENT_W = 170
_ROW_GAP = 4  # khoảng hở giữa các hàng / giữa hàng với đỉnh đầu

# Chỗ đệm trong suốt chừa sẵn phía TRÊN và DƯỚI ảnh nhân vật để nó dao động bên trong cửa sổ: cửa sổ hệ điều hành
# đứng yên hoàn toàn khi lơ lửng (không gọi move() mỗi khung hình nên không bị nhảy từng pixel nguyên).
FLOAT_PAD = 16  # px, mỗi phía
FLOAT_MAX_AMP = FLOAT_PAD - 2.0  # biên độ lớn nhất được phép: luôn còn 2 px an toàn cho viền lọc song tuyến tính


class Box(NamedTuple):
    x: float
    y: float
    w: float
    h: float

    @property
    def right(self) -> float:
        return self.x + self.w

    @property
    def bottom(self) -> float:
        return self.y + self.h

    def contains(self, px: float, py: float) -> bool:
        return self.x <= px < self.x + self.w and self.y <= py < self.y + self.h

    def intersects(self, other: "Box") -> bool:
        return self.x < other.right and other.x < self.right and self.y < other.bottom and other.y < self.bottom

    def shifted(self, dx: float = 0.0, dy: float = 0.0) -> "Box":
        return Box(self.x + dx, self.y + dy, self.w, self.h)


class Layout(NamedTuple):
    width: int
    height: int
    sprite: Box  # vị trí ảnh nhân vật ở đường cơ sở (chưa cộng độ lơ lửng)
    float_pad: int  # chỗ chừa trên / dưới cho nhân vật lơ lửng
    icons: dict  # tên biểu tượng ("ring" / "gift") -> Box (chưa cộng nhấp nhô / lơ lửng)
    countdown: Box | None  # thân bong bóng đếm ngược
    tail_tip: tuple[float, float] | None  # mũi nhọn của bong bóng đếm ngược
    used_top: float  # cạnh trên của phần cao nhất đang dùng (đã tính biên độ lơ lửng)


def float_pad_for(amp: float) -> int:
    """Chỗ đệm trên / dưới (px): tối thiểu ``FLOAT_PAD`` (±16 px), hoặc rộng hơn nếu biên độ đòi hỏi."""
    return max(FLOAT_PAD, math.ceil(amp) + 2)


def compute_layout(
    sprite_w: int,
    sprite_h: int,
    amp: float,
    icons: tuple[str, ...] = (),
    countdown: bool = False,
) -> Layout:
    """Tính bố cục cho ảnh ``sprite_w x sprite_h``, biên độ lơ lửng ``amp``, các biểu tượng đang hiện
    (thứ tự trái -> phải) và khung đếm ngược."""
    pad = float_pad_for(amp)
    width = max(sprite_w, MIN_CONTENT_W) + 2 * SIDE_PAD
    height = TOP_PAD + pad + sprite_h + pad
    sprite = Box((width - sprite_w) / 2, TOP_PAD + pad, sprite_w, sprite_h)
    cx = width / 2

    icon_boxes: dict[str, Box] = {}
    icon_y = sprite.y - ICON - ICON_BOB - _ROW_GAP
    count = len(icons)
    if count:
        total = count * ICON + (count - 1) * ICON_GAP
        left = cx - total / 2
        for i, name in enumerate(icons):
            icon_boxes[name] = Box(left + i * (ICON + ICON_GAP), icon_y, ICON, ICON)

    # Đáy của chồng "đếm ngược": ngay trên hàng biểu tượng (nếu có) hoặc trên đỉnh đầu
    stack_bottom = (icon_y - ICON_BOB - _ROW_GAP) if count else (sprite.y - _ROW_GAP)
    body: Box | None = None
    tip: tuple[float, float] | None = None
    if countdown:
        tip = (cx, stack_bottom)
        body = Box(cx - COUNTDOWN_W / 2, stack_bottom - TAIL_H - COUNTDOWN_H, COUNTDOWN_W, COUNTDOWN_H)

    tops = [sprite.y - amp]
    tops += [box.y - ICON_BOB for box in icon_boxes.values()]
    if body is not None:
        tops.append(body.y - 2)
    return Layout(width, height, sprite, pad, icon_boxes, body, tip, min(tops))


# ---------------------------------------------------------------------- nội suy (nhẫn quay về chỗ cũ)
RING_RETURN_S = 0.28  # thời gian nhẫn bay về vị trí neo khi thả ra ngoài nhân vật


def ease_out_cubic(t: float) -> float:
    """0 -> 1 nhanh lúc đầu rồi chậm dần (``t`` được kẹp vào [0, 1])."""
    t = min(1.0, max(0.0, t))
    return 1.0 - (1.0 - t) ** 3


def lerp_point(start: tuple[float, float], end: tuple[float, float], t: float) -> tuple[float, float]:
    """Điểm nằm giữa ``start`` và ``end`` theo ``t`` đã làm mượt (ease-out)."""
    k = ease_out_cubic(t)
    return start[0] + (end[0] - start[0]) * k, start[1] + (end[1] - start[1]) * k


def clamp_point(point: tuple[float, float], width: float, height: float, margin: float = 0.0) -> tuple[float, float]:
    """Giữ ``point`` trong khung ``width x height`` (nhẫn đang kéo không bị cắt ra ngoài cửa sổ)."""
    return min(max(point[0], margin), width - margin), min(max(point[1], margin), height - margin)
