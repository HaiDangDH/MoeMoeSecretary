"""Bong bóng thoại: cửa sổ riêng, trong suốt, bấm xuyên qua, tự ẩn sau vài giây.

Bong bóng có hai tầng chữ để người đọc phân biệt ngay:
- ``notice``: thông báo HỆ THỐNG (cộng điểm thân mật, hộp quà, trao nhẫn, bật/tắt Hover / Focus...) -
  dòng nhỏ, in nghiêng, màu nhấn nhẹ, nằm TRÊN CÙNG;
- ``text``: lời thoại của nhân vật - chữ thường, nằm DƯỚI, cách ``notice`` bằng một đường kẻ mảnh.

Lưu ý: văn bản đi qua HTML của ``QTextDocument`` nên ký tự ``\\n`` thô sẽ bị gộp thành khoảng trắng
(đây chính là lý do trước kia thông báo dính liền với lời thoại). :func:`_to_html` đổi mọi xuống dòng
thành ``<br>`` nên ``\\n`` luôn là một lần xuống dòng thật.
"""
from __future__ import annotations

import html
import math

from PySide6.QtCore import QPointF, QRect, QRectF, Qt, QTimer
from PySide6.QtGui import (
    QColor, QFont, QGuiApplication, QPainter, QPainterPath, QPen, QTextDocument, QTextOption,
)
from PySide6.QtWidgets import QWidget

MAX_TEXT_WIDTH = 300
PAD = 12
RADIUS = 12
TAIL_H = 12
TAIL_HALF_W = 9
BORDER = 2
NOTICE_GAP = 6  # khoảng đệm phía trên và phía dưới đường kẻ ngăn thông báo với lời thoại
NOTICE_COLOR = "#5468B0"  # xanh chàm dịu: khác hẳn màu chữ thoại (#222233) nhưng vẫn dễ đọc
SEPARATOR_COLOR = QColor(110, 130, 190, 90)


def _to_html(text: str, color: str, *, keep_blank: bool = True) -> str:
    """Văn bản thô -> HTML: thoát ký tự đặc biệt và đổi MỌI xuống dòng (``\\n``) thành ``<br>``."""
    lines = text.splitlines()
    if not keep_blank:
        lines = [ln.strip() for ln in lines if ln.strip()]
    return f'<div style="color:{color};">' + "<br>".join(html.escape(ln) for ln in lines) + "</div>"


class BubbleWindow(QWidget):
    def __init__(self, on_top: bool = True) -> None:
        flags = (
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowDoesNotAcceptFocus
            | Qt.WindowType.WindowTransparentForInput
        )
        if on_top:
            flags |= Qt.WindowType.WindowStaysOnTopHint
        super().__init__(None, flags)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)

        font = QFont()
        font.setFamilies(["Segoe UI", "Arial", "Tahoma"])
        font.setPointSizeF(10.5)

        notice_font = QFont(font)
        notice_font.setPointSizeF(8.5)
        notice_font.setItalic(True)

        option = QTextOption()
        option.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)

        self._doc = QTextDocument(self)  # lời thoại nhân vật
        self._doc.setDefaultFont(font)
        self._doc.setDefaultTextOption(option)
        self._doc.setDocumentMargin(0)

        self._note_doc = QTextDocument(self)  # thông báo hệ thống (nhỏ hơn, nghiêng, màu nhấn)
        self._note_doc.setDefaultFont(notice_font)
        self._note_doc.setDefaultTextOption(option)
        self._note_doc.setDocumentMargin(0)

        self._note_h = 0  # chiều cao từng khối (0 = không có)
        self._text_h = 0
        self._content_w = 0
        self._body_h = 0
        self._tail_x = 0
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.hide)
        self.serial = 0  # tăng mỗi khi hiện một thông báo mới: để biết bong bóng đang hiện có còn là của mình không

    # ------------------------------------------------------------------
    def show_message(self, text: str, anchor: QRect, persist: bool = False, notice: str = "") -> None:
        """Hiện bong bóng phía trên ``anchor`` (hình chữ nhật của nhân vật).

        ``text`` là lời thoại nhân vật; ``notice`` (tuỳ chọn) là thông báo hệ thống, luôn nằm trên một dòng
        riêng phía TRÊN lời thoại (nhiều dòng thì ngăn bằng ``\\n``). Có thể chỉ truyền một trong hai.
        """
        text, notice = text.strip(), notice.strip()
        if not text and not notice:
            return

        docs = []
        if notice:
            self._note_doc.setHtml(_to_html(notice, NOTICE_COLOR, keep_blank=False))
            docs.append(self._note_doc)
        else:
            self._note_doc.clear()
        if text:
            self._doc.setHtml(_to_html(text, "#222233"))
            docs.append(self._doc)
        else:
            self._doc.clear()

        # cả hai khối dùng chung một bề rộng để đường kẻ ngăn chạy suốt chiều ngang bong bóng
        ideal = 0.0
        for doc in docs:
            doc.setTextWidth(MAX_TEXT_WIDTH)
            ideal = max(ideal, min(float(MAX_TEXT_WIDTH), doc.idealWidth()))
        for doc in docs:
            doc.setTextWidth(ideal + 1)

        self._note_h = math.ceil(self._note_doc.size().height()) if notice else 0
        self._text_h = math.ceil(self._doc.size().height()) if text else 0
        self._content_w = int(ideal + 1)
        separator = 2 * NOTICE_GAP + 1 if (notice and text) else 0
        content_h = self._note_h + separator + self._text_h

        body_w = self._content_w + 2 * PAD + 2 * BORDER
        self._body_h = content_h + 2 * PAD + 2 * BORDER
        self.setFixedSize(body_w, self._body_h + TAIL_H)

        self.serial += 1
        self._timer.stop()
        if not persist:
            self._timer.start(min(12000, max(3500, 70 * (len(text) + len(notice)))))
        self.reposition(anchor)
        if not self.isVisible():
            self.show()
        self.raise_()
        self.update()

    def reposition(self, anchor: QRect) -> None:
        screen = QGuiApplication.screenAt(anchor.center()) or QGuiApplication.primaryScreen()
        area = screen.availableGeometry()
        w, h = self.width(), self.height()
        x = anchor.center().x() - w // 2
        y = anchor.top() - h + 8
        x = max(area.left() + 4, min(x, area.right() - w - 4))
        y = max(area.top() + 4, min(y, area.bottom() - h - 4))
        self.move(x, y)
        margin = RADIUS + TAIL_HALF_W + BORDER
        self._tail_x = max(margin, min(anchor.center().x() - x, w - margin))
        self.update()

    def hide_message(self) -> None:
        self._timer.stop()
        self.hide()

    def hide_after(self, ms: int, serial: int | None = None) -> None:
        """Hẹn giờ tắt bong bóng sau ``ms`` mili-giây (dùng cho bong bóng ``persist=True`` khi giọng nói đã hết).

        ``serial`` là ``self.serial`` lúc hiện thông báo của người gọi: nếu từ đó đã có thông báo khác thay thế
        (``serial`` đã đổi) thì KHÔNG làm gì, để không tắt nhầm thông báo mới.
        """
        if serial is not None and serial != self.serial:
            return
        if self.isVisible():
            self._timer.start(max(0, ms))

    # ------------------------------------------------------------------
    def paintEvent(self, _event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        body = QRectF(BORDER / 2, BORDER / 2, self.width() - BORDER, self._body_h - BORDER)
        path = QPainterPath()
        path.addRoundedRect(body, RADIUS, RADIUS)
        tail = QPainterPath()
        base_y = body.bottom() - 0.5
        tail.moveTo(QPointF(self._tail_x - TAIL_HALF_W, base_y))
        tail.lineTo(QPointF(self._tail_x, base_y + TAIL_H - BORDER))
        tail.lineTo(QPointF(self._tail_x + TAIL_HALF_W, base_y))
        tail.closeSubpath()
        shape = path.united(tail)

        p.fillPath(shape, QColor(255, 255, 255, 242))
        p.setPen(QPen(QColor(110, 130, 190), BORDER))
        p.drawPath(shape)

        p.translate(PAD + BORDER, PAD + BORDER)
        y = 0.0
        if self._note_h:  # thông báo hệ thống ở trên cùng
            self._note_doc.drawContents(p)
            y += self._note_h
            if self._text_h:  # đường kẻ mảnh ngăn với lời thoại
                line_y = y + NOTICE_GAP + 0.5
                p.setPen(QPen(SEPARATOR_COLOR, 1))
                p.drawLine(QPointF(0.0, line_y), QPointF(float(self._content_w), line_y))
                y += 2 * NOTICE_GAP + 1
        if self._text_h:  # lời thoại nhân vật ở dưới
            p.translate(0.0, y)
            self._doc.drawContents(p)
        p.end()
