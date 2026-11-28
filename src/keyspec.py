"""Đọc / dựng chuỗi phím tắt: bàn phím (``"F12"``, ``"Ctrl+Alt+H"``) và nút chuột (``"Mouse 4"``).

Module thuần Python (không phụ thuộc PySide6) nên dùng được cả trong ``config.py`` (kiểm tra giá trị
trong config.yaml), ``winutil.py`` (đăng ký với Windows) lẫn ô ghi phím ở cửa sổ Cài đặt.

Quy ước:
- Bàn phím: các phần ngăn cách bằng ``+``; phần cuối là phím chính, các phần trước là phím bổ trợ
  (``Ctrl``, ``Alt``, ``Shift``, ``Win``). Không phân biệt hoa/thường.
- Phím đơn (không bổ trợ) được chấp nhận cho MỌI phím chính. Những phím gõ chữ / điều hướng đứng
  một mình (chữ, số, Space, Esc, mũi tên...) được đánh dấu ``risky``: phím tắt toàn cục sẽ chặn phím
  đó ở mọi ứng dụng khác, giao diện nên cảnh báo người dùng. F1-F24, Pause, ScrollLock thì an toàn.
- Chuột: chỉ nút giữa (``Mouse Middle``) và hai nút hông (``Mouse 4`` / ``Mouse 5``). Chuột trái /
  phải không bao giờ được gán.

Hai dạng chuỗi:
- Dạng LƯU (``Hotkey.spec`` / ``MouseBinding.spec``, ghi vào config.yaml): có tiền tố tách bạch loại
  đầu vào - ``"key:F12"``, ``"key:Ctrl+Alt+H"``, ``"mouse:middle"``, ``"mouse:x1"``, ``"mouse:x2"``.
- Dạng HIỂN THỊ (``.text``, dùng trên giao diện / thông báo): ``"F12"``, ``"Ctrl+Alt+H"``, ``"Mouse 4"``.
``parse_binding`` nhận cả hai dạng (và cả cấu hình cũ chưa có tiền tố như ``"F12"`` / ``"Mouse 4"``).
"""
from __future__ import annotations

import re
from dataclasses import dataclass

MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008

_MODIFIERS = {"ctrl": MOD_CONTROL, "alt": MOD_ALT, "shift": MOD_SHIFT, "win": MOD_WIN}
_MODIFIER_ORDER = ("ctrl", "alt", "shift", "win")  # thứ tự hiển thị chuẩn
_MODIFIER_ALIASES = {"control": "ctrl", "meta": "win", "super": "win", "windows": "win", "cmd": "win"}

_NAMED_KEYS = {
    "escape": 0x1B, "pause": 0x13, "pageup": 0x21, "pagedown": 0x22, "end": 0x23, "home": 0x24,
    "left": 0x25, "up": 0x26, "right": 0x27, "down": 0x28, "insert": 0x2D, "delete": 0x2E,
    "numlock": 0x90, "scrolllock": 0x91, "space": 0x20, "tab": 0x09, "enter": 0x0D,
}
_SAFE_BARE = {"pause", "scrolllock"}  # phím có tên mà đứng một mình cũng không cản trở việc gõ phím
_KEY_ALIASES = {
    "esc": "escape", "return": "enter", "ins": "insert", "del": "delete",
    "pgup": "pageup", "pgdn": "pagedown", "pgdown": "pagedown",
}
_DISPLAY = {"pageup": "PageUp", "pagedown": "PageDown", "numlock": "NumLock", "scrolllock": "ScrollLock"}
_VK_TO_NAME = {vk: name for name, vk in _NAMED_KEYS.items()}

KEY_PREFIX = "key:"
MOUSE_PREFIX = "mouse:"

# Nút chuột có thể gán: khoá nội bộ -> chuỗi hiển thị chuẩn (chuột trái / phải KHÔNG nằm trong danh sách)
MOUSE_BUTTONS = {"middle": "Mouse Middle", "x1": "Mouse 4", "x2": "Mouse 5"}
_MOUSE_ALIASES = {
    "mousemiddle": "middle", "middle": "middle", "middlebutton": "middle", "mmb": "middle", "mouse3": "middle",
    "mouse4": "x1", "xbutton1": "x1", "x1": "x1", "back": "x1",
    "mouse5": "x2", "xbutton2": "x2", "x2": "x2", "forward": "x2",
}


@dataclass(frozen=True)
class Hotkey:
    """Phím tắt bàn phím."""

    modifiers: int  # tổ hợp MOD_*
    vk: int  # mã phím ảo của Windows
    text: str  # dạng chuẩn để hiển thị / ghi vào config, ví dụ "Ctrl+Alt+H"
    risky: bool = False  # phím gõ chữ / điều hướng đứng một mình: sẽ bị chặn ở mọi ứng dụng

    kind = "key"

    @property
    def spec(self) -> str:
        """Dạng lưu vào config.yaml, ví dụ ``"key:Ctrl+Alt+H"``."""
        return KEY_PREFIX + self.text


@dataclass(frozen=True)
class MouseBinding:
    """Nút chuột (giữa / Mouse 4 / Mouse 5) dùng làm phím tắt toàn cục."""

    button: str  # "middle" | "x1" | "x2"
    text: str  # "Mouse Middle" | "Mouse 4" | "Mouse 5"
    # Hook chuột chỉ LẮNG NGHE, không bao giờ nuốt sự kiện: nút vẫn hoạt động bình thường ở ứng dụng khác
    # (nên không "risky" theo nghĩa bị chặn); giao diện chỉ hiện ghi chú riêng cho nút chuột.
    risky: bool = False

    kind = "mouse"

    @property
    def spec(self) -> str:
        """Dạng lưu vào config.yaml: ``"mouse:middle"`` | ``"mouse:x1"`` | ``"mouse:x2"``."""
        return MOUSE_PREFIX + self.button


Binding = Hotkey | MouseBinding


def _key_code(name: str) -> tuple[int, str, bool] | None:
    """(mã VK, tên hiển thị, có nguy cơ khi đứng một mình?) hoặc None nếu không hỗ trợ."""
    if len(name) == 1 and name.isascii() and name.isalnum():
        return ord(name.upper()), name.upper(), True
    if name.startswith("f") and name[1:].isdigit() and 1 <= int(name[1:]) <= 24:
        return 0x70 + int(name[1:]) - 1, f"F{int(name[1:])}", False
    name = _KEY_ALIASES.get(name, name)
    if name in _NAMED_KEYS:
        return _NAMED_KEYS[name], _DISPLAY.get(name, name.capitalize()), name not in _SAFE_BARE
    return None


def _strip_prefix(text: str, prefix: str) -> str:
    """Bỏ tiền tố ``key:`` / ``mouse:`` (không phân biệt hoa/thường) nếu có."""
    stripped = text.strip()
    if stripped.lower().startswith(prefix):
        return stripped[len(prefix):].strip()
    return text


def parse_hotkey(text: object) -> Hotkey | None:
    """Phân tích phím tắt BÀN PHÍM (có hoặc không có tiền tố ``key:``); None nếu không hợp lệ."""
    if not isinstance(text, str):
        return None
    text = _strip_prefix(text, KEY_PREFIX)
    parts = [p.strip().lower() for p in text.split("+")]
    if not parts or any(not p for p in parts):
        return None

    mods: set[str] = set()
    for part in parts[:-1]:
        part = _MODIFIER_ALIASES.get(part, part)
        if part not in _MODIFIERS:
            return None
        mods.add(part)

    last = _MODIFIER_ALIASES.get(parts[-1], parts[-1])
    if last in _MODIFIERS:  # chỉ có phím bổ trợ, thiếu phím chính
        return None
    key = _key_code(last)
    if key is None:
        return None
    vk, key_label, bare_is_risky = key

    ordered = [m for m in _MODIFIER_ORDER if m in mods]
    label = "+".join([m.capitalize() for m in ordered] + [key_label])
    flags = 0
    for m in ordered:
        flags |= _MODIFIERS[m]
    return Hotkey(modifiers=flags, vk=vk, text=label, risky=bare_is_risky and not ordered)


def parse_mouse(text: object) -> MouseBinding | None:
    """Phân tích nút chuột (``"mouse:x1"``, ``"Mouse 4"``...). Chuột trái / phải luôn trả về None."""
    if not isinstance(text, str):
        return None
    prefixed = text.strip().lower().startswith(MOUSE_PREFIX)
    name = re.sub(r"[\s_+-]+", "", _strip_prefix(text, MOUSE_PREFIX)).casefold()
    key = _MOUSE_ALIASES.get(name)
    if key is None and prefixed:  # "mouse:4" -> "mouse4"
        key = _MOUSE_ALIASES.get("mouse" + name)
    return MouseBinding(button=key, text=MOUSE_BUTTONS[key]) if key else None


def parse_binding(text: object) -> Binding | None:
    """Phím tắt bàn phím HOẶC nút chuột; None nếu không hợp lệ.

    Tiền tố ``key:`` / ``mouse:`` quyết định loại đầu vào; chuỗi cũ không tiền tố vẫn được nhận.
    """
    if not isinstance(text, str):
        return None
    lowered = text.strip().lower()
    if lowered.startswith(MOUSE_PREFIX):
        return parse_mouse(text)
    if lowered.startswith(KEY_PREFIX):
        return parse_hotkey(text)
    return parse_mouse(text) or parse_hotkey(text)


def binding_spec(text: object) -> str | None:
    """Dạng lưu chuẩn (``"key:F12"`` / ``"mouse:x1"``) của chuỗi hợp lệ; None nếu không hợp lệ."""
    binding = parse_binding(text)
    return binding.spec if binding else None


def format_hotkey(text: object) -> str:
    """Dạng HIỂN THỊ chuẩn (``"F12"``, ``"Mouse 4"``); không hợp lệ thì trả lại nguyên văn."""
    binding = parse_binding(text)
    return binding.text if binding else str(text)


# ---------------------------------------------------------------------- ghi phím (cửa sổ Cài đặt)
def vk_to_name(vk: int) -> str | None:
    """Mã phím ảo Windows -> tên phím chính dùng trong chuỗi phím tắt (None nếu không hỗ trợ)."""
    if 0x30 <= vk <= 0x39 or 0x41 <= vk <= 0x5A:
        return chr(vk)
    if 0x70 <= vk <= 0x87:
        return f"F{vk - 0x70 + 1}"
    name = _VK_TO_NAME.get(vk)
    return _DISPLAY.get(name, name.capitalize()) if name else None


def compose_binding(modifier_flags: int, vk: int) -> str | None:
    """Ghép phím bổ trợ (MOD_*) + mã phím ảo thành chuỗi phím tắt chuẩn; None nếu phím không hỗ trợ."""
    name = vk_to_name(vk)
    if name is None:
        return None
    mods = [m.capitalize() for m in _MODIFIER_ORDER if modifier_flags & _MODIFIERS[m]]
    hotkey = parse_hotkey("+".join(mods + [name]))
    return hotkey.text if hotkey else None


# Mã phím Qt (khi hệ điều hành không cung cấp mã phím ảo gốc) -> mã phím ảo Windows
_QT_KEY_TO_VK = {
    0x20: 0x20,  # Space
    0x01000001: 0x09, 0x01000004: 0x0D, 0x01000005: 0x0D,  # Tab, Return, Enter
    0x01000000: 0x1B,  # Escape
    0x01000006: 0x2D, 0x01000007: 0x2E,  # Insert, Delete
    0x01000008: 0x13,  # Pause
    0x01000010: 0x24, 0x01000011: 0x23,  # Home, End
    0x01000012: 0x25, 0x01000013: 0x26, 0x01000014: 0x27, 0x01000015: 0x28,  # Left Up Right Down
    0x01000016: 0x21, 0x01000017: 0x22,  # PageUp, PageDown
    0x01000025: 0x90, 0x01000026: 0x91,  # NumLock, ScrollLock
}


def qt_key_to_vk(qt_key: int) -> int | None:
    """Mã phím Qt (``QKeyEvent.key()``) -> mã phím ảo Windows; None nếu không hỗ trợ."""
    if 0x30 <= qt_key <= 0x39 or 0x41 <= qt_key <= 0x5A:  # 0-9, A-Z trùng mã ASCII
        return qt_key
    if 0x01000030 <= qt_key <= 0x01000047:  # Key_F1 .. Key_F24
        return 0x70 + (qt_key - 0x01000030)
    return _QT_KEY_TO_VK.get(qt_key)
