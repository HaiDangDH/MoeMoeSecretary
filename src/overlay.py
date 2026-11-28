"""Cửa sổ linh vật: không viền, nền trong suốt, kéo thả, phím tắt, lơ lửng 60 FPS, hộp quà, khung đếm ngược.

Hình học & hiệu năng:
- Cửa sổ lớn hơn ảnh nhân vật để chứa hộp quà / khung đếm ngược ở phía trên đầu (xem ``overlay_layout``).
  Kích thước cửa sổ KHÔNG đổi khi các thành phần đó hiện/ẩn, chỉ đổi khi đổi ảnh.
- Hiệu ứng lơ lửng KHÔNG dời cửa sổ (``move()`` làm DWM nhảy từng pixel NGUYÊN -> "bậc thang" gây mỏi mắt;
  ``move()`` chỉ dùng khi người dùng kéo nhân vật). Cửa sổ đứng yên với đệm trong suốt ±16 px trên / dưới
  (``overlay_layout.FLOAT_PAD``) để nhân vật dao động bên trong. Trong ``paintEvent`` độ lệch ``dy`` là SỐ THỰC,
  tính từ đồng hồ thực ``perf_counter`` NGAY LÚC VẼ (``elapsed = now - _float_start_time`` rồi hàm sin - không đếm
  khung hình nên Timer trễ vài ms cũng không làm giật), áp bằng ``painter.translate(0.0, dy)`` cùng
  ``SmoothPixmapTransform``: bộ lọc song tuyến tính của Qt nội suy từng phần pixel nên không còn bước nhảy 1 px.
- Một timer 16 ms (``PreciseTimer``, ~60 FPS) chỉ chạy khi có gì đang chuyển động (lơ lửng, hộp quà
  nhấp nhô, viền khung đếm ngược nháy) và tắt hẳn khi không còn; pixmap đã được scale sẵn một lần ở
  ``set_image`` nên mỗi khung hình chỉ là một lệnh ``drawPixmap`` (không scale lại).
- Chỉ giữ duy nhất pixmap của trang phục đang hiển thị; đổi trang phục là giải phóng pixmap cũ.
- Vùng nền trong suốt (alpha = 0) tự cho chuột xuyên qua trên Windows (cửa sổ "layered").
- Độ mờ vẽ bằng ``QPainter.setOpacity`` áp cho TẤT CẢ (nhân vật, hộp quà, khung đếm ngược), nên luôn đồng
  bộ 100%; bong bóng phụ đề là cửa sổ riêng nên vẫn rõ chữ.
- Hover Mode: cả cửa sổ cho chuột xuyên qua (``winutil.set_click_through``); mọi sự kiện chuột còn lọt
  tới đây cũng bị bỏ qua.

Nhẫn Tuyên Thệ (``set_ring_visible``): nhấn giữ trúng nhẫn thì ``is_dragging_ring`` bật và nhẫn đi theo con
trỏ; thả TRÚNG khung nhân vật -> ``ring_dropped`` (bộ điều khiển làm nghi thức + ``start_ceremony``), thả
ra ngoài -> nhẫn bay về chỗ cũ mượt mà (nội suy ease-out). Hiệu ứng hạt (``particles``) tính theo dt thực và
vẽ chung vòng lặp 60 FPS, áp cùng độ mờ của cửa sổ.

Phân loại thao tác chuột trái (mỗi lần nhấn chỉ thuộc đúng MỘT loại):
    * nhẫn    : nhấn trúng nhẫn                  -> kéo nhẫn; KHÔNG kéo cửa sổ, KHÔNG nhấn giữ, KHÔNG đếm nhấp
    * hộp quà : nhấn + nhả trên hộp quà          -> ``gift_clicked`` (không dính tới nhấp / kéo / giữ)
    * nhấp    : nhả trước 1.5 s và không kéo     -> ``clicked`` (bộ điều khiển gom thành 1-5 nhấp)
    * giữ     : giữ yên >= 1.5 s (timer 1 lần)   -> ``long_pressed`` (nhả ra không tính là nhấp)
    * kéo     : di chuyển quá ngưỡng kéo hệ thống -> dời cửa sổ, huỷ timer giữ
Lần nhấp THỨ HAI của một cú nhấp đúp đến qua ``mouseDoubleClickEvent`` (Qt không gọi
``mousePressEvent`` cho nó), nên ta chuyển nó về cùng luồng xử lý với một lần nhấn bình thường.
"""
from __future__ import annotations

import gc
import math
import time

from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QGuiApplication, QImage, QPainter, QPixmap, QPixmapCache
from PySide6.QtWidgets import QApplication, QWidget

from .config import OPACITY_MAX, OPACITY_MIN
from .overlay_fx import draw_countdown, draw_gift_box, draw_glow, draw_particles, draw_ring
from .overlay_layout import (
    FLOAT_MAX_AMP, ICON, ICON_BOB, RING_RETURN_S, Box, Layout, clamp_point, compute_layout, lerp_point,
)
from .particles import CEREMONY_S, ParticleSystem
from .winutil import release_mouse_capture, set_click_through

FRAME_MS = 16  # ~60 FPS
FLOAT_PERIOD_S = 3.6
HOLD_MS = 1500  # giữ chuột trái đủ lâu thì tính là "nhấn giữ"
FLASH_S = 1.2  # thời gian viền khung đếm ngược nháy khi bị nhắc "đang khóa"
# CEREMONY_S (nhập từ particles): thời gian nghi thức trao nhẫn, 3.8 s (trong khoảng 3.5 - 4.0 s)
_TRAIL_EVERY_S = 0.025  # vệt sáng theo đuôi nhẫn khi kéo: tối đa ~40 lần / giây
_FLASH_HZ = 6.0
_MIN_STEP = 0.02  # px: lơ lửng thay đổi nhỏ hơn mức này thì khỏi vẽ lại (đỉnh sóng sin)

# Phím tắt (khi cửa sổ nhân vật đang được chọn)
_KEY_ACTIONS = {
    "j": "next_skin",
    "k": "prev_skin",
    "t": "toggle_top",
    "s": "toggle_flip",
    "f": "toggle_float",
}


class MascotWindow(QWidget):
    clicked = Signal()  # nhấp chuột trái (không kéo, không giữ lâu, không phải hộp quà)
    long_pressed = Signal()  # giữ chuột trái >= HOLD_MS mà không kéo
    gift_clicked = Signal()  # nhấp chuột trái vào hộp quà
    ring_dropped = Signal()  # thả Nhẫn Tuyên Thệ TRÚNG khung nhân vật
    interacted = Signal()  # bất kỳ thao tác chuột trái nào (nhấn / kéo / nhả) -> để reset bộ đếm "rảnh"
    context_requested = Signal(QPoint)  # nhấp chuột phải -> vị trí toàn màn hình
    moved = Signal()  # vị trí / vùng neo thay đổi (để bong bóng thoại bám theo)
    action_requested = Signal(str)  # next_skin | prev_skin | toggle_top | toggle_flip | toggle_float
    quit_requested = Signal()

    def __init__(self, on_top: bool = True) -> None:
        flags = Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool
        if on_top:
            flags |= Qt.WindowType.WindowStaysOnTopHint
        super().__init__(None, flags)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setWindowTitle("Moe Moe Secretary")

        self._pixmap: QPixmap | None = None
        self._sprite_w = 0
        self._sprite_h = 0
        self._layout: Layout | None = None
        self._opacity = 1.0
        self._hover_mode = False
        self._base = QPoint(100, 100)  # góc trên-trái của cửa sổ
        self._amp = 4.0

        # Chuyển động
        self._floating = False
        self._float_dy = 0.0  # độ lệch dọc của nhân vật ở khung hình VỪA VẼ (px, số thực) - dùng cho kiểm tra trúng
        self._painted_dy = 0.0
        self._float_start_time = time.perf_counter()  # gốc thời gian của sóng sin lơ lửng
        self._gift_visible = False
        # Nhẫn Tuyên Thệ
        self._ring_visible = False
        self.is_dragging_ring = False  # đang cầm nhẫn: loại trừ mọi thao tác chuột khác (kéo cửa sổ / giữ / đếm nhấp)
        self._ring_pos: tuple[float, float] | None = None  # tâm nhẫn khi tự do (đang kéo / bay về), toạ độ cửa sổ
        self._ring_return: tuple[tuple[float, float], float] | None = None  # (điểm xuất phát, thời điểm bắt đầu)
        self._drop_point: tuple[float, float] | None = None  # nơi vừa thả nhẫn trúng (gốc của hiệu ứng bung tỏa)
        self._last_trail = 0.0
        self._fx = ParticleSystem()
        self._last_tick = time.perf_counter()
        self._countdown: str | None = None  # "HH:MM:SS" khi Focus Mode đang chạy
        self._flash_until = 0.0
        self._timer = QTimer(self)
        self._timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._timer.setInterval(FRAME_MS)
        self._timer.timeout.connect(self._tick)

        # Chuột
        self._press_global: QPoint | None = None
        self._drag_offset = QPoint()
        self._dragging = False
        self._gift_down = False  # đang nhấn xuống trên hộp quà
        self._hold_fired = False  # nhấn giữ đã kích hoạt -> lần nhả chuột này KHÔNG phải một cú nhấp
        self._hold_timer = QTimer(self)
        self._hold_timer.setSingleShot(True)
        self._hold_timer.setInterval(HOLD_MS)
        self._hold_timer.timeout.connect(self._on_hold)

    # ------------------------------------------------------------------ tiện ích
    @staticmethod
    def _drag_threshold() -> int:
        """Ngưỡng (px) để coi là đang kéo; dùng chung cho kéo thả và huỷ nhấn giữ."""
        return max(1, QApplication.startDragDistance())

    def _reset_press(self) -> None:
        self._hold_timer.stop()
        self._press_global = None
        self._dragging = False
        self._hold_fired = False
        self._gift_down = False
        self._cancel_ring_drag()

    def is_pressed(self) -> bool:
        """Đang giữ chuột trái trên nhân vật / hộp quà / nhẫn (nhấn, kéo dở)?"""
        return self._press_global is not None or self._gift_down or self.is_dragging_ring

    def shutdown(self) -> None:
        """Dừng mọi timer (gọi khi thoát ứng dụng)."""
        self._timer.stop()
        self._hold_timer.stop()
        self._fx.clear()

    # ------------------------------------------------------------------ ảnh & bố cục
    def has_image(self) -> bool:
        return self._pixmap is not None

    def _icons(self) -> tuple[str, ...]:
        """Biểu tượng đang hiện, thứ tự trái -> phải: nhẫn lệch trái, hộp quà lệch phải."""
        return tuple(name for name, shown in (("ring", self._ring_visible), ("gift", self._gift_visible)) if shown)

    def _recompute_layout(self) -> None:
        if self._sprite_w <= 0:
            self._layout = None
            return
        self._layout = compute_layout(
            self._sprite_w, self._sprite_h, self._amp, self._icons(), self._countdown is not None
        )

    def _layout_changed(self) -> None:
        """Hộp quà / khung đếm ngược vừa hiện hoặc ẩn: dựng lại bố cục (cửa sổ KHÔNG đổi kích thước)."""
        self._recompute_layout()
        self.moved.emit()  # bong bóng phụ đề neo lại dưới phần cao nhất mới
        self.update()
        self._sync_timer()

    def set_image(self, image: QImage, dpr: float = 1.0) -> None:
        """Thay ảnh hiển thị; giữ nguyên điểm "chân" (giữa-đáy) của nhân vật."""
        old = self._layout
        anchor = None
        if old is not None:
            anchor = QPoint(self._base.x() + self.width() // 2, self._base.y() + round(old.sprite.bottom))

        pixmap = QPixmap.fromImage(image)
        pixmap.setDevicePixelRatio(dpr)
        size = QSize(max(1, round(pixmap.width() / dpr)), max(1, round(pixmap.height() / dpr)))

        self._pixmap = pixmap
        self._sprite_w, self._sprite_h = size.width(), size.height()
        self._amp = min(FLOAT_MAX_AMP, max(3.0, size.height() * 0.01))  # luôn lọt trong đệm ±16 px
        self._recompute_layout()
        layout = self._layout
        self.setFixedSize(layout.width, layout.height)
        if anchor is not None:
            self._base = QPoint(anchor.x() - layout.width // 2, anchor.y() - round(layout.sprite.bottom))
        self._apply_pos()
        self.update()

        # Giải phóng bộ nhớ của trang phục cũ
        old = None  # noqa: F841
        QPixmapCache.clear()
        gc.collect()

    def place_default(self) -> None:
        """Đặt nhân vật ở góc dưới bên phải màn hình chính."""
        area = QGuiApplication.primaryScreen().availableGeometry()
        layout = self._layout
        width = layout.width if layout else self.width()
        feet = round(layout.sprite.bottom) if layout else self.height()
        self._base = QPoint(area.right() - width - 40, area.bottom() - feet - 10)
        self._apply_pos()

    def anchor_rect(self) -> QRect:
        """Vùng để bong bóng phụ đề neo vào: bề ngang = thân nhân vật, cạnh trên = phần cao nhất đang dùng
        (hộp quà / khung đếm ngược), nên bong bóng nằm NGAY TRÊN chúng mà không đè lên."""
        layout = self._layout
        if layout is None:
            return self.frameGeometry()
        pos = self.pos()
        top = pos.y() + round(layout.used_top) - 2
        bottom = pos.y() + round(layout.sprite.bottom)
        return QRect(pos.x() + round(layout.sprite.x), top, round(layout.sprite.w), max(1, bottom - top))

    def sprite_rect(self) -> QRect:
        """Khung ảnh nhân vật (toạ độ cục bộ, đã cộng độ lơ lửng hiện tại)."""
        layout = self._layout
        if layout is None:
            return QRect()
        box = layout.sprite.shifted(dy=self._float_dy)
        return QRect(round(box.x), round(box.y), round(box.w), round(box.h))

    # ------------------------------------------------------------ độ mờ
    def set_opacity(self, value: float) -> None:
        """Độ trong suốt của nhân vật và mọi biểu tượng: 1.0 = rõ nét, 0.1 = gần như vô hình."""
        value = min(OPACITY_MAX, max(OPACITY_MIN, float(value)))
        if value != self._opacity:
            self._opacity = value
            self.update()

    # ------------------------------------------------------- Hover Mode
    @property
    def hover_mode(self) -> bool:
        return self._hover_mode

    def set_hover_mode(self, on: bool) -> None:
        """Bật: chuột xuyên qua nhân vật xuống ứng dụng bên dưới. Tắt: tương tác bình thường."""
        self._hover_mode = on
        self._reset_press()  # huỷ thao tác kéo / nhấp / nhấn giữ đang dở (kể cả đang cầm nhẫn: nhẫn bay về chỗ cũ)
        set_click_through(self, on)
        if on:
            # Đang nhấn giữ chuột trên cửa sổ thì Windows còn "mouse capture" cho nó: nhả ra để cửa sổ vừa thành
            # click-through không tiếp tục hút mọi sự kiện chuột (lần nhả nút sau đó sẽ đi tới ứng dụng bên dưới).
            release_mouse_capture(self)

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        if self._hover_mode:  # Qt vừa tạo lại cửa sổ gốc (đổi cờ...) -> áp lại cờ xuyên chuột
            set_click_through(self, True)

    # ------------------------------------------------------------ Nhẫn Tuyên Thệ
    def set_ring_visible(self, on: bool) -> None:
        if on == self._ring_visible:
            return
        if not on:  # ẩn (đã trao nhẫn / đổi sang Oath Skin...): bỏ mọi thao tác kéo dở
            self.is_dragging_ring = False
            self._ring_pos = self._ring_return = None
        self._ring_visible = on
        self._layout_changed()

    def _ring_box(self) -> Box | None:
        """Khung nhẫn hiện tại (toạ độ cửa sổ): đang kéo / bay về thì theo ``_ring_pos``, nằm yên thì ở ô neo."""
        layout = self._layout
        if not self._ring_visible or layout is None or "ring" not in layout.icons:
            return None
        if self._ring_pos is not None:
            return Box(self._ring_pos[0] - ICON / 2, self._ring_pos[1] - ICON / 2, ICON, ICON)
        return layout.icons["ring"].shifted(dy=self._float_dy)

    def _ring_anchor_center(self) -> tuple[float, float]:
        box = self._layout.icons["ring"].shifted(dy=self._float_dy)
        return box.x + box.w / 2, box.y + box.h / 2

    def ring_hit_rect(self) -> QRect | None:
        """Vùng bấm của nhẫn (toạ độ cục bộ), None nếu nhẫn đang ẩn."""
        box = self._ring_box()
        if box is None:
            return None
        return QRect(round(box.x), round(box.y - ICON_BOB), round(box.w), round(box.h + ICON_BOB))

    def _cancel_ring_drag(self) -> None:
        """Đang cầm nhẫn mà bị gián đoạn (bật Hover Mode...): nhẫn bay về chỗ cũ, không làm nghi thức."""
        if self.is_dragging_ring:
            self.is_dragging_ring = False
            self._start_ring_return()

    def _start_ring_return(self) -> None:
        if self._ring_visible and self._ring_pos is not None:
            self._ring_return = (self._ring_pos, time.perf_counter())
            self._sync_timer()
            self.update()

    def start_ceremony(self) -> None:
        """Nghi thức trao nhẫn (~3.8 s): hào quang vàng - hồng bùng sáng 0.8 s đầu, 55 - 75 cánh hoa anh đào
        bắn toả lên rồi chao lượn rơi chậm, cùng hạt sáng lấp lánh và vài trái tim."""
        layout = self._layout
        if layout is None:
            return
        area = layout.sprite
        center = (area.x + area.w / 2, area.y + area.h * 0.45)  # tâm nhân vật: gốc của hào quang
        origin = self._drop_point or center  # nơi thả nhẫn: gốc của cánh hoa / hạt sáng bắn toả
        self._fx.burst(area, origin, CEREMONY_S, glow_center=center)
        self._last_tick = time.perf_counter()
        self._sync_timer()
        self.update()

    def hold_ceremony(self, on: bool) -> None:
        """Giữ nghi thức tiếp tục (mưa cánh hoa / hạt sáng nhẹ) quá ``CEREMONY_S`` cho tới khi gọi ``False``.

        Bộ điều khiển bật khi câu thoại Pledge bắt đầu và tắt khi giọng nói chạy hết; các hạt còn lại tàn êm
        trong chưa đầy 1 giây. Không có nghi thức đang chạy thì không làm gì.
        """
        self._fx.set_hold(on)
        self._sync_timer()  # đang chạy thì giữ nguyên nhịp; vừa thả mà hết hạt thì tự tắt ở tick kế tiếp
        self.update()

    # ------------------------------------------------- hộp quà & khung đếm ngược
    def set_gift_visible(self, on: bool) -> None:
        if on != self._gift_visible:
            self._gift_visible = on
            if not on:
                self._gift_down = False
            self._layout_changed()

    def set_countdown(self, text: str | None) -> None:
        """Hiện khung đếm ngược với chuỗi ``text`` (ví dụ "01:25:30"); ``None`` để ẩn."""
        shown_before = self._countdown is not None
        self._countdown = text
        if (text is not None) != shown_before:
            if text is None:
                self._flash_until = 0.0
            self._layout_changed()
        else:
            self.update()

    def flash_countdown(self) -> None:
        """Nháy viền khung đếm ngược (nhắc người dùng rằng Hover Mode đang bị khóa)."""
        if self._countdown is None:
            return
        self._flash_until = time.perf_counter() + FLASH_S
        self._sync_timer()
        self.update()

    def gift_box_rect(self) -> QRect | None:
        """Vùng bấm của hộp quà (toạ độ cục bộ), None nếu hộp quà đang ẩn."""
        layout = self._layout
        if not self._gift_visible or layout is None or "gift" not in layout.icons:
            return None
        box = layout.icons["gift"].shifted(dy=self._float_dy)
        return QRect(round(box.x), round(box.y - ICON_BOB), round(box.w), round(box.h + ICON_BOB))

    # ------------------------------------------------------------ chuyển động
    def set_floating(self, on: bool) -> None:
        if on and not self._floating:
            self._float_start_time = time.perf_counter()  # sóng sin bắt đầu từ 0: không giật khi vừa bật
        self._floating = on
        if not on:
            self._float_dy = 0.0
        self.update()
        self._sync_timer()

    def _float_offset(self, now: float) -> float:
        """Độ lệch dọc (px, SỐ THỰC) của nhân vật tại thời điểm ``now`` theo đồng hồ thực.

        ``elapsed`` tính từ ``perf_counter`` chứ không đếm khung hình, nên quỹ đạo lên xuống luôn đều đặn
        bất kể Timer lệch vài mili-giây hay CPU lúc bận.
        """
        if not self._floating:
            return 0.0
        elapsed = now - self._float_start_time
        return self._amp * math.sin(2.0 * math.pi * elapsed / FLOAT_PERIOD_S)

    def _animating(self, now: float) -> bool:
        return (
            self._floating
            or self._gift_visible
            or self._ring_visible  # nhẫn nhấp nhô + lấp lánh liên tục
            or self.is_dragging_ring
            or self._ring_return is not None
            or self._fx.alive
            or now < self._flash_until
        )

    def _sync_timer(self) -> None:
        """Timer 60 FPS chỉ chạy khi có gì đó đang chuyển động."""
        now = time.perf_counter()
        if self._animating(now):
            if not self._timer.isActive():
                self._last_tick = now  # khung hình đầu tiên sau khi bật timer không được "nhảy" cả quãng đã nghỉ
                self._timer.start()
        elif self._timer.isActive():
            self._timer.stop()

    def _tick(self) -> None:
        now = time.perf_counter()
        target_dy = self._float_offset(now)  # chỉ để quyết định có cần vẽ lại không; paintEvent tự tính lại đúng lúc vẽ
        if self._flash_until and now >= self._flash_until:
            self._flash_until = 0.0
        dt, self._last_tick = now - self._last_tick, now
        self._fx.step(dt)  # hạt tiến theo thời gian THỰC trôi qua (bị kẹp để không nhảy vọt)
        self._step_ring_return(now)
        busy = (
            self._gift_visible or self._ring_visible or self._flash_until > 0.0 or self._fx.alive or self._ring_return is not None
        )
        if busy or abs(target_dy - self._painted_dy) >= _MIN_STEP:
            self.update()
        if not self._animating(now):
            self._timer.stop()

    def _step_ring_return(self, now: float) -> None:
        """Nhẫn bay về ô neo bằng nội suy ease-out (theo thời gian thực), xong thì trở lại trạng thái nằm yên."""
        if self._ring_return is None:
            return
        if not self._ring_visible or self._layout is None or "ring" not in self._layout.icons:
            self._ring_return = self._ring_pos = None
            return
        start, t0 = self._ring_return
        progress = (now - t0) / RING_RETURN_S
        if progress >= 1.0:
            self._ring_return = self._ring_pos = None
        else:
            self._ring_pos = lerp_point(start, self._ring_anchor_center(), progress)

    def _apply_pos(self) -> None:
        self.move(self._base)

    def moveEvent(self, event) -> None:  # noqa: N802
        super().moveEvent(event)
        self.moved.emit()

    # --------------------------------------------------------------- vẽ
    def paintEvent(self, _event) -> None:  # noqa: N802
        layout = self._layout
        if self._pixmap is None or layout is None:
            return
        now = time.perf_counter()
        painter = QPainter(self)
        painter.setRenderHints(
            QPainter.RenderHint.Antialiasing
            | QPainter.RenderHint.SmoothPixmapTransform
            | QPainter.RenderHint.TextAntialiasing
        )
        if self._opacity < 1.0:
            painter.setOpacity(self._opacity)  # áp cho mọi thứ vẽ sau: nhân vật + hộp quà + khung đếm ngược

        # Độ lệch lơ lửng tính NGAY LÚC VẼ từ đồng hồ thực (không dùng giá trị cũ của lần tick trước): mỗi khung
        # hình hiện đúng vị trí ứng với thời điểm của nó dù update() bị hoãn vài ms.
        dy = self._float_offset(now)
        self._float_dy = self._painted_dy = dy  # kiểm tra trúng (nhẫn / hộp quà / nhân vật) khớp đúng khung vừa vẽ

        painter.save()
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)  # lọc song tuyến tính: nội suy dưới-pixel
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.translate(0.0, dy)  # SỐ THỰC: nhân vật, hào quang, biểu tượng và khung đếm ngược bay cùng nhau
        glow = self._fx.glow  # hào quang trao nhẫn: lớp chính nằm SAU nhân vật (như vầng sáng sau lưng)...
        if glow is not None:
            gx, gy, frac, strength = glow
            rx = layout.width / 2.0 - 2.0  # bán kính tối đa nằm trọn trong cửa sổ -> không bị cắt mép
            ry = max(1.0, min(rx * 2.4, min(gy, layout.height - gy) - 2.0))
            draw_glow(painter, gx, gy, rx, ry, frac, strength, self._opacity)
        painter.drawPixmap(QPointF(layout.sprite.x, layout.sprite.y), self._pixmap)
        if glow is not None:  # ...cộng một lớp mỏng phủ LÊN nhân vật để thấy cả thân nhân vật "bừng sáng"
            draw_glow(painter, gx, gy, rx, ry, frac, strength * 0.35, self._opacity)
        if self._ring_visible and "ring" in layout.icons and self._ring_pos is None:
            draw_ring(painter, QRectF(*layout.icons["ring"]), now)
        if self._gift_visible and "gift" in layout.icons:
            draw_gift_box(painter, QRectF(*layout.icons["gift"]), now)
        if self._countdown is not None and layout.countdown is not None and layout.tail_tip is not None:
            flashing = now < self._flash_until and int(now * _FLASH_HZ * 2) % 2 == 0
            draw_countdown(
                painter, QRectF(*layout.countdown), QPointF(*layout.tail_tip), f"⏳ {self._countdown}", flashing
            )
        painter.restore()

        # Nhẫn đang theo con trỏ / bay về: vẽ ở toạ độ cửa sổ tuyệt đối (không cộng độ lơ lửng)
        if self._ring_visible and self._ring_pos is not None:
            draw_ring(painter, QRectF(self._ring_pos[0] - ICON / 2, self._ring_pos[1] - ICON / 2, ICON, ICON), now, self.is_dragging_ring)
        if self._fx.alive:
            draw_particles(painter, self._fx.items, self._opacity)  # hạt cũng nhân độ mờ chung
        painter.end()

    # ----------------------------------------------------------- chuột
    def mousePressEvent(self, event) -> None:  # noqa: N802
        if self._hover_mode:  # phòng khi chuột vẫn lọt tới (API xuyên chuột lỗi)
            event.ignore()
            return
        button = event.button()
        if button == Qt.MouseButton.LeftButton:
            ring = self.ring_hit_rect()
            if ring is not None and ring.contains(event.position().toPoint()):
                # Cầm nhẫn: KHÔNG kéo cửa sổ, KHÔNG bật bộ đếm nhấn giữ 1.5 s (Pledge), KHÔNG cộng vào chuỗi nhấp 1-5.
                # (_press_global giữ nguyên None nên mouseMove / mouseRelease không nhầm đây là thao tác kéo cửa sổ.)
                local = event.position()
                self.is_dragging_ring = True
                self._ring_return = None
                self._ring_pos = clamp_point((local.x(), local.y()), self.width(), self.height(), ICON / 2)
                self._last_trail = time.perf_counter()
                self.interacted.emit()
                self._sync_timer()
                self.update()
                event.accept()
                return
            gift = self.gift_box_rect()
            if gift is not None and gift.contains(event.position().toPoint()):
                # Nhấn trúng hộp quà: KHÔNG kéo cửa sổ, KHÔNG đếm nhấn giữ, KHÔNG tính vào chuỗi nhấp 1-5
                self._gift_down = True
                self.interacted.emit()
                event.accept()
                return
            self._press_global = event.globalPosition().toPoint()
            self._drag_offset = self._press_global - self.pos()
            self._dragging = False
            self._hold_fired = False
            self._hold_timer.start()  # sau HOLD_MS mà chưa nhả / chưa kéo -> long_pressed
            self.interacted.emit()
            # Nhấp vào nhân vật để nhận tiêu điểm bàn phím (cho phím tắt J/K/T/S/F)
            self.activateWindow()
            self.setFocus(Qt.FocusReason.MouseFocusReason)
        elif button == Qt.MouseButton.MiddleButton:
            self.quit_requested.emit()
        event.accept()

    def _release_ring(self, event) -> None:
        """Thả nhẫn: trúng khung nhân vật -> nghi thức; ra ngoài -> bay về chỗ cũ, không làm gì."""
        self.is_dragging_ring = False
        self.interacted.emit()
        local = event.position()
        if self.sprite_rect().contains(local.toPoint()):
            self._drop_point = (local.x(), local.y())
            self.ring_dropped.emit()  # bộ điều khiển xử lý và gọi set_ring_visible(False) + start_ceremony()
            if self._ring_visible:  # bị từ chối (ví dụ đã trao rồi): nhẫn về lại ô neo
                self._start_ring_return()
        else:
            self._start_ring_return()

    def mouseDoubleClickEvent(self, event) -> None:  # noqa: N802
        # Lần nhấn thứ hai của cú nhấp đúp đến đây thay vì mousePressEvent: chuyển về CÙNG luồng xử lý để
        # không bị mất nhịp (nhấp 2, 4... lần sẽ bị bỏ sót nếu nuốt nó ở đây)
        self.mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if self._hover_mode:
            event.ignore()
            return
        if self.is_dragging_ring:
            if not (event.buttons() & Qt.MouseButton.LeftButton):  # lỡ mất sự kiện nhả chuột
                self._cancel_ring_drag()
                return
            local = event.position()
            self._ring_pos = clamp_point((local.x(), local.y()), self.width(), self.height(), ICON / 2)
            now = time.perf_counter()
            if now - self._last_trail >= _TRAIL_EVERY_S:
                self._last_trail = now
                self._fx.trail(self._ring_pos[0], self._ring_pos[1] + ICON * 0.25)  # vài hạt sáng bay theo đuôi nhẫn
            self.update()
            return
        if self._press_global is None or not (event.buttons() & Qt.MouseButton.LeftButton):
            return
        current = event.globalPosition().toPoint()
        if not self._dragging and (current - self._press_global).manhattanLength() >= self._drag_threshold():
            self._dragging = True
            self._hold_timer.stop()  # đang kéo cửa sổ -> tuyệt đối không được kích hoạt nhấn giữ
            self.interacted.emit()
        if self._dragging:
            self._base = current - self._drag_offset
            self._apply_pos()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if self._hover_mode:
            event.ignore()
            return
        button = event.button()
        if button == Qt.MouseButton.LeftButton:
            if self.is_dragging_ring:
                self._release_ring(event)
                event.accept()
                return
            if self._gift_down:
                self._gift_down = False
                self.interacted.emit()
                gift = self.gift_box_rect()
                if gift is not None and gift.contains(event.position().toPoint()):
                    self.gift_clicked.emit()  # nhấn và nhả đều trên hộp quà = mở quà
                event.accept()
                return
            # Nhấp thật sự = có nhấn xuống, không kéo, và nhấn giữ chưa kích hoạt (nếu đã kích hoạt
            # thì lần nhả này không được cộng vào bộ đếm nhấp)
            was_click = self._press_global is not None and not self._dragging and not self._hold_fired
            self._reset_press()
            self.interacted.emit()
            if was_click:
                self.clicked.emit()
        elif button == Qt.MouseButton.RightButton:
            self.context_requested.emit(event.globalPosition().toPoint())
        event.accept()

    # ------------------------------------------------------- bàn phím
    def keyPressEvent(self, event) -> None:  # noqa: N802
        if event.key() == Qt.Key.Key_Escape.value:
            self.quit_requested.emit()
            return
        blocked = (
            Qt.KeyboardModifier.ControlModifier
            | Qt.KeyboardModifier.AltModifier
            | Qt.KeyboardModifier.MetaModifier
        )
        if not (event.modifiers() & blocked) and not event.isAutoRepeat():
            action = _KEY_ACTIONS.get(event.text().lower())
            if action:
                self.action_requested.emit(action)
                return
        super().keyPressEvent(event)  # Alt+F4 và các phím hệ thống đi tiếp

    def _on_hold(self) -> None:
        """Hết HOLD_MS: nếu vẫn đang giữ chuột trái tại chỗ thì phát tín hiệu nhấn giữ (đúng một lần)."""
        if self._hover_mode or self._press_global is None or self._dragging or self._hold_fired:
            return
        self._hold_fired = True
        self.long_pressed.emit()

    def closeEvent(self, event) -> None:  # noqa: N802  (Alt+F4)
        self._hold_timer.stop()
        self.quit_requested.emit()
        event.accept()
