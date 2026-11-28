"""Menu chuột phải (trên nhân vật) và icon khay hệ thống dùng CHUNG một QMenu.

Menu chỉ giữ các thao tác nhanh; mọi tuỳ chọn còn lại (kích thước, âm lượng, độ trong suốt, Hover Mode,
thoại khi rảnh, ngôn ngữ, trợ giúp...) nằm trong cửa sổ **Cài đặt** (``settings_dialog.py``):

    Chọn nhân vật · Trang phục tiếp theo · Trang phục trước · Focus Mode (↔ Hủy Focus Mode) ·
    Mở thư mục dữ liệu · Cài đặt · Thoát

Khi Hover Mode / Focus Mode bật, chuột xuyên qua nhân vật nên không mở được menu chuột phải; icon khay
hệ thống (cùng menu này) luôn là đường để Hủy Focus Mode hoặc thoát.
"""
from __future__ import annotations

from PySide6.QtCore import QObject, QPoint, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

from .locales import tr


class AppMenu(QObject):
    choose_ship = Signal()
    next_skin = Signal()
    prev_skin = Signal()
    focus_requested = Signal()  # mở hộp thoại đặt thời gian Focus Mode
    focus_cancel_requested = Signal()  # "Hủy Focus Mode" (bộ điều khiển hỏi xác nhận)
    open_data = Signal()
    settings_requested = Signal()
    quit_requested = Signal()
    tray_clicked = Signal()  # nhấp trái vào icon khay -> đưa nhân vật lên trước

    def __init__(self, icon: QIcon) -> None:
        super().__init__()
        self.menu = QMenu()
        self._ship_name = ""
        self._focus_text: str | None = None  # "HH:MM:SS" còn lại khi đang Focus Mode

        self._a_choose = self.menu.addAction("")
        self._a_choose.triggered.connect(lambda: self.choose_ship.emit())
        self.menu.addSeparator()

        self._a_next = self.menu.addAction("")
        self._a_next.triggered.connect(lambda: self.next_skin.emit())
        self._a_prev = self.menu.addAction("")
        self._a_prev.triggered.connect(lambda: self.prev_skin.emit())
        self.menu.addSeparator()

        # Hai mục thay thế nhau: chỉ một trong hai hiện tuỳ trạng thái Focus Mode
        self._a_focus = self.menu.addAction("")
        self._a_focus.triggered.connect(lambda: self.focus_requested.emit())
        self._a_focus_cancel = self.menu.addAction("")
        self._a_focus_cancel.triggered.connect(lambda: self.focus_cancel_requested.emit())
        self._a_focus_cancel.setVisible(False)
        self.menu.addSeparator()

        self._a_open = self.menu.addAction("")
        self._a_open.triggered.connect(lambda: self.open_data.emit())
        self._a_settings = self.menu.addAction("")
        self._a_settings.triggered.connect(lambda: self.settings_requested.emit())
        self.menu.addSeparator()
        self._a_quit = self.menu.addAction("")
        self._a_quit.triggered.connect(lambda: self.quit_requested.emit())

        self.tray: QSystemTrayIcon | None = None
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray = QSystemTrayIcon(icon)
            self.tray.setContextMenu(self.menu)
            self.tray.activated.connect(self._on_tray_activated)
            self.tray.show()

        self.retranslate()

    # ------------------------------------------------------------------
    def _on_tray_activated(self, reason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            self.tray_clicked.emit()

    def retranslate(self, ship_name: str | None = None) -> None:
        if ship_name is not None:
            self._ship_name = ship_name
        self._a_choose.setText(tr("menu.choose_ship"))
        self._a_next.setText(tr("menu.next_skin"))
        self._a_prev.setText(tr("menu.prev_skin"))
        self._a_focus.setText(tr("menu.focus"))
        self._a_focus_cancel.setText(tr("menu.focus_cancel"))
        self._a_open.setText(tr("menu.open_data"))
        self._a_settings.setText(tr("menu.settings"))
        self._a_quit.setText(tr("menu.quit"))
        self._refresh_tooltip()

    # -- Focus Mode ------------------------------------------------------
    def set_focus_active(self, on: bool) -> None:
        """Đang Focus Mode: thay "Focus Mode" bằng "Hủy Focus Mode"."""
        self._a_focus.setVisible(not on)
        self._a_focus_cancel.setVisible(on)
        if not on:
            self._focus_text = None
            self._refresh_tooltip()

    def set_focus_remaining(self, text: str | None) -> None:
        """Cập nhật tooltip của icon khay với thời gian còn lại ("HH:MM:SS"); None để bỏ."""
        self._focus_text = text
        self._refresh_tooltip()

    # -- tooltip / thông báo ---------------------------------------------
    def set_tooltip(self, ship_name: str) -> None:
        self._ship_name = ship_name
        self._refresh_tooltip()

    def _refresh_tooltip(self) -> None:
        if self.tray is None:
            return
        name = self._ship_name or "..."
        if self._focus_text:
            self.tray.setToolTip(tr("tray.tooltip_focus", name=name, time=self._focus_text))
        else:
            self.tray.setToolTip(tr("tray.tooltip", name=name))

    def show_message(self, text: str) -> bool:
        """Thông báo của khay hệ thống (không đè lên bong bóng thoại); False nếu không có khay."""
        if self.tray is None:
            return False
        self.tray.showMessage("Moe Moe Secretary", text, QSystemTrayIcon.MessageIcon.Warning, 8000)
        return True

    def popup(self, global_pos: QPoint) -> None:
        self.menu.popup(global_pos)

    def hide_tray(self) -> None:
        if self.tray is not None:
            self.tray.hide()
