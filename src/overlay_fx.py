"""Các hàm vẽ phần phụ trên cửa sổ nhân vật bằng ``QPainter`` (không dùng ảnh ngoài).

Mọi hàm nhận ``QPainter`` đã được cấu hình sẵn (khử răng cưa, độ mờ chung của cửa sổ) và tự
``save()/restore()`` nên không làm lệch trạng thái của người gọi.
"""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QPolygonF, QRadialGradient

from .overlay_layout import ICON_BOB
from .particles import HEART, PETAL, PETAL_VARIANTS, Particle

_GIFT_PERIOD_S = 1.7  # chu kỳ nhấp nhô của hộp quà


def bob_offset(t: float, period: float = _GIFT_PERIOD_S) -> float:
    """Độ nhấp nhô (px, luôn <= 0 tức là nhích LÊN) theo thời gian ``t`` giây; trong khoảng [-ICON_BOB, 0]."""
    return -ICON_BOB * (0.5 + 0.5 * math.sin(2 * math.pi * t / period))


def draw_gift_box(p: QPainter, box: QRectF, t: float) -> None:
    """Hộp quà hồng thắt nơ vàng, nhấp nhô nhẹ và có tia sáng lấp lánh."""
    p.save()
    p.translate(box.x(), box.y() + bob_offset(t))
    k = box.width() / 38.0  # toạ độ bên dưới thiết kế cho ô 38 x 38
    p.scale(k, k)

    outline = QColor("#B8456B")
    ribbon = QColor("#FFD54A")
    ribbon_edge = QColor("#C99A1D")

    p.setPen(QPen(outline, 1.4))
    p.setBrush(QColor("#FF7AA2"))
    p.drawRoundedRect(QRectF(4, 18, 30, 19), 3, 3)  # thân hộp
    p.setBrush(QColor("#FF9DBA"))
    p.drawRoundedRect(QRectF(2, 12, 34, 8), 3, 3)  # nắp

    p.setPen(QPen(ribbon_edge, 1.0))
    p.setBrush(ribbon)
    p.drawRect(QRectF(16, 12, 6, 25))  # dải dọc
    p.drawEllipse(QRectF(8, 2.5, 12, 10))  # hai vòng nơ
    p.drawEllipse(QRectF(18, 2.5, 12, 10))
    p.drawEllipse(QRectF(16, 6.5, 6, 6))  # nút thắt

    # Tia sáng lấp lánh góc trên phải: sáng - tối theo thời gian
    alpha = int(120 + 135 * (0.5 + 0.5 * math.sin(2 * math.pi * t / 1.1)))
    spark = QColor(255, 255, 255, alpha)
    p.setPen(QPen(spark, 1.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    cx, cy, r = 33.0, 6.0, 4.0
    p.drawLine(QPointF(cx - r, cy), QPointF(cx + r, cy))
    p.drawLine(QPointF(cx, cy - r), QPointF(cx, cy + r))
    p.restore()


def draw_countdown(
    p: QPainter,
    body: QRectF,
    tail_tip: QPointF,
    text: str,
    flash_on: bool = False,
) -> None:
    """Bong bóng bo góc, mũi nhọn chỉ xuống nhân vật, chữ ``⏳ HH:MM:SS`` ở giữa.

    ``flash_on``: viền chuyển sang đỏ hồng và dày hơn (nhắc nhở "đang khóa" khi người dùng bấm phím tắt Hover).
    """
    p.save()
    shape = QPainterPath()
    shape.addRoundedRect(body, 10, 10)
    tail = QPainterPath()
    base_y = body.bottom() - 0.5
    tail.moveTo(tail_tip.x() - 7, base_y)
    tail.lineTo(tail_tip.x(), tail_tip.y())
    tail.lineTo(tail_tip.x() + 7, base_y)
    tail.closeSubpath()
    shape = shape.united(tail)

    border = QColor("#FF4D6D") if flash_on else QColor("#7A8CFF")
    p.setPen(QPen(border, 3.0 if flash_on else 2.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    p.setBrush(QColor(255, 255, 255, 247))
    p.drawPath(shape)

    font = QFont()
    font.setFamilies(["Segoe UI", "Segoe UI Emoji", "Arial"])
    font.setPointSizeF(11.0)
    font.setBold(True)
    p.setFont(font)
    p.setPen(QColor("#222233"))
    p.drawText(body, Qt.AlignmentFlag.AlignCenter, text)
    p.restore()


def draw_ring(p: QPainter, box: QRectF, t: float, held: bool = False) -> None:
    """Nhẫn Tuyên Thệ: vòng vàng ánh bạc đính viên kim cương, lấp lánh và nhấp nhô nhẹ.

    ``held``: đang được kéo -> không nhấp nhô, thêm quầng sáng ấm phía sau cho dễ thấy.
    """
    p.save()
    p.translate(box.x(), box.y() + (0.0 if held else bob_offset(t, 1.9)))
    k = box.width() / 38.0
    p.scale(k, k)

    if held:
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 230, 150, 70))
        p.drawEllipse(QRectF(-5, -5, 48, 48))

    # Thân nhẫn: vòng viền tối bên dưới + vòng vàng ở trên cho có chiều sâu
    band = QRectF(8, 15, 22, 19)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(QColor("#B8860B"), 5.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    p.drawEllipse(band)
    p.setPen(QPen(QColor("#F7C948"), 3.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    p.drawEllipse(band)
    p.setPen(QPen(QColor(255, 255, 255, 170), 1.1))  # vệt bóng ánh bạc
    p.drawArc(QRectF(10.5, 17.5, 17, 14), 110 * 16, 70 * 16)

    # Viên kim cương (hình thoi có mặt cắt)
    gem = QPolygonF([QPointF(19, 3), QPointF(26, 9.5), QPointF(19, 18), QPointF(12, 9.5)])
    p.setPen(QPen(QColor("#6FB3D2"), 1.1, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    p.setBrush(QColor("#E6FAFF"))
    p.drawPolygon(gem)
    p.setPen(QPen(QColor("#9ED3E8"), 0.9))
    p.drawLine(QPointF(12, 9.5), QPointF(26, 9.5))
    p.drawLine(QPointF(19, 3), QPointF(16, 9.5))
    p.drawLine(QPointF(19, 3), QPointF(22, 9.5))
    p.drawLine(QPointF(16, 9.5), QPointF(19, 18))
    p.drawLine(QPointF(22, 9.5), QPointF(19, 18))

    # Hai tia lấp lánh lệch pha nhau
    for cx, cy, r, period, phase in ((30.5, 4.5, 4.0, 1.0, 0.0), (7.5, 7.5, 3.0, 1.3, 0.5)):
        alpha = int(90 + 165 * (0.5 + 0.5 * math.sin(2 * math.pi * (t / period + phase))))
        p.setPen(QPen(QColor(255, 255, 255, alpha), 1.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(cx - r, cy), QPointF(cx + r, cy))
        p.drawLine(QPointF(cx, cy - r), QPointF(cx, cy + r))
    p.restore()


def _heart_path(s: float) -> QPainterPath:
    path = QPainterPath()
    path.moveTo(0, s * 0.35)
    path.cubicTo(-s, -s * 0.3, -s * 0.5, -s * 0.95, 0, -s * 0.4)
    path.cubicTo(s * 0.5, -s * 0.95, s, -s * 0.3, 0, s * 0.35)
    return path


# ---------------------------------------------------------------------- cánh hoa anh đào
# Hình dạng và màu được dựng MỘT lần ở toạ độ đơn vị (cánh hoa dài ~2 đơn vị, hướng lên) rồi dùng lại cho mọi hạt:
# mỗi khung hình chỉ cần translate / rotate / scale, không dựng lại đường dẫn hay dải màu cho từng cánh.
_PETAL_STOPS = (  # (vị trí trên trục tip -> gốc, (R, G, B, A)); alpha luôn trong khoảng 210 - 255
    # 0: hồng phấn -> trắng -> hồng đào đậm
    ((0.0, (255, 208, 222, 228)), (0.45, (255, 253, 253, 245)), (1.0, (255, 140, 165, 255))),
    # 1: trắng -> hồng nhạt -> hồng đào
    ((0.0, (255, 250, 252, 235)), (0.50, (255, 205, 220, 248)), (1.0, (247, 125, 150, 255))),
    # 2: hồng -> trắng ngà -> đào đậm
    ((0.0, (255, 190, 208, 222)), (0.50, (255, 238, 244, 244)), (1.0, (255, 160, 150, 255))),
)
assert len(_PETAL_STOPS) == PETAL_VARIANTS

_cache: dict = {}


def _petal_path() -> QPainterPath:
    """Cánh hoa anh đào đơn vị: đầu cánh có khía lõm ở giữa (hai thuỳ tròn), thon dần về phía gốc.

    Trục dọc từ y = -1 (đầu cánh, có khía) tới y = +0.95 (gốc); rộng ~1.4 đơn vị. Toàn bằng đường cong Bezier.
    """
    path = _cache.get("petal_path")
    if path is None:
        path = QPainterPath()
        path.moveTo(0.0, 0.95)  # gốc cánh
        path.cubicTo(-0.55, 0.55, -0.88, -0.25, -0.52, -0.82)  # mép trái đi lên tới thuỳ trái
        path.cubicTo(-0.40, -1.02, -0.12, -1.02, 0.0, -0.72)  # thuỳ trái -> đáy khía
        path.cubicTo(0.12, -1.02, 0.40, -1.02, 0.52, -0.82)  # đáy khía -> thuỳ phải
        path.cubicTo(0.88, -0.25, 0.55, 0.55, 0.0, 0.95)  # mép phải đi xuống gốc
        path.closeSubpath()
        _cache["petal_path"] = path
    return path


def _petal_brush(variant: int) -> QBrush:
    brushes = _cache.get("petal_brushes")
    if brushes is None:
        brushes = []
        for stops in _PETAL_STOPS:
            gradient = QLinearGradient(0.0, -1.0, 0.0, 1.0)  # từ đầu cánh tới gốc, theo toạ độ đơn vị
            for pos, (r, g, b, a) in stops:
                gradient.setColorAt(pos, QColor(r, g, b, a))
            brushes.append(QBrush(gradient))
        _cache["petal_brushes"] = brushes
    return brushes[variant % len(brushes)]


def _petal_pens() -> tuple[QPen, QPen]:
    """(viền sáng quanh cánh, gân giữa cánh): nét cosmetic nên luôn mảnh ~1 px dù cánh to hay nhỏ."""
    pens = _cache.get("petal_pens")
    if pens is None:
        edge = QPen(QColor(255, 244, 248, 175), 0.9)
        edge.setCosmetic(True)
        edge.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        vein = QPen(QColor(232, 105, 138, 80), 0.7, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        vein.setCosmetic(True)
        pens = (edge, vein)
        _cache["petal_pens"] = pens
    return pens


def _draw_petal(p: QPainter, q: Particle, opacity: float) -> None:
    """Một cánh hoa: xoay trong mặt phẳng + lật 3D (co bề ngang theo cos(tilt), hơi nghiêng) khi rơi."""
    edge, vein = _petal_pens()
    face = math.cos(q.tilt)
    width = max(0.16, abs(face))  # không bao giờ xẹp hẳn thành đường kẻ khi cánh lật nghiêng 90 độ
    half = q.size / 2.0
    p.setOpacity(opacity * (0.88 + 0.12 * abs(face)))  # mặt nghiêng thì hơi mờ đi: cảm giác chiều sâu
    p.save()
    p.translate(q.x, q.y)
    p.rotate(math.degrees(q.rot))
    p.shear(0.2 * math.sin(q.tilt), 0.0)  # nghiêng nhẹ theo trục lật cho giống phối cảnh
    p.scale(half * width, half)
    p.setBrush(_petal_brush(q.variant))
    p.setPen(edge)
    p.drawPath(_petal_path())
    if width > 0.4 and q.size >= 14:  # gân giữa cánh (bỏ qua khi quá nhỏ / quá nghiêng cho đỡ tốn)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(vein)
        p.drawLine(QPointF(0.0, 0.82), QPointF(0.0, -0.42))
    p.restore()


# ---------------------------------------------------------------------- tia sáng lấp lánh
def _star_polygon() -> QPolygonF:
    """Ngôi sao 4 cánh đơn vị (cánh dài 1, eo 0.2)."""
    poly = _cache.get("star")
    if poly is None:
        pts = ((0, -1), (0.2, -0.2), (1, 0), (0.2, 0.2), (0, 1), (-0.2, 0.2), (-1, 0), (-0.2, -0.2))
        poly = QPolygonF([QPointF(x, y) for x, y in pts])
        _cache["star"] = poly
    return poly


def _halo_brush(warm: bool) -> QBrush:
    """Quầng sáng tròn mềm (toạ độ đơn vị, bán kính 1): lõi đậm, mép trong suốt."""
    key = "halo_warm" if warm else "halo_white"
    brush = _cache.get(key)
    if brush is None:
        gradient = QRadialGradient(0.0, 0.0, 1.0)
        core = QColor(255, 232, 150, 200) if warm else QColor(255, 255, 255, 200)
        gradient.setColorAt(0.0, core)
        gradient.setColorAt(0.45, QColor(core.red(), core.green(), core.blue(), 70))
        gradient.setColorAt(1.0, QColor(core.red(), core.green(), core.blue(), 0))
        brush = QBrush(gradient)
        _cache[key] = brush
    return brush


def _draw_sparkle(p: QPainter, q: Particle, opacity: float) -> None:
    twinkle = 0.7 + 0.3 * math.sin(q.age * 9.0 + q.phase)  # nhấp nháy sáng - tối
    p.setOpacity(opacity)
    p.save()
    p.translate(q.x, q.y)
    p.setPen(Qt.PenStyle.NoPen)
    halo = max(2.0, q.size * 0.95 * twinkle)
    p.save()
    p.scale(halo, halo)
    p.setBrush(_halo_brush(q.color[2] < 230))  # vàng kim -> quầng ấm; trắng -> quầng trắng
    p.drawEllipse(QPointF(0.0, 0.0), 1.0, 1.0)
    p.restore()
    p.rotate(math.degrees(q.rot))
    star = max(1.2, q.size * 0.62 * twinkle)
    p.scale(star, star)
    p.setBrush(QColor(*q.color))
    p.drawPolygon(_star_polygon())
    p.restore()


def draw_glow(p: QPainter, cx: float, cy: float, rx: float, ry: float, radius_frac: float, strength: float,
              base_opacity: float = 1.0) -> None:
    """Hào quang vàng - hồng lan toả mềm từ tâm ``(cx, cy)`` (``glow_curve`` quyết định bán kính / độ đậm).

    ``rx`` / ``ry``: bán kính ngang / dọc tối đa (hình elip ôm dáng nhân vật cao; hai giá trị phải nằm trong
    cửa sổ để quầng không bị cắt mép). Màu tan dần ra ngoài tới trong suốt nên không có đường biên cứng.
    """
    if strength <= 0.01 or rx <= 1.0:
        return
    p.save()
    p.setOpacity(min(1.0, base_opacity * strength))
    p.translate(cx, cy)
    p.scale(1.0, ry / rx)  # elip: kéo dọc theo tỉ lệ ry / rx
    r = max(1.0, rx * radius_frac)
    gradient = QRadialGradient(0.0, 0.0, r)
    gradient.setColorAt(0.00, QColor(255, 250, 222, 235))  # lõi trắng vàng
    gradient.setColorAt(0.30, QColor(255, 226, 158, 190))  # vàng kim
    gradient.setColorAt(0.62, QColor(255, 182, 202, 112))  # hồng phấn
    gradient.setColorAt(0.88, QColor(255, 160, 196, 40))
    gradient.setColorAt(1.00, QColor(255, 150, 190, 0))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QBrush(gradient))
    p.drawEllipse(QPointF(0.0, 0.0), r, r)
    ring = QPen(QColor(255, 232, 178, 170), 2.4)  # vòng sáng mảnh lan ra ở mép quầng
    p.setPen(ring)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawEllipse(QPointF(0.0, 0.0), r * 0.82, r * 0.82)
    p.restore()


def draw_particles(p: QPainter, particles: list[Particle], base_opacity: float = 1.0) -> None:
    """Vẽ cánh hoa / trái tim / tia sáng. Độ mờ từng hạt nhân với ``base_opacity`` (độ mờ chung của cửa sổ),
    nên hiệu ứng luôn đồng bộ với độ trong suốt người dùng đặt cho nhân vật."""
    p.save()
    p.setPen(Qt.PenStyle.NoPen)
    for q in particles:
        alpha = q.alpha  # 0 trong lúc còn chờ ``delay`` -> bỏ qua
        if alpha <= 0.01:
            continue
        opacity = base_opacity * alpha
        if q.kind == PETAL:
            _draw_petal(p, q, opacity)
        elif q.kind == HEART:
            p.setOpacity(opacity)
            p.save()
            p.translate(q.x, q.y)
            p.rotate(math.degrees(q.rot))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(*q.color))
            p.drawPath(_heart_path(q.size * 0.55))
            p.restore()
        else:
            _draw_sparkle(p, q, opacity)
    p.restore()
