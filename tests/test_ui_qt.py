"""Kiểm thử giao diện Qt (cần PySide6; tự bỏ qua nếu chưa cài). Chạy không cần màn hình:

    QT_QPA_PLATFORM=offscreen python -m tests.test_ui_qt        (Windows PowerShell: $env:QT_QPA_PLATFORM="offscreen")

Mỗi kiểm thử là một lỗi đã từng gặp (hồi quy):
- phím Enter đóng cửa sổ Cài đặt; nút Áp dụng; đổi đơn vị Phút <-> Giây của thoại khi rảnh;
- ô ghi phím để lại grab chuột / bàn phím (gốc rễ khoá chuột); chuột trái / phải không bao giờ được gán;
- bong bóng thoại gộp "\\n" thành khoảng trắng (thông báo dính liền lời thoại);
- cửa sổ nhân vật bị move() khi lơ lửng; vẽ hào quang / cánh hoa không lỗi.
"""
from __future__ import annotations

import os
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    from PySide6.QtCore import QRect, Qt
    from PySide6.QtGui import QColor, QIcon, QImage
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QPushButton, QWidget
except ImportError:  # chưa cài PySide6: bỏ qua toàn bộ
    QApplication = None


class Skip(Exception):
    pass


def _app():
    if QApplication is None:
        raise Skip("chưa cài PySide6")
    return QApplication.instance() or QApplication([])


def _dialog(visible: bool = False):
    _app()  # trước hết: thiếu PySide6 thì bỏ qua, không import module Qt của dự án
    from src.settings_dialog import SettingsDialog

    dlg = SettingsDialog(QIcon())
    if visible:
        dlg.show()
    return dlg


# ---------------------------------------------------------------------- Cài đặt: Áp dụng / Enter
def test_settings_enter_and_apply_never_close_dialog():
    from src.config import Config

    dlg = _dialog(visible=True)
    dlg.load(Config(), False, False)
    scale, volume = [], []
    dlg.scale_changed.connect(scale.append)
    dlg.volume_changed.connect(volume.append)

    assert not dlg.btn_apply.isEnabled()
    dlg.spin_scale.setValue(150)
    assert scale == [] and dlg.btn_apply.isEnabled(), "ô số chỉ chờ Áp dụng, chưa áp dụng ngay"
    QTest.keyClick(dlg.spin_scale, Qt.Key.Key_Return)  # Enter trong QSpinBox
    assert scale == [150] and dlg.isVisible() and not dlg.btn_apply.isEnabled()

    dlg.spin_volume.setValue(80)
    QTest.keyClick(dlg.spin_volume, Qt.Key.Key_Enter)  # Enter bàn phím số
    assert volume == [80] and dlg.isVisible()

    dlg.spin_volume.setValue(20)
    dlg.btn_apply.click()  # nút Áp dụng
    assert volume == [80, 20] and dlg.isVisible()

    for button in dlg.findChildren(QPushButton):  # không nút nào là nút mặc định -> Enter không "bấm" Đóng
        assert not button.isDefault() and not button.autoDefault(), button.text()
    dlg.btn_close.setFocus()
    QTest.keyClick(dlg.btn_close, Qt.Key.Key_Return)
    assert dlg.isVisible()

    QTest.keyClick(dlg, Qt.Key.Key_Escape)  # Esc vẫn đóng
    assert not dlg.isVisible()


def test_settings_load_keeps_pending_edits_while_open():
    from src.config import Config

    dlg = _dialog(visible=True)
    dlg.load(Config(), False, False)
    dlg.spin_scale.setValue(77)
    dlg.load(Config(), False, False)  # vd. đổi phím tắt / sửa config.yaml chen vào lúc đang gõ dở
    assert dlg.spin_scale.value() == 77 and dlg.btn_apply.isEnabled()
    dlg.hide()
    dlg.load(Config(), False, False)  # mở lại: nạp mới hoàn toàn
    assert dlg.spin_scale.value() == 100 and not dlg.btn_apply.isEnabled()


def test_idle_voice_unit_conversion_and_limits():
    from src.config import IDLE_VOICE_MIN, Config

    dlg = _dialog()
    emitted = []
    dlg.idle_changed.connect(lambda seconds, unit: emitted.append((seconds, unit)))
    unit_box = dlg.combo_idle_unit

    dlg.load(Config().with_(idle_voice_interval=300, idle_voice_unit="min"), False, False)
    assert (dlg.spin_idle.value(), unit_box.currentData()) == (5, "min")

    unit_box.setCurrentIndex(unit_box.findData("sec"))  # 5 phút -> 300 giây
    assert dlg.spin_idle.value() == 300 and dlg.idle_seconds() == 300 and dlg.btn_apply.isEnabled()
    unit_box.setCurrentIndex(unit_box.findData("min"))  # và ngược lại
    assert dlg.spin_idle.value() == 5 and dlg.idle_seconds() == 300

    unit_box.setCurrentIndex(unit_box.findData("sec"))
    dlg.spin_idle.setValue(3)  # dưới mức tối thiểu -> kẹp lên 10 giây (tránh thoại phát liên tục)
    assert dlg.spin_idle.value() == IDLE_VOICE_MIN
    dlg.spin_idle.setValue(0)  # 0 = tắt
    unit_box.setCurrentIndex(unit_box.findData("min"))
    assert dlg.spin_idle.value() == 0 and dlg.idle_seconds() == 0
    dlg.spin_idle.setValue(2)
    assert dlg.idle_seconds() == 120

    dlg.btn_apply.click()  # phát (tổng giây, đơn vị) để bộ điều khiển ghi cả đơn vị vào config.yaml
    assert emitted == [(120, "min")]
    unit_box.setCurrentIndex(unit_box.findData("sec"))  # chỉ đổi đơn vị, tổng giây giữ nguyên: vẫn phải lưu đơn vị mới
    dlg.btn_apply.click()
    assert emitted[-1] == (120, "sec")

    # 90 giây không chia hết cho phút: dù config ghi "min" vẫn hiện theo Giây để khỏi bị làm tròn
    dlg.load(Config().with_(idle_voice_interval=90, idle_voice_unit="min"), False, False)
    assert (dlg.spin_idle.value(), unit_box.currentData()) == (90, "sec")


# ---------------------------------------------------------------------- Ô ghi phím
def test_keybind_button_event_filter_and_no_grabs():
    dlg = _dialog(visible=True)
    btn = dlg.btn_bind
    events = []
    btn.binding_changed.connect(lambda spec: events.append(("bind", spec)))
    btn.recording_changed.connect(lambda on: events.append(("rec", on)))

    btn.click()
    assert btn.is_recording() and events == [("rec", True)]
    assert QWidget.mouseGrabber() is None and QWidget.keyboardGrabber() is None, "không dùng grabMouse / grabKeyboard"
    QTest.keyClick(btn, Qt.Key.Key_Shift)  # phím bổ trợ đứng một mình: chờ tiếp
    assert btn.is_recording()
    QTest.keyClick(btn, Qt.Key.Key_F10)
    assert not btn.is_recording() and btn.binding() == "key:F10" and btn.text() == "F10"
    assert events == [("rec", True), ("bind", "key:F10"), ("rec", False)]  # báo phím mới TRƯỚC khi báo xong ghi
    assert QWidget.mouseGrabber() is None and QWidget.keyboardGrabber() is None

    btn.click()
    QTest.keyClick(btn, Qt.Key.Key_H, Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier)
    assert btn.binding() == "key:Ctrl+Alt+H"

    events.clear()
    btn.click()
    QTest.keyClick(btn, Qt.Key.Key_Escape)  # Esc trần = huỷ, không đóng cửa sổ
    assert not btn.is_recording() and btn.binding() == "key:Ctrl+Alt+H" and dlg.isVisible()
    assert events == [("rec", True), ("rec", False)]

    btn.click()
    QTest.keyClick(btn, Qt.Key.Key_Return)  # Enter lúc đang ghi bị ô ghi phím nuốt: không đóng cửa sổ
    assert dlg.isVisible() and not btn.is_recording()


def test_keybind_button_mouse_buttons():
    dlg = _dialog(visible=True)
    btn = dlg.btn_bind
    bound = []
    btn.binding_changed.connect(bound.append)
    elsewhere = dlg.lbl_idle  # một widget khác trong cửa sổ

    for button, spec in ((Qt.MouseButton.MiddleButton, "mouse:middle"), (Qt.MouseButton.XButton1, "mouse:x1"),
                         (Qt.MouseButton.XButton2, "mouse:x2")):
        btn.click()
        QTest.mouseClick(elsewhere, button)  # bắt được dù con trỏ không nằm trên chính nút
        assert not btn.is_recording() and btn.binding() == spec and bound[-1] == spec
        assert QWidget.mouseGrabber() is None
    assert btn.text() == "Mouse 5"

    count = len(bound)
    btn.click()
    QTest.mouseClick(elsewhere, Qt.MouseButton.RightButton)  # chuột phải: bỏ qua, vẫn chờ
    assert btn.is_recording() and len(bound) == count
    QTest.mouseClick(elsewhere, Qt.MouseButton.LeftButton)  # chuột trái ra ngoài: huỷ, KHÔNG BAO GIỜ được gán
    assert not btn.is_recording() and len(bound) == count and btn.binding() == "mouse:x2"

    btn.click()
    dlg.hide()  # đóng cửa sổ giữa lúc đang chờ: tự thôi chờ và gỡ bộ lọc
    assert not btn.is_recording()


# ---------------------------------------------------------------------- Bong bóng thoại
def test_bubble_separates_notice_from_quote():
    _app()
    from src.bubble import BubbleWindow, _to_html

    assert "<br>" in _to_html("a\nb", "#000") and "&lt;x&gt;" in _to_html("<x>", "#000")
    bubble = BubbleWindow(on_top=False)
    anchor = QRect(300, 300, 100, 200)

    bubble.show_message("dòng", anchor)
    one_line = bubble._text_h
    bubble.show_message("dòng 1\ndòng 2", anchor)
    assert bubble._text_h > one_line, "\\n phải là một lần xuống dòng thật (HTML từng gộp nó thành khoảng trắng)"

    bubble.show_message("Lời thoại của nhân vật", anchor, notice="Có quà tặng cho Nagato")
    assert bubble._note_h > 0 and bubble._text_h > 0
    both = bubble.height()
    bubble.show_message("Lời thoại của nhân vật", anchor)
    assert bubble.height() < both, "thông báo nằm ở dòng riêng nên bong bóng cao hơn"
    bubble.show_message("", anchor, notice="Chỉ có thông báo")
    assert bubble._text_h == 0 and bubble._note_h > 0
    bubble.grab()  # vẽ cả hai tầng không lỗi


def test_bubble_hide_after_respects_serial():
    _app()
    from src.bubble import BubbleWindow

    bubble = BubbleWindow(on_top=False)
    anchor = QRect(300, 300, 100, 200)
    bubble.show_message("giữ", anchor, persist=True)  # persist: không tự tắt
    mine = bubble.serial
    assert not bubble._timer.isActive()
    bubble.show_message("thông báo khác", anchor, persist=True)  # một thông báo khác thay thế
    assert bubble.serial == mine + 1
    bubble.hide_after(50, mine)  # hẹn tắt của thông báo CŨ: bị bỏ qua, không tắt nhầm cái mới
    assert not bubble._timer.isActive()
    bubble.hide_after(50, bubble.serial)  # đúng thông báo hiện tại: hẹn tắt
    assert bubble._timer.isActive() and bubble._timer.remainingTime() <= 50
    bubble.hide_after(50)  # không truyền serial: luôn hẹn


# ---------------------------------------------------------------------- Cửa sổ nhân vật
def _mascot():
    _app()
    from src.overlay import MascotWindow

    image = QImage(300, 600, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(QColor(200, 120, 160, 255))
    win = MascotWindow(on_top=False)
    win.set_image(image, 1.0)
    return win


def test_floating_is_subpixel_and_never_moves_the_window():
    from src.overlay_layout import FLOAT_MAX_AMP, FLOAT_PAD

    win = _mascot()
    win.set_floating(True)
    win.show()
    pos, size = win.pos(), win.size()
    offsets = []
    for _ in range(30):
        time.sleep(0.012)
        win.grab()  # vẽ một khung hình
        offsets.append(win._float_dy)
    assert win.pos() == pos and win.size() == size, "lơ lửng không được move() / đổi cỡ cửa sổ"
    assert len({round(o, 4) for o in offsets}) > 10, "độ lệch thay đổi liên tục theo đồng hồ thực"
    assert any(abs(o - round(o)) > 0.01 for o in offsets), "toạ độ dưới-pixel (số thực), không nhảy bậc nguyên"
    assert max(abs(o) for o in offsets) <= FLOAT_MAX_AMP < FLOAT_PAD
    win.set_floating(False)
    win.grab()
    assert win._float_dy == 0.0


def test_ceremony_hold_extends_effect_until_released():
    win = _mascot()
    win.show()
    win.hold_ceremony(True)  # chưa có nghi thức: bị bỏ qua
    assert not win._fx.alive
    win.start_ceremony()
    win.hold_ceremony(True)  # giữ tới khi giọng nói hết
    for _ in range(160):  # 8 giây mô phỏng: quá CEREMONY_S nhiều nhưng hiệu ứng vẫn còn
        win._fx.step(1 / 20)
        win.grab()
    assert win._fx.alive and win._fx.holding and win._fx.items
    win.hold_ceremony(False)  # giọng nói hết: tàn êm trong < 1 s
    for _ in range(40):
        win._fx.step(1 / 20)
        win.grab()
    assert not win._fx.alive


def test_ceremony_draws_without_errors_and_ends():
    win = _mascot()
    win.show()
    win.start_ceremony()
    assert win._fx.alive and win._fx.glow is not None
    for _ in range(100):  # 5 giây mô phỏng, vẽ từng khung hình (hào quang + cánh hoa + hạt sáng + trái tim)
        win._fx.step(1 / 20)
        win.grab()
    assert not win._fx.alive
    win.set_hover_mode(True)  # đổi click-through không làm kẹt trạng thái nhấn
    assert not win.is_pressed()
    win.set_hover_mode(False)


if __name__ == "__main__":
    ran = skipped = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
            except Skip as why:
                skipped += 1
                print("SKIP", name, f"({why})")
            else:
                ran += 1
                print("OK  ", name)
    print(f"Kiểm thử giao diện Qt: {ran} đạt, {skipped} bỏ qua.")
