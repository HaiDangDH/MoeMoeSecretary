"""Mô phỏng hạt (cánh hoa, trái tim, tia sáng) cho nghi thức trao nhẫn và vệt sáng khi kéo nhẫn.

Thuần Python, không phụ thuộc Qt: ``overlay`` chỉ việc gọi ``step(dt)`` mỗi khung hình (dt tính từ đồng
hồ thực, nên chuyển động không phụ thuộc tốc độ khung hình) rồi vẽ ``items``. Nhờ vậy việc mô phỏng kiểm
thử được chính xác (có thể truyền ``random.Random`` cố định hạt giống).

Nghi thức trao nhẫn (``burst``) kéo dài ``CEREMONY_S`` (3.8 s) gồm:

* Hào quang vàng - hồng lan toả mềm từ tâm nhân vật trong ``GLOW_S`` (0.8 s) đầu (xem :func:`glow_curve`).
* ``55 - 75`` cánh hoa anh đào cỡ ``12 - 24 px``: khoảng 60% bắn toả lên từ điểm thả nhẫn rồi bị cản dần và
  chao lượn rơi chậm; phần còn lại rơi nhẹ từ phía trên đầu, xuất hiện trễ dần (``delay``) cho đến ~1.5 s.
* ``30 - 40`` hạt sáng lấp lánh (bắn toả lúc chạm nhẫn + lấp lánh quanh nhân vật) và vài trái tim bay lên.

Mọi hạt được tạo SẴN lúc ``burst`` với ``delay`` (thời gian chờ trước khi hiện) nên tổng số hạt xác định
ngay từ đầu và không hạt nào sống quá ``duration`` (``delay + life <= duration``).

Giữ nghi thức theo giọng nói (``set_hold``): phần mở màn trên giữ nguyên (3.8 s). Nếu câu thoại còn dài hơn, người
gọi bật ``set_hold(True)`` và từ ``AMBIENT_START_S`` trở đi hệ thống phát thêm mưa cánh hoa / hạt sáng / trái tim NHẸ
hơn (``AMBIENT_RATE`` hạt mỗi giây) để hiệu ứng không đứt quãng. Khi giọng nói hết, ``set_hold(False)``: ngừng phát
thêm và các hạt "duy trì" tàn đi êm trong ``AMBIENT_FADE_S`` giây; câu thoại ngắn hơn 3.8 s thì hiệu ứng vẫn trọn 3.8 s.

Ràng buộc hiệu năng: tối đa ``MAX_PARTICLES`` hạt cùng lúc; vượt quá thì bỏ qua hạt mới (không bao giờ nở vô hạn).
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass

from .overlay_layout import Box, ease_out_cubic

MAX_PARTICLES = 260
MAX_STEP = 0.1  # giây: bước thời gian tối đa (máy treo / kéo cửa sổ không làm hạt "nhảy" cả đoạn)
TRAIL_LIFE = (0.35, 0.7)

CEREMONY_S = 3.8  # tổng thời gian nghi thức trao nhẫn: 3.5 - 4.0 giây
GLOW_S = 0.8  # hào quang bùng sáng trong 0.8 giây đầu
AMBIENT_START_S = 2.4  # mưa "duy trì" bắt đầu khi phần mở màn sắp thưa dần (2.4 s đầu giữ NGUYÊN như bản đã duyệt)
AMBIENT_BOOST = 1.8  # lúc mới bắt đầu phát gấp (1 + 1.8) lần để lấp chỗ trũng khi hạt của phần mở màn tàn đi...
AMBIENT_BOOST_END_S = 4.6  # ...rồi giảm dần về tốc độ đều đặn ``AMBIENT_RATE`` vào giây thứ 4.6
AMBIENT_FADE_S = 0.9  # tàn nốt các hạt duy trì sau khi giọng nói hết
AMBIENT_RATE = {"petal": 9.0, "sparkle": 6.0, "heart": 0.7}  # hạt / giây trong lúc giữ (nhẹ hơn phần mở màn)
PETAL_COUNT = (55, 75)
SPARKLE_COUNT = (30, 40)  # trong lúc nghi thức (chưa tính vệt sáng khi kéo nhẫn)
HEART_COUNT = (8, 12)
PETAL_SIZE = (12.0, 24.0)  # px (chiều dài cánh hoa)

# Màu (R, G, B) cho trái tim / tia sáng. Cánh hoa dùng bảng màu gradient riêng theo ``variant`` (xem overlay_fx).
PETAL_COLORS = ((255, 183, 197), (255, 160, 190), (255, 204, 217))  # màu nền dự phòng của cánh hoa
HEART_COLORS = ((255, 105, 150), (255, 140, 170), (255, 90, 130))
SPARK_COLORS = ((255, 244, 200), (255, 224, 130), (255, 255, 255))
PETAL_VARIANTS = 3  # số bảng màu gradient của cánh hoa (hồng phấn - trắng - hồng đào đậm, đổi tông)

PETAL, HEART, SPARKLE = "petal", "heart", "sparkle"


@dataclass
class Particle:
    kind: str
    x: float
    y: float
    vx: float
    vy: float
    life: float  # giây (tính từ lúc hết ``delay``)
    size: float  # px
    color: tuple[int, int, int]
    rot: float = 0.0  # radian: góc xoay trong mặt phẳng màn hình
    spin: float = 0.0  # radian / giây
    drag: float = 0.0  # lực cản (1/giây): vận tốc giảm dần
    sway: float = 0.0  # biên độ lắc ngang (px / giây)
    phase: float = 0.0
    age: float = 0.0
    # --- dùng cho cánh hoa chao lượn ---
    delay: float = 0.0  # giây chờ trước khi hạt xuất hiện (chưa mô phỏng, chưa vẽ)
    fall: float = 0.0  # vận tốc rơi cuối cùng (px/s, hướng xuống); > 0 = vận tốc được kéo dần về (0, fall)
    sway_w: float = 4.0  # tần số lắc ngang (rad / giây)
    tilt: float = 0.0  # pha lật 3D quanh trục dọc của cánh hoa (radian)
    flip: float = 0.0  # tốc độ lật 3D (radian / giây)
    variant: int = 0  # chỉ số bảng màu gradient của cánh hoa
    ambient: bool = False  # hạt "duy trì" (phát thêm trong lúc giữ nghi thức theo giọng nói)
    fade_in_frac: float = 0.12  # phần đời hiện dần
    fade_out_frac: float = 0.45  # phần đời tàn dần

    @property
    def alpha(self) -> float:
        """0..1: hiện dần ở đầu đời, tàn dần ở cuối đời; 0 trong lúc còn ``delay``."""
        if self.life <= 0 or self.delay > 0:
            return 0.0
        fade_in = min(1.0, self.age / (self.fade_in_frac * self.life)) if self.fade_in_frac > 0 else 1.0
        fade_out = (
            min(1.0, max(0.0, (self.life - self.age) / (self.fade_out_frac * self.life)))
            if self.fade_out_frac > 0 else 1.0
        )
        return max(0.0, fade_in * fade_out)

    @property
    def dead(self) -> bool:
        return self.age >= self.life


def glow_curve(t: float, glow_s: float = GLOW_S) -> tuple[float, float]:
    """Hào quang bùng sáng: (bán kính tương đối 0..1, độ đậm 0..1) tại ``t`` giây kể từ lúc chạm nhẫn.

    Bán kính nở ra mềm (ease-out) từ ~22% tới 100%; độ đậm tăng vọt trong ~0.1 s rồi mờ dần về 0
    đúng lúc ``t = glow_s``. Ngoài khoảng ``[0, glow_s]`` độ đậm bằng 0.
    """
    if t <= 0 or t >= glow_s:
        return (0.22 if t <= 0 else 1.0), 0.0
    radius = 0.22 + 0.78 * ease_out_cubic(t / glow_s)
    attack = ease_out_cubic(t / 0.12)
    k = min(1.0, max(0.0, (t - 0.3 * glow_s) / (0.7 * glow_s)))
    decay = 1.0 - k * k * (3.0 - 2.0 * k)  # smoothstep ngược: giữ sáng rồi tắt êm
    return radius, attack * decay


def ambient_gain(elapsed: float) -> float:
    """Hệ số nhân tốc độ phát hạt duy trì tại ``elapsed`` giây kể từ lúc bắt đầu nghi thức (1.0 = tốc độ đều)."""
    k = (AMBIENT_BOOST_END_S - elapsed) / (AMBIENT_BOOST_END_S - AMBIENT_START_S)
    return 1.0 + AMBIENT_BOOST * min(1.0, max(0.0, k))


class ParticleSystem:
    def __init__(self, rng: random.Random | None = None) -> None:
        self._rng = rng or random.Random()
        self.items: list[Particle] = []
        self._elapsed = 0.0  # thời gian kể từ lúc bắt đầu nghi thức
        self._glow_on = False
        self._glow_center = (0.0, 0.0)
        self._area: Box | None = None  # khung nhân vật của nghi thức đang chạy (None = chưa / không có)
        self._hold = False  # đang giữ nghi thức tiếp tục theo giọng nói
        self._credit = {PETAL: 0.0, SPARKLE: 0.0, HEART: 0.0}  # phần lẻ hạt chưa phát (nhân tốc độ với dt)

    # ------------------------------------------------------------------ trạng thái
    @property
    def alive(self) -> bool:
        """Còn gì cần mô phỏng / vẽ không (để overlay biết có nên giữ timer 60 FPS)."""
        return bool(self.items) or self.glow is not None or self._hold

    @property
    def holding(self) -> bool:
        return self._hold

    def set_hold(self, on: bool) -> None:
        """Giữ (``True``) / thả (``False``) nghi thức theo giọng nói; xem docstring module.

        Chỉ giữ được khi đang có nghi thức (đã ``burst``). Thả: ngừng phát thêm, các hạt duy trì còn sống tàn
        trong ``AMBIENT_FADE_S`` giây (hạt của phần mở màn không bị cắt).
        """
        if on:
            self._hold = self._area is not None
            return
        if not self._hold:
            return
        self._hold = False
        for p in self.items:
            if p.ambient and p.delay <= 0:
                p.life = min(p.life, p.age + AMBIENT_FADE_S)

    @property
    def glow(self) -> tuple[float, float, float, float] | None:
        """(tâm x, tâm y, bán kính tương đối, độ đậm) của hào quang đang bùng sáng; None nếu không có."""
        if not self._glow_on or self._elapsed >= GLOW_S:
            return None
        radius, strength = glow_curve(self._elapsed)
        return self._glow_center[0], self._glow_center[1], radius, strength

    def clear(self) -> None:
        self.items.clear()
        self._glow_on = False
        self._elapsed = 0.0
        self._area = None
        self._hold = False

    # ------------------------------------------------------------------ phát hạt
    def _room(self, count: int) -> int:
        return max(0, min(count, MAX_PARTICLES - len(self.items)))

    def _add(self, particle: Particle) -> None:
        if self._room(1):
            self.items.append(particle)

    def burst(
        self,
        area: Box,
        origin: tuple[float, float],
        duration: float = CEREMONY_S,
        glow_center: tuple[float, float] | None = None,
    ) -> None:
        """Bắt đầu nghi thức bung tỏa quanh ``area`` (khung nhân vật) dài ``duration`` giây.

        ``origin`` là điểm thả nhẫn (hạt bắn toả từ đây); ``glow_center`` là tâm hào quang (mặc định: tâm nhân vật).
        """
        self.items.clear()
        dur = max(1.0, duration)
        self._elapsed = 0.0
        self._area = area
        self._hold = False  # người gọi bật lại bằng set_hold(True) khi biết có giọng nói đang phát
        self._credit = {PETAL: 0.0, SPARKLE: 0.0, HEART: 0.0}
        self._glow_on = True
        self._glow_center = glow_center or (area.x + area.w / 2, area.y + area.h * 0.45)
        rnd = self._rng
        ox, oy = origin

        # ---- cánh hoa --------------------------------------------------------------------
        total = rnd.randint(*PETAL_COUNT)
        launched = round(total * 0.6)
        falling: list[Particle] = []
        for i in range(total):
            variant = rnd.randrange(PETAL_VARIANTS)
            common = dict(
                kind=PETAL, size=rnd.uniform(*PETAL_SIZE), color=PETAL_COLORS[variant], variant=variant,
                rot=rnd.uniform(0, 2 * math.pi), spin=rnd.uniform(-2.6, 2.6), fall=rnd.uniform(38, 80),
                sway=rnd.uniform(25, 70), sway_w=rnd.uniform(2.2, 3.6), phase=rnd.uniform(0, 2 * math.pi),
                tilt=rnd.uniform(0, 2 * math.pi), flip=rnd.uniform(2.5, 5.5),
                fade_in_frac=0.06, fade_out_frac=0.28,
            )
            end = rnd.uniform(0.76 * dur, dur)  # thời điểm tàn (tuyệt đối), không bao giờ vượt ``dur``
            if i < launched:  # bắn toả lên rồi bị cản dần -> chao lượn rơi
                angle = rnd.uniform(-math.pi * 0.92, -math.pi * 0.08)  # nửa trên
                speed = rnd.uniform(170, 400)
                delay = rnd.uniform(0.0, 0.18)
                particle = Particle(
                    x=ox, y=oy, vx=math.cos(angle) * speed, vy=math.sin(angle) * speed,
                    life=max(1.0, end - delay), drag=rnd.uniform(1.5, 2.3), delay=delay, **common,
                )
            else:  # rơi nhẹ từ phía trên đầu, xuất hiện trễ dần
                delay = rnd.uniform(0.3, 1.5)
                particle = Particle(
                    x=rnd.uniform(area.x - 16, area.right + 16), y=area.y - rnd.uniform(0, 50),
                    vx=rnd.uniform(-25, 25), vy=rnd.uniform(15, 60),
                    life=max(1.0, end - delay), drag=1.2, delay=delay, **common,
                )
                falling.append(particle)
            particle.life = min(particle.life, dur - particle.delay)
            self._add(particle)
        for particle in falling[-3:]:  # vài cánh rơi tới đúng cuối nghi thức -> tổng thời gian = ``duration``
            particle.life = dur - particle.delay

        # ---- hạt sáng lấp lánh -------------------------------------------------------------
        sparkles = rnd.randint(*SPARKLE_COUNT)
        burst_n = round(sparkles * 0.6)
        for i in range(sparkles):
            if i < burst_n:  # bắn toả ngay lúc chạm nhẫn
                angle = rnd.uniform(0, 2 * math.pi)
                speed = rnd.uniform(90, 300)
                self._add(Particle(
                    SPARKLE, ox, oy, math.cos(angle) * speed, math.sin(angle) * speed,
                    life=min(rnd.uniform(0.7, 1.5), dur), size=rnd.uniform(5, 10), color=rnd.choice(SPARK_COLORS),
                    spin=rnd.uniform(-3, 3), drag=2.2, phase=rnd.uniform(0, 2 * math.pi), delay=rnd.uniform(0.0, 0.08),
                ))
            else:  # lấp lánh quanh nhân vật cho tới gần cuối
                delay = rnd.uniform(0.25, max(0.3, dur - 1.3))
                self._add(Particle(
                    SPARKLE, rnd.uniform(area.x - 20, area.right + 20), area.y + rnd.uniform(0, area.h),
                    rnd.uniform(-12, 12), rnd.uniform(-30, 10), life=min(rnd.uniform(0.7, 1.3), dur - delay),
                    size=rnd.uniform(4, 9), color=rnd.choice(SPARK_COLORS), spin=rnd.uniform(-3, 3),
                    phase=rnd.uniform(0, 2 * math.pi), delay=delay,
                ))

        # ---- trái tim bay lên từ thân ------------------------------------------------------
        for _ in range(rnd.randint(*HEART_COUNT)):
            delay = rnd.uniform(0.2, 1.8)
            self._add(Particle(
                HEART, rnd.uniform(area.x - 12, area.right + 12), area.y + rnd.uniform(area.h * 0.35, area.h * 0.9),
                rnd.uniform(-15, 15), -rnd.uniform(45, 100), life=min(rnd.uniform(1.2, 1.9), dur - delay),
                size=rnd.uniform(8, 14), color=rnd.choice(HEART_COLORS), rot=rnd.uniform(-0.4, 0.4),
                spin=rnd.uniform(-1, 1), sway=rnd.uniform(8, 25), phase=rnd.uniform(0, 2 * math.pi), delay=delay,
            ))

    def trail(self, x: float, y: float, count: int = 1) -> None:
        """Vài hạt sáng nhỏ bay theo đuôi nhẫn khi đang kéo."""
        rnd = self._rng
        for _ in range(self._room(count)):
            self.items.append(Particle(
                SPARKLE, x + rnd.uniform(-5, 5), y + rnd.uniform(-5, 5), rnd.uniform(-25, 25), rnd.uniform(-10, 35),
                life=rnd.uniform(*TRAIL_LIFE), size=rnd.uniform(2.5, 5), color=rnd.choice(SPARK_COLORS),
                spin=rnd.uniform(-4, 4), drag=1.5, phase=rnd.uniform(0, 6.28),
            ))

    # ------------------------------------------------------------------ mô phỏng
    def step(self, dt: float) -> None:
        """Tiến mô phỏng ``dt`` giây (đã kẹp ``MAX_STEP``)."""
        dt = min(max(dt, 0.0), MAX_STEP)
        if dt <= 0:
            return
        self._elapsed += dt
        if self._glow_on and self._elapsed >= GLOW_S:
            self._glow_on = False
        if self._hold and self._elapsed >= AMBIENT_START_S:
            self._emit_ambient(dt)
        for p in self.items:
            use = dt
            if p.delay > 0:  # chưa tới lượt xuất hiện
                if p.delay > dt:
                    p.delay -= dt
                    continue
                use, p.delay = dt - p.delay, 0.0  # phần thời gian còn dư trong bước này
            self._advance(p, use)
        self.items = [p for p in self.items if not p.dead]
        if not self.items and not self._hold and not self._glow_on:
            self._area = None  # nghi thức đã tắt hẳn: set_hold(True) muộn sau đó bị bỏ qua (không "hồi sinh")

    def _emit_ambient(self, dt: float) -> None:
        """Phát thêm hạt "duy trì" (cánh hoa rơi nhẹ từ phía trên, hạt sáng quanh nhân vật, thỉnh thoảng trái tim)."""
        area, rnd = self._area, self._rng
        if area is None:
            return
        dt *= ambient_gain(self._elapsed)
        for kind, rate in AMBIENT_RATE.items():
            self._credit[kind] += rate * dt
            while self._credit[kind] >= 1.0:
                self._credit[kind] -= 1.0
                if kind == PETAL:
                    variant = rnd.randrange(PETAL_VARIANTS)
                    self._add(Particle(
                        PETAL, rnd.uniform(area.x - 16, area.right + 16), area.y - rnd.uniform(0, 50),
                        rnd.uniform(-25, 25), rnd.uniform(15, 60), life=rnd.uniform(2.4, 3.4),
                        size=rnd.uniform(*PETAL_SIZE), color=PETAL_COLORS[variant], variant=variant,
                        rot=rnd.uniform(0, 2 * math.pi), spin=rnd.uniform(-2.6, 2.6), drag=1.2,
                        fall=rnd.uniform(38, 80), sway=rnd.uniform(25, 70), sway_w=rnd.uniform(2.2, 3.6),
                        phase=rnd.uniform(0, 2 * math.pi), tilt=rnd.uniform(0, 2 * math.pi),
                        flip=rnd.uniform(2.5, 5.5), ambient=True, fade_in_frac=0.06, fade_out_frac=0.28,
                    ))
                elif kind == SPARKLE:
                    self._add(Particle(
                        SPARKLE, rnd.uniform(area.x - 20, area.right + 20), area.y + rnd.uniform(0, area.h),
                        rnd.uniform(-12, 12), rnd.uniform(-30, 10), life=rnd.uniform(0.8, 1.4),
                        size=rnd.uniform(4, 9), color=rnd.choice(SPARK_COLORS), spin=rnd.uniform(-3, 3),
                        phase=rnd.uniform(0, 2 * math.pi), ambient=True,
                    ))
                else:
                    self._add(Particle(
                        HEART, rnd.uniform(area.x - 12, area.right + 12),
                        area.y + rnd.uniform(area.h * 0.35, area.h * 0.9), rnd.uniform(-15, 15),
                        -rnd.uniform(45, 100), life=rnd.uniform(1.3, 1.9), size=rnd.uniform(8, 14),
                        color=rnd.choice(HEART_COLORS), rot=rnd.uniform(-0.4, 0.4), spin=rnd.uniform(-1, 1),
                        sway=rnd.uniform(8, 25), phase=rnd.uniform(0, 2 * math.pi), ambient=True,
                    ))

    @staticmethod
    def _advance(p: Particle, dt: float) -> None:
        p.age += dt
        if p.fall:
            # Vận tốc được kéo theo hàm mũ về (0, fall): bắn lên mạnh -> chậm dần -> rơi đều, chậm
            k = math.exp(-p.drag * dt)
            p.vx *= k
            p.vy = p.fall + (p.vy - p.fall) * k
        elif p.drag:
            k = max(0.0, 1.0 - p.drag * dt)
            p.vx *= k
            p.vy *= k
        p.x += (p.vx + (p.sway * math.sin(p.age * p.sway_w + p.phase) if p.sway else 0.0)) * dt
        p.y += p.vy * dt
        p.rot += p.spin * dt
        p.tilt += p.flip * dt
