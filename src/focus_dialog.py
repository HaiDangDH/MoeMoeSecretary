"""Hộp thoại đặt thời gian cho Focus Mode: giờ / phút / giây rồi bấm Bắt đầu.

- Một cửa sổ duy nhất, luôn nổi lên trên; đóng hộp thoại chỉ ẩn đi, không thoát ứng dụng.
- Nút Bắt đầu chỉ bật khi tổng thời gian > 0. Lần nhập gần nhất được nhớ trong config (``focus_last_seconds``).
"""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QSpinBox, QVBoxLayout

from .locales import tr
from .timeutil import join_hms, split_hms

# Khoảng cách trong hàng Giờ - Phút - Giây (px). Bản cũ dùng spacing mặc định của style (~6 px) giữa MỌI cặp
# phần tử cộng thêm addSpacing(8), nghĩa là: ô -> nhãn ~6 px, nhãn -> ô kế tiếp ~6 + 8 = 14 px (tổng ~20 px không
# tính chữ), và nhãn còn giãn ngang hút thêm chỗ trống. Giờ mọi khoảng cách đặt rõ ràng (spacing = 0, nhãn cố
# định bề rộng), nên khoảng cách từ mép ô này tới mép ô kế tiếp (gồm cả nhãn ~22 px) chỉ còn ~32 px thay vì ~42 px,
# tức khoảng 75% so với trước, vẫn đủ thoáng để chữ không dính vào ô bên cạnh.
_LABEL_GAP = 4  # ô số -> nhãn của chính nó
_FIELD_GAP = 6  # nhãn -> ô số kế tiếp


class FocusModeDialog(QDialog):
    start_requested = Signal(int)  # tổng số giây (> 0)

    def __init__(self, icon: QIcon) -> None:
        flags = Qt.WindowType.Dialog | Qt.WindowType.WindowCloseButtonHint | Qt.WindowType.WindowStaysOnTopHint
        super().__init__(None, flags)
        self.setAttribute(Qt.WidgetAttribute.WA_QuitOnClose, False)
        self.setWindowIcon(icon)

        self.spin_h = self._spin(23)
        self.spin_m = self._spin(59)
        self.spin_s = self._spin(59)
        self.lbl_intro = QLabel()
        self.lbl_intro.setWordWrap(True)
        self.lbl_h, self.lbl_m, self.lbl_s = QLabel(), QLabel(), QLabel()
        self.btn_start = QPushButton()
        self.btn_start.setDefault(True)
        self.btn_start.clicked.connect(self._on_start)
        self.btn_cancel = QPushButton()
        self.btn_cancel.clicked.connect(self.close)

        fields = ((self.spin_h, self.lbl_h), (self.spin_m, self.lbl_m), (self.spin_s, self.lbl_s))
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)  # khoảng cách do _LABEL_GAP / _FIELD_GAP quyết định, không phụ thuộc theme của hệ điều hành
        row.addStretch(1)  # co cụm giữa hộp thoại cho cân đối
        for index, (spin, label) in enumerate(fields):
            label.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Preferred)  # không giãn ngang hút chỗ
            row.addWidget(spin)
            row.addSpacing(_LABEL_GAP)
            row.addWidget(label)
            if index < len(fields) - 1:
                row.addSpacing(_FIELD_GAP)
        row.addStretch(1)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        buttons.addWidget(self.btn_start)
        buttons.addWidget(self.btn_cancel)

        layout = QVBoxLayout(self)
        layout.addWidget(self.lbl_intro)
        layout.addLayout(row)
        layout.addLayout(buttons)
        self.retranslate()
        self._update_start_enabled()

    def _spin(self, high: int) -> QSpinBox:
        spin = QSpinBox()
        spin.setRange(0, high)
        spin.setKeyboardTracking(True)  # nút Bắt đầu phản ứng ngay khi đang gõ
        spin.valueChanged.connect(lambda _v: self._update_start_enabled())
        return spin

    def total_seconds(self) -> int:
        return join_hms(self.spin_h.value(), self.spin_m.value(), self.spin_s.value())

    def _update_start_enabled(self) -> None:
        self.btn_start.setEnabled(self.total_seconds() > 0)

    def _on_start(self) -> None:
        total = self.total_seconds()
        if total > 0:
            self.start_requested.emit(total)
            self.close()

    def retranslate(self) -> None:
        self.setWindowTitle(tr("focus.title"))
        self.lbl_intro.setText(tr("focus.intro"))
        self.lbl_h.setText(tr("focus.hours"))
        self.lbl_m.setText(tr("focus.minutes"))
        self.lbl_s.setText(tr("focus.seconds"))
        self.btn_start.setText(tr("focus.start"))
        self.btn_cancel.setText(tr("focus.cancel"))

    def set_seconds(self, total: int) -> None:
        h, m, s = split_hms(total)
        self.spin_h.setValue(h)
        self.spin_m.setValue(m)
        self.spin_s.setValue(s)

    def show_front(self) -> None:
        if self.isMinimized():
            self.showNormal()
        else:
            self.show()
        self.raise_()
        self.activateWindow()
