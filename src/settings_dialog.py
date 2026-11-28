"""Cửa sổ Cài đặt: gom mọi tuỳ chọn không nằm trong menu chuột phải.

- Chỉ một cửa sổ duy nhất (do ``Controller`` giữ), luôn nổi lên trên; đóng nó chỉ ẩn đi, không thoát
  ứng dụng (``WA_QuitOnClose`` tắt, ``app.py`` đặt ``setQuitOnLastWindowClosed(False)``).
- Các công tắc (luôn trên cùng, lơ lửng, lật, Hover Mode), ngôn ngữ và phím tắt áp dụng NGAY khi chỉnh.
  Các ô SỐ (kích thước, độ trong suốt, âm lượng, thoại khi rảnh) chỉ được áp dụng khi bấm "Áp dụng" hoặc
  nhấn ``Enter`` / ``Return``: lúc đó cấu hình được ghi vào config.yaml và nhân vật / âm thanh cập nhật
  ngay, nhưng cửa sổ KHÔNG đóng. Cửa sổ chỉ đóng bằng nút "Đóng", nút X hoặc ``Esc``.
  Khi nạp giá trị từ cấu hình vào các ô (``load``) thì KHÔNG phát tín hiệu.
- Vì sao ``Enter`` từng đóng cửa sổ: ``QSpinBox`` bỏ qua (``ignore``) phím Enter nên sự kiện nổi lên
  ``QDialog.keyPressEvent``, nơi nó "bấm" nút mặc định (``btn_close``). Giờ MỌI nút đều tắt ``autoDefault`` /
  ``default`` nên không còn nút mặc định, và ``keyPressEvent`` của hộp thoại gọi :meth:`apply_settings`.
- ``KeyBindButton`` ghi phím / tổ hợp phím hoặc nút chuột giữa / Mouse 4 / Mouse 5 bằng BỘ LỌC SỰ KIỆN của
  ứng dụng, không dùng ``grabMouse()`` / ``grabKeyboard()`` (nguồn gốc của lỗi kẹt "mouse capture").
"""
from __future__ import annotations

import math

from PySide6.QtCore import QEvent, Qt, QTimer, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from .affinity import TIER_NAMES, CharacterStatus, oath_status_key
from .config import IDLE_VOICE_MAX, IDLE_VOICE_MIN, Config
from .keyspec import (
    MOD_ALT,
    MOD_CONTROL,
    MOD_SHIFT,
    MOD_WIN,
    binding_spec,
    compose_binding,
    format_hotkey,
    parse_binding,
    qt_key_to_vk,
)
from .locales import LANGUAGE_NAMES, tr

_MODIFIER_ONLY_KEYS = (
    "Key_Control", "Key_Shift", "Key_Alt", "Key_AltGr", "Key_Meta", "Key_Super_L", "Key_Super_R", "Key_CapsLock",
)
_MODIFIER_ONLY_VALUES = {getattr(Qt.Key, name).value for name in _MODIFIER_ONLY_KEYS if hasattr(Qt.Key, name)}

# Nút chuột được phép gán -> dạng lưu. Chuột trái / phải KHÔNG nằm trong đây: gán chúng sẽ khoá thao tác cơ bản.
_BINDABLE_MOUSE = {
    Qt.MouseButton.MiddleButton: "mouse:middle",
    Qt.MouseButton.XButton1: "mouse:x1",
    Qt.MouseButton.XButton2: "mouse:x2",
}

_IDLE_FACTOR = {"min": 60, "sec": 1}  # giây trên mỗi đơn vị hiển thị


def _idle_limits(unit: str) -> tuple[int, int]:
    """(giá trị nhỏ nhất > 0, lớn nhất) của ô thoại khi rảnh theo đơn vị: tối thiểu 1 phút / 10 giây."""
    factor = _IDLE_FACTOR[unit]
    return max(1, math.ceil(IDLE_VOICE_MIN / factor)), IDLE_VOICE_MAX // factor


class KeyBindButton(QPushButton):
    """Nút "ghi phím": bấm vào rồi nhấn phím / tổ hợp phím / nút chuột muốn gán.

    - Bàn phím: phím đơn (F1-F24, chữ, số, Insert, Delete, Home...) hoặc tổ hợp Ctrl / Alt / Shift / Win +
      phím; chỉ nhấn riêng phím bổ trợ thì bỏ qua và chờ tiếp. ``Esc`` đứng một mình = huỷ ghi.
    - Chuột: nút giữa, Mouse 4 (XButton1), Mouse 5 (XButton2). Chuột trái / phải KHÔNG bao giờ được gán
      (chuột trái = huỷ ghi và vẫn bấm bình thường).
    - ``binding_changed`` phát dạng LƯU (``"key:F12"`` / ``"mouse:x1"``).
    - ``recording_changed(True)`` được phát khi bắt đầu chờ: bộ điều khiển phải GỠ phím tắt toàn cục đang
      đăng ký trong lúc đó, nếu không hệ điều hành nuốt mất phím (ví dụ F12 đang là phím Hover).

    Không dùng ``grabMouse()`` / ``grabKeyboard()``: bản cũ gọi chúng ngay trong tín hiệu ``clicked`` (đúng lúc
    nút chuột vừa nhả), rất dễ để lại "mouse capture" của Windows đè lên cả hệ thống nếu đường thoát nào
    quên ``release``. Thay vào đó, trong lúc ghi nút cài một bộ lọc sự kiện ở cấp ``QApplication`` để bắt
    phím và nút chuột ở bất cứ đâu trong chương trình; bộ lọc luôn được gỡ khi kết thúc / huỷ / ẩn / đóng.
    """

    binding_changed = Signal(str)
    recording_changed = Signal(bool)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._binding = ""  # dạng lưu
        self._recording = False
        self.setAutoDefault(False)  # Enter không được tự "bấm" nút này / đóng hộp thoại
        self.setDefault(False)
        self.setMinimumWidth(180)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.clicked.connect(self._toggle)
        self._refresh_text()

    # ------------------------------------------------------------------
    def binding(self) -> str:
        return self._binding

    def set_binding(self, text: str) -> None:
        self._binding = binding_spec(text) or text
        self._refresh_text()

    def is_recording(self) -> bool:
        return self._recording

    def retranslate(self) -> None:
        self._refresh_text()

    def _refresh_text(self) -> None:
        if self._recording:
            self.setText(tr("settings.bind_waiting"))
        else:
            self.setText(format_hotkey(self._binding) if self._binding else tr("settings.bind_none"))

    def _toggle(self) -> None:
        self.stop_recording() if self._recording else self._start()

    def _start(self) -> None:
        if self._recording:
            return
        self._recording = True
        self._refresh_text()
        app = QApplication.instance()
        if app is not None:
            app.installEventFilter(self)
        self.setFocus(Qt.FocusReason.OtherFocusReason)
        self.recording_changed.emit(True)

    def _end_recording(self) -> None:
        """Gỡ bộ lọc và về trạng thái bình thường (KHÔNG phát tín hiệu); gọi nhiều lần cũng an toàn."""
        self._recording = False
        app = QApplication.instance()
        if app is not None:
            app.removeEventFilter(self)
        self._refresh_text()

    def stop_recording(self) -> None:
        """Huỷ / kết thúc chờ phím: gỡ bộ lọc rồi báo để bộ điều khiển đăng ký lại phím tắt toàn cục."""
        if not self._recording:
            return
        self._end_recording()
        self.recording_changed.emit(False)

    def _commit(self, spec: str) -> None:
        """Chốt phím / nút chuột mới. Thứ tự: gỡ bộ lọc -> báo phím mới -> báo đã xong ghi."""
        self._binding = spec
        self._end_recording()
        self.binding_changed.emit(spec)  # bộ điều khiển thay phím tắt toàn cục (gỡ cái cũ rồi mới đăng ký)
        self.recording_changed.emit(False)  # chỉ khôi phục nếu lúc này chưa có phím nào đang đăng ký

    # ------------------------------------------------------------------ bắt sự kiện
    def eventFilter(self, watched, event) -> bool:  # noqa: N802
        if not self._recording:
            return False
        etype = event.type()
        if etype == QEvent.Type.ShortcutOverride:
            event.accept()  # không để phím tắt nào của Qt cướp phím trong lúc ghi
            return True
        if etype == QEvent.Type.KeyPress:
            self._handle_key(event)
            return True  # nuốt MỌI phím trong lúc ghi (kể cả Enter / Esc / Tab): không đóng hộp thoại, không đổi tiêu điểm
        # Chỉ xét sự kiện đã tới widget (Qt bắn trước một lần cho QWindow rồi mới chuyển xuống widget)
        if etype in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonDblClick) and isinstance(watched, QWidget):
            return self._handle_mouse(watched, event)
        return False

    def _handle_key(self, event) -> None:
        if event.isAutoRepeat():
            return
        key = event.key()
        if key in _MODIFIER_ONLY_VALUES:
            return  # mới nhấn phím bổ trợ: chờ phím chính
        mods = event.modifiers()
        if key == Qt.Key.Key_Escape.value and not (
            mods & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier | Qt.KeyboardModifier.ShiftModifier)
        ):
            self.stop_recording()  # Esc trần = huỷ
            return
        flags = 0
        if mods & Qt.KeyboardModifier.ControlModifier:
            flags |= MOD_CONTROL
        if mods & Qt.KeyboardModifier.AltModifier:
            flags |= MOD_ALT
        if mods & Qt.KeyboardModifier.ShiftModifier:
            flags |= MOD_SHIFT
        if mods & Qt.KeyboardModifier.MetaModifier:
            flags |= MOD_WIN
        # Mã phím ảo gốc đúng với phím vật lý (Shift+1 vẫn là "1"); thiếu thì suy từ mã phím Qt
        text = compose_binding(flags, event.nativeVirtualKey())
        if text is None:
            vk = qt_key_to_vk(key)
            text = compose_binding(flags, vk) if vk else None
        spec = binding_spec(text) if text else None
        if spec is not None:
            self._commit(spec)  # phím không hỗ trợ: bỏ qua, tiếp tục chờ

    def _handle_mouse(self, watched, event) -> bool:
        button = event.button()
        spec = _BINDABLE_MOUSE.get(button)
        if spec is not None:
            self._commit(spec)
            return True  # nuốt lần NHẤN này để nó không làm gì khác (vd. nút giữa trên nhân vật = thoát)
        if button == Qt.MouseButton.LeftButton:
            if watched is not self:  # nhấp trái ra ngoài nút = huỷ; nhấp lên chính nút thì để "clicked" lo
                self.stop_recording()
            return False  # luôn cho cú nhấp trái đi tiếp như bình thường
        return True  # chuột phải / nút lạ: bỏ qua, không gán và không mở menu

    def focusOutEvent(self, event) -> None:  # noqa: N802
        super().focusOutEvent(event)
        if self._recording and not self.hasFocus():
            self.stop_recording()  # mất tiêu điểm (đổi cửa sổ...) thì thôi chờ

    def hideEvent(self, event) -> None:  # noqa: N802
        self.stop_recording()  # cửa sổ bị ẩn / đóng giữa lúc đang chờ phím
        super().hideEvent(event)


class SettingsDialog(QDialog):
    scale_changed = Signal(int)  # phần trăm 20 - 300
    opacity_changed = Signal(int)  # phần trăm 10 - 100
    volume_changed = Signal(int)  # 0 - 100
    top_toggled = Signal(bool)
    floating_toggled = Signal(bool)
    flip_toggled = Signal(bool)
    hover_toggled = Signal(bool)
    binding_changed = Signal(str)
    binding_recording = Signal(bool)
    idle_changed = Signal(int, str)  # (giây; 0 = tắt, đơn vị hiển thị "min" | "sec")
    language_changed = Signal(str)
    help_requested = Signal()
    reset_requested = Signal()  # đã được người dùng xác nhận

    def __init__(self, icon: QIcon) -> None:
        flags = Qt.WindowType.Dialog | Qt.WindowType.WindowCloseButtonHint | Qt.WindowType.WindowStaysOnTopHint
        super().__init__(None, flags)
        self.setAttribute(Qt.WidgetAttribute.WA_QuitOnClose, False)
        self.setWindowIcon(icon)
        self.setMinimumWidth(460)
        self._loading = False
        self._status = CharacterStatus()
        self._idle_unit = "min"  # đơn vị đang hiển thị ở ô thoại khi rảnh
        self._applied: dict = {}  # giá trị đã áp dụng gần nhất (để chỉ phát tín hiệu cho ô thật sự đổi)

        # --- Hiển thị & Âm thanh --------------------------------------------------
        self.spin_scale = self._spin(20, 300, 5, "%")
        self.spin_opacity = self._spin(10, 100, 1, "%")
        self.spin_volume = self._spin(0, 100, 1, "%")
        self.chk_top = QCheckBox()
        self.chk_float = QCheckBox()
        self.chk_flip = QCheckBox()
        # Ô số: chỉ đánh dấu "có thay đổi chờ áp dụng"; áp dụng thật ở apply_settings() (nút Áp dụng / Enter)
        for spin in (self.spin_scale, self.spin_opacity, self.spin_volume):
            spin.valueChanged.connect(self._mark_dirty)
        self.chk_top.toggled.connect(lambda v: self._emit(self.top_toggled, v))
        self.chk_float.toggled.connect(lambda v: self._emit(self.floating_toggled, v))
        self.chk_flip.toggled.connect(lambda v: self._emit(self.flip_toggled, v))

        self.grp_display = QGroupBox()
        form = QFormLayout(self.grp_display)
        self.lbl_scale, self.lbl_opacity, self.lbl_volume = QLabel(), QLabel(), QLabel()
        form.addRow(self.lbl_scale, self.spin_scale)
        form.addRow(self.lbl_opacity, self.spin_opacity)
        form.addRow(self.lbl_volume, self.spin_volume)
        form.addRow(self.chk_top)
        form.addRow(self.chk_float)
        form.addRow(self.chk_flip)

        # --- Hover Mode, phím tắt, thoại rảnh, ngôn ngữ ------------------------------
        self.chk_hover = QCheckBox()
        self.chk_hover.toggled.connect(lambda v: self._emit(self.hover_toggled, v))
        self.btn_bind = KeyBindButton()
        self.btn_bind.binding_changed.connect(self._on_binding)
        self.btn_bind.recording_changed.connect(self.binding_recording.emit)
        self.lbl_bind = QLabel()
        self.lbl_bind_hint = QLabel()
        self.lbl_bind_hint.setWordWrap(True)
        self.lbl_bind_hint.setStyleSheet("color:#B45309;")
        self.spin_idle = self._spin(0, IDLE_VOICE_MAX // 60, 1, "")  # khoảng / đơn vị đặt lại ở _set_idle_display
        self.spin_idle.valueChanged.connect(self._on_idle)
        self.combo_idle_unit = QComboBox()  # Phút | Giây
        self.combo_idle_unit.addItem("", "min")
        self.combo_idle_unit.addItem("", "sec")
        self.combo_idle_unit.setMinimumWidth(84)
        self.combo_idle_unit.currentIndexChanged.connect(self._on_idle_unit)
        idle_row = QHBoxLayout()
        idle_row.setContentsMargins(0, 0, 0, 0)
        idle_row.setSpacing(6)
        idle_row.addWidget(self.spin_idle, 1)
        idle_row.addWidget(self.combo_idle_unit)
        self.lbl_idle = QLabel()
        self.combo_lang = QComboBox()
        for code, name in LANGUAGE_NAMES.items():
            self.combo_lang.addItem(name, code)
        self.combo_lang.currentIndexChanged.connect(self._on_language)
        self.lbl_lang = QLabel()
        self.btn_help = QPushButton()
        self.btn_help.clicked.connect(lambda: self.help_requested.emit())

        self.grp_modes = QGroupBox()
        modes = QFormLayout(self.grp_modes)
        modes.addRow(self.chk_hover)
        modes.addRow(self.lbl_bind, self.btn_bind)
        modes.addRow(self.lbl_bind_hint)
        modes.addRow(self.lbl_idle, idle_row)
        modes.addRow(self.lbl_lang, self.combo_lang)
        modes.addRow(self.btn_help)

        # --- Trạng thái nhân vật hiện tại ----------------------------------------------
        self.grp_status = QGroupBox()
        status = QVBoxLayout(self.grp_status)
        self.lbl_points = QLabel()
        self.lbl_tier = QLabel()
        self.lbl_oath = QLabel()  # Trạng thái Tuyên thệ (Oath Status)
        self.lbl_gift = QLabel()
        self.lbl_gift.setWordWrap(True)
        self.btn_reset = QPushButton()
        self.btn_reset.clicked.connect(self._confirm_reset)
        for widget in (self.lbl_points, self.lbl_tier, self.lbl_oath, self.lbl_gift, self.btn_reset):
            status.addWidget(widget)

        self.btn_apply = QPushButton()
        self.btn_apply.setEnabled(False)  # chỉ bật khi có ô số thay đổi chưa áp dụng
        self.btn_apply.clicked.connect(self.apply_settings)
        self.btn_close = QPushButton()
        self.btn_close.clicked.connect(self.close)
        self.lbl_applied = QLabel()
        self.lbl_applied.setStyleSheet("color:#15803D;")
        self._applied_timer = QTimer(self)
        self._applied_timer.setSingleShot(True)
        self._applied_timer.timeout.connect(lambda: self.lbl_applied.setText(""))
        bottom = QHBoxLayout()
        bottom.addWidget(self.lbl_applied)
        bottom.addStretch(1)
        bottom.addWidget(self.btn_apply)
        bottom.addWidget(self.btn_close)

        # KHÔNG nút nào được là nút mặc định: nếu có, phím Enter (QSpinBox bỏ qua Enter nên nó nổi lên hộp
        # thoại) sẽ "bấm" nút đó và đóng cửa sổ. Enter được xử lý riêng ở keyPressEvent -> apply_settings().
        for button in (self.btn_bind, self.btn_help, self.btn_reset, self.btn_apply, self.btn_close):
            button.setAutoDefault(False)
            button.setDefault(False)

        layout = QVBoxLayout(self)
        for box in (self.grp_display, self.grp_modes, self.grp_status):
            layout.addWidget(box)
        layout.addLayout(bottom)
        self.retranslate()

    # ------------------------------------------------------------------ tiện ích
    @staticmethod
    def _spin(low: int, high: int, step: int, suffix: str) -> QSpinBox:
        spin = QSpinBox()
        spin.setRange(low, high)
        spin.setSingleStep(step)
        if suffix:
            spin.setSuffix(suffix if suffix.startswith(" ") else " " + suffix)
        spin.setKeyboardTracking(False)
        return spin

    def _emit(self, signal, value) -> None:
        if not self._loading:
            signal.emit(value)

    def _on_binding(self, spec: str) -> None:
        self._update_bind_hint(spec)
        self.binding_changed.emit(spec)

    # ---- thoại khi rảnh: ô số + đơn vị Phút / Giây ------------------------------
    def idle_seconds(self) -> int:
        """Giá trị đang hiển thị ở ô thoại khi rảnh, quy ra GIÂY (0 = tắt)."""
        return self.spin_idle.value() * _IDLE_FACTOR[self._idle_unit]

    def _set_idle_display(self, seconds: int, unit: str) -> None:
        """Hiện ``seconds`` theo ``unit`` (đặt lại khoảng cho phép; 0 = tắt; có giá trị thì kẹp tối thiểu 1 phút / 10 giây).

        Chỉ gọi khi ``_loading`` đang bật (không phát tín hiệu). Đổi sang Phút thì làm tròn tới phút gần nhất.
        """
        factor = _IDLE_FACTOR[unit]
        low, high = _idle_limits(unit)
        self._idle_unit = unit
        index = self.combo_idle_unit.findData(unit)
        if index >= 0:
            self.combo_idle_unit.setCurrentIndex(index)
        self.spin_idle.setRange(0, high)
        self.spin_idle.setSingleStep(1 if unit == "min" else 5)
        value = 0 if seconds <= 0 else min(high, max(low, math.floor(seconds / factor + 0.5)))
        self.spin_idle.setValue(value)

    def _on_idle(self, value: int) -> None:
        if self._loading:
            return
        low, _high = _idle_limits(self._idle_unit)
        if 0 < value < low:  # chỉ chấp nhận 0 (tắt) hoặc >= 1 phút / 10 giây: tránh thoại phát liên tục
            self._loading = True
            try:
                self.spin_idle.setValue(low)
            finally:
                self._loading = False
        self._mark_dirty()

    def _on_idle_unit(self, _index: int) -> None:
        """Đổi Phút <-> Giây: quy đổi số đang hiển thị (300 giây <-> 5 phút) thay vì giữ nguyên con số."""
        if self._loading:
            return
        new_unit = self.combo_idle_unit.currentData()
        if new_unit not in _IDLE_FACTOR or new_unit == self._idle_unit:
            return
        seconds = self.idle_seconds()  # theo đơn vị CŨ (self._idle_unit chưa đổi)
        self._loading = True
        try:
            self._set_idle_display(seconds, new_unit)
        finally:
            self._loading = False
        self._mark_dirty()

    # ---- Áp dụng -------------------------------------------------------------------
    def _mark_dirty(self, *_args) -> None:
        if not self._loading:
            self.btn_apply.setEnabled(True)
            self.lbl_applied.setText("")

    def _snapshot(self) -> dict:
        return {
            "scale": self.spin_scale.value(),
            "opacity": self.spin_opacity.value(),
            "volume": self.spin_volume.value(),
            "idle": (self.idle_seconds(), self._idle_unit),
        }

    def apply_settings(self) -> None:
        """Áp dụng NGAY các ô số: ghi config.yaml và cập nhật nhân vật / âm thanh. KHÔNG đóng cửa sổ.

        Gọi từ nút "Áp dụng" và từ phím Enter / Return. Chỉ phát tín hiệu cho ô thật sự đã đổi.
        """
        for spin in (self.spin_scale, self.spin_opacity, self.spin_volume, self.spin_idle):
            spin.interpretText()  # chốt chữ đang gõ dở (chưa Enter / chưa rời ô)
        now, before = self._snapshot(), self._applied
        changed = False
        if now["scale"] != before.get("scale"):
            self.scale_changed.emit(now["scale"])
            changed = True
        if now["opacity"] != before.get("opacity"):
            self.opacity_changed.emit(now["opacity"])
            changed = True
        if now["volume"] != before.get("volume"):
            self.volume_changed.emit(now["volume"])
            changed = True
        if now["idle"] != before.get("idle"):  # đổi đơn vị mà tổng giây không đổi vẫn phải lưu đơn vị mới
            self.idle_changed.emit(*now["idle"])
            changed = True
        self._applied = now
        self.btn_apply.setEnabled(False)
        if changed:
            self.lbl_applied.setText(tr("settings.applied"))
            self._applied_timer.start(2500)

    def _on_language(self, _index: int) -> None:
        if not self._loading:
            self.language_changed.emit(self.combo_lang.currentData())

    def _confirm_reset(self) -> None:
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle(tr("settings.reset_title"))
        box.setText(tr("settings.reset_confirm", name=self._status.ship_name or "..."))
        box.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        box.setDefaultButton(QMessageBox.StandardButton.No)
        box.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
        if box.exec() == QMessageBox.StandardButton.Yes:
            self.reset_requested.emit()

    def _update_bind_hint(self, spec: str) -> None:
        binding = parse_binding(spec)
        if binding is None:
            self.lbl_bind_hint.setText("")
        elif binding.kind == "mouse":  # nút chuột chỉ được lắng nghe, vẫn hoạt động ở ứng dụng khác
            self.lbl_bind_hint.setText(tr("settings.bind_risky_mouse", button=binding.text))
        elif binding.risky:
            self.lbl_bind_hint.setText(tr("settings.bind_risky_key", hotkey=binding.text))
        else:
            self.lbl_bind_hint.setText("")

    # ------------------------------------------------------------------ nội dung
    def retranslate(self) -> None:
        self.setWindowTitle(tr("settings.title"))
        self.grp_display.setTitle(tr("settings.group_display"))
        self.lbl_scale.setText(tr("settings.scale"))
        self.lbl_opacity.setText(tr("menu.opacity"))
        self.lbl_volume.setText(tr("settings.volume"))
        self.chk_top.setText(tr("menu.always_on_top"))
        self.chk_float.setText(tr("menu.floating"))
        self.chk_flip.setText(tr("menu.flip"))
        self.grp_modes.setTitle(tr("settings.group_modes"))
        self.chk_hover.setText(tr("settings.hover"))
        self.lbl_bind.setText(tr("settings.bind_label"))
        self.btn_bind.retranslate()
        self.lbl_idle.setText(tr("settings.idle"))
        self.spin_idle.setSpecialValueText(tr("menu.idle_off"))
        for unit, key in (("min", "settings.unit_minute"), ("sec", "settings.unit_second")):
            index = self.combo_idle_unit.findData(unit)
            if index >= 0:
                self.combo_idle_unit.setItemText(index, tr(key))
        self.lbl_lang.setText(tr("menu.language"))
        self.btn_help.setText(tr("settings.help"))
        self.grp_status.setTitle(tr("settings.group_status"))
        self.btn_reset.setText(tr("settings.reset"))
        self.btn_apply.setText(tr("settings.apply"))
        self.btn_close.setText(tr("help.close"))
        self._render_status()

    @staticmethod
    def _idle_display_unit(cfg: Config) -> str:
        """Đơn vị hiển thị ô thoại khi rảnh: theo cấu hình, trừ khi số giây không chia hết cho phút (vd. 90 giây)."""
        return "sec" if cfg.idle_voice_unit == "min" and cfg.idle_voice_interval % 60 else cfg.idle_voice_unit

    def load(self, cfg: Config, hover_on: bool, focus_active: bool) -> None:
        """Nạp giá trị hiện hành vào các ô (không phát tín hiệu).

        Đang có ô số sửa dở chưa bấm Áp dụng (cửa sổ đang mở) thì KHÔNG ghi đè các ô số đó - việc nạp lại có thể
        do đổi phím tắt hoặc sửa config.yaml chen vào; mốc "đã áp dụng" vẫn được cập nhật theo cấu hình.
        """
        keep_pending = self.isVisible() and self.btn_apply.isEnabled()
        self._loading = True
        try:
            if not keep_pending:
                self.spin_scale.setValue(round(cfg.scale * 100))
                self.spin_opacity.setValue(round(cfg.opacity * 100))
                self.spin_volume.setValue(cfg.audio_volume)
                self._set_idle_display(cfg.idle_voice_interval, self._idle_display_unit(cfg))
            self.chk_top.setChecked(cfg.always_on_top)
            self.chk_float.setChecked(cfg.floating)
            self.chk_flip.setChecked(cfg.flipped)
            self.chk_hover.setChecked(hover_on)
            if not self.btn_bind.is_recording():
                self.btn_bind.set_binding(cfg.hover_hotkey)
            self._update_bind_hint(cfg.hover_hotkey)
            index = self.combo_lang.findData(cfg.language)
            if index >= 0:
                self.combo_lang.setCurrentIndex(index)
            self._applied = {  # mốc "đã áp dụng" = đúng như cấu hình hiện hành
                "scale": round(cfg.scale * 100),
                "opacity": round(cfg.opacity * 100),
                "volume": cfg.audio_volume,
                "idle": (cfg.idle_voice_interval, self._idle_display_unit(cfg)),
            }
            if not keep_pending:
                self.btn_apply.setEnabled(False)
        finally:
            self._loading = False
        self.set_focus_locked(focus_active)

    def set_hover(self, on: bool) -> None:
        self._loading = True
        try:
            self.chk_hover.setChecked(on)
        finally:
            self._loading = False

    def set_focus_locked(self, locked: bool) -> None:
        """Đang Focus Mode: khóa công tắc Hover Mode (và chú thích lý do)."""
        self.chk_hover.setEnabled(not locked)
        self.chk_hover.setToolTip(tr("settings.hover_locked") if locked else "")

    def set_status(self, status: CharacterStatus) -> None:
        self._status = status
        self._render_status()

    def _render_status(self) -> None:
        s = self._status
        if not s.ship_name:
            self.lbl_points.setText(tr("settings.status_none"))
            self.lbl_tier.setText("")
            self.lbl_oath.setText("")
            self.lbl_gift.setText("")
            self.btn_reset.setEnabled(False)
            return
        self.btn_reset.setEnabled(True)
        tier = TIER_NAMES[s.tier] + (" (Oath Skin)" if s.oath_skin else "")
        self.lbl_points.setText(tr("settings.points", name=s.ship_name, points=s.points))
        self.lbl_tier.setText(tr("settings.tier", tier=tier))
        self.lbl_oath.setText(tr("settings.oath_status", status=tr(oath_status_key(s.oathed, s.oath_skin))))
        text = tr("settings.next_gift", milestone=s.next_gift)
        if s.pending:
            text += "\n" + tr("settings.gift_waiting", count=len(s.pending))
        self.lbl_gift.setText(text)

    def show_front(self) -> None:
        """Hiện (hoặc đưa lên trước nếu đang mở) - chỉ có một cửa sổ Cài đặt duy nhất."""
        if self.isMinimized():
            self.showNormal()
        else:
            self.show()
        self.raise_()
        self.activateWindow()

    def keyPressEvent(self, event) -> None:  # noqa: N802
        """Enter / Return = Áp dụng (KHÔNG đóng cửa sổ); Esc vẫn đóng như mọi hộp thoại."""
        if event.key() in (Qt.Key.Key_Return.value, Qt.Key.Key_Enter.value) and not (
            event.modifiers() & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier
                                 | Qt.KeyboardModifier.ShiftModifier | Qt.KeyboardModifier.MetaModifier)
        ):
            self.apply_settings()
            event.accept()
            return
        super().keyPressEvent(event)

    def hideEvent(self, event) -> None:  # noqa: N802
        # Mọi đường đóng (nút Đóng, X, Esc -> reject) đều ẩn cửa sổ: nếu đang chờ phím thì thôi và trả lại phím tắt
        self.btn_bind.stop_recording()
        super().hideEvent(event)

    def closeEvent(self, event) -> None:  # noqa: N802
        self.btn_bind.stop_recording()  # đóng giữa lúc đang chờ phím: trả lại phím tắt toàn cục
        super().closeEvent(event)
