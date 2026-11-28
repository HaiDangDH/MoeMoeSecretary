"""Tiện ích riêng cho Windows: luôn-trên-cùng, click-through và phím tắt toàn cục.

Mọi hàm đều có đường lui cho hệ điều hành khác (khi chạy thử từ mã nguồn): dùng cờ của Qt
hoặc báo "không hỗ trợ", không bao giờ ném lỗi ra ngoài.
"""
from __future__ import annotations

import logging
import sys
from types import SimpleNamespace
from typing import Callable

from PySide6.QtCore import QAbstractNativeEventFilter, QCoreApplication, Qt, QTimer
from PySide6.QtWidgets import QWidget

from .keyspec import parse_binding

log = logging.getLogger(__name__)

_SWP_NOSIZE = 0x0001
_SWP_NOMOVE = 0x0002
_SWP_NOACTIVATE = 0x0010

_GWL_EXSTYLE = -20
_WS_EX_TRANSPARENT = 0x00000020  # chuột xuyên qua (chỉ có tác dụng với cửa sổ "layered" - Qt đã bật sẵn)

_WM_HOTKEY = 0x0312
_MOD_NOREPEAT = 0x4000  # giữ phím không bắn lặp lại
_HOTKEY_ID = 0x4D53  # id tuỳ ý trong khoảng 0x0000-0xBFFF dành cho ứng dụng
_ERROR_HOTKEY_ALREADY_REGISTERED = 1409

_WH_MOUSE_LL = 14
_HC_ACTION = 0
_WM_MBUTTONDOWN, _WM_MBUTTONUP = 0x0207, 0x0208
_WM_XBUTTONDOWN, _WM_XBUTTONUP = 0x020B, 0x020C
_LLMHF_INJECTED = 0x01  # sự kiện do phần mềm khác giả lập: không bao giờ coi là phím tắt

_api_cache: SimpleNamespace | None = None


def _api() -> SimpleNamespace:
    """Các hàm user32 cần dùng, khai báo kiểu một lần (chỉ gọi trên Windows).

    Dùng bản ``WinDLL`` riêng của module (``use_last_error``) để đọc được mã lỗi mà không
    đụng tới ``ctypes.windll.user32`` dùng chung với phần còn lại của chương trình.
    """
    global _api_cache
    if _api_cache is None:
        import ctypes
        from ctypes import wintypes

        dll = ctypes.WinDLL("user32", use_last_error=True)
        # Python 32-bit không có GetWindowLongPtrW (chỉ là macro) -> dùng GetWindowLongW
        get_long = getattr(dll, "GetWindowLongPtrW", None) or dll.GetWindowLongW
        set_long = getattr(dll, "SetWindowLongPtrW", None) or dll.SetWindowLongW
        get_long.argtypes = [wintypes.HWND, ctypes.c_int]
        get_long.restype = ctypes.c_ssize_t
        set_long.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
        set_long.restype = ctypes.c_ssize_t
        dll.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
        dll.RegisterHotKey.restype = wintypes.BOOL
        dll.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
        dll.UnregisterHotKey.restype = wintypes.BOOL
        # --- hook chuột mức thấp (WH_MOUSE_LL) cho nút giữa / Mouse 4 / Mouse 5 ---
        class MSLLHOOKSTRUCT(ctypes.Structure):
            _fields_ = [
                ("pt", wintypes.POINT), ("mouseData", wintypes.DWORD), ("flags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t),
            ]

        proc_type = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, ctypes.c_size_t, ctypes.c_ssize_t)
        dll.SetWindowsHookExW.argtypes = [ctypes.c_int, proc_type, wintypes.HINSTANCE, wintypes.DWORD]
        dll.SetWindowsHookExW.restype = ctypes.c_void_p
        dll.UnhookWindowsHookEx.argtypes = [ctypes.c_void_p]
        dll.UnhookWindowsHookEx.restype = wintypes.BOOL
        dll.CallNextHookEx.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_size_t, ctypes.c_ssize_t]
        dll.CallNextHookEx.restype = ctypes.c_ssize_t
        dll.GetCapture.argtypes = []
        dll.GetCapture.restype = ctypes.c_void_p
        dll.ReleaseCapture.argtypes = []
        dll.ReleaseCapture.restype = wintypes.BOOL
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
        kernel.GetModuleHandleW.restype = wintypes.HMODULE
        _api_cache = SimpleNamespace(
            get_long=get_long, set_long=set_long,
            register=dll.RegisterHotKey, unregister=dll.UnregisterHotKey,
            set_hook=dll.SetWindowsHookExW, unhook=dll.UnhookWindowsHookEx, call_next=dll.CallNextHookEx,
            make_proc=proc_type, hook_struct=MSLLHOOKSTRUCT, module_handle=kernel.GetModuleHandleW,
            get_capture=dll.GetCapture, release_capture=dll.ReleaseCapture,
        )
    return _api_cache


def classify_mouse_message(w_param: int, mouse_data: int) -> tuple[str, bool] | None:
    """Thông điệp chuột mức thấp -> (nút, đang nhấn xuống?) cho nút giữa / Mouse 4 / Mouse 5; khác -> None.

    Nút hông được báo trong 16 bit cao của ``mouseData`` (1 = Mouse 4, 2 = Mouse 5).
    """
    if w_param in (_WM_MBUTTONDOWN, _WM_MBUTTONUP):
        return "middle", w_param == _WM_MBUTTONDOWN
    if w_param in (_WM_XBUTTONDOWN, _WM_XBUTTONUP):
        which = (mouse_data >> 16) & 0xFFFF
        if which in (1, 2):
            return ("x1" if which == 1 else "x2"), w_param == _WM_XBUTTONDOWN
    return None


def apply_topmost(widget: QWidget, on: bool) -> None:
    """Bật/tắt "luôn hiển thị trên cùng" mà không làm cửa sổ chớp tắt.

    Trên Windows dùng SetWindowPos(HWND_TOPMOST / HWND_NOTOPMOST). Hệ điều hành khác
    (khi chạy thử từ mã nguồn) dùng cờ của Qt.
    """
    if sys.platform == "win32" and widget.isVisible():
        try:
            import ctypes
            from ctypes import wintypes

            user32 = ctypes.windll.user32
            user32.SetWindowPos.argtypes = [
                wintypes.HWND, wintypes.HWND,
                ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT,
            ]
            user32.SetWindowPos.restype = wintypes.BOOL
            insert_after = -1 if on else -2  # HWND_TOPMOST / HWND_NOTOPMOST
            ok = user32.SetWindowPos(
                wintypes.HWND(int(widget.winId())), wintypes.HWND(insert_after),
                0, 0, 0, 0, _SWP_NOMOVE | _SWP_NOSIZE | _SWP_NOACTIVATE,
            )
            if ok:
                return
        except Exception as exc:  # rơi xuống cách dùng cờ Qt
            log.debug("SetWindowPos lỗi: %s", exc)

    was_visible = widget.isVisible()
    widget.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, on)
    if was_visible:
        widget.show()


def _set_ex_style(widget: QWidget, flag: int, on: bool) -> bool:
    """Bật/tắt một cờ extended-style của cửa sổ gốc; True nếu đọc lại thấy đúng như mong muốn."""
    try:
        from ctypes import wintypes

        api = _api()
        hwnd = wintypes.HWND(int(widget.winId()))
        style = api.get_long(hwnd, _GWL_EXSTYLE)
        wanted = (style | flag) if on else (style & ~flag)
        if wanted != style:
            api.set_long(hwnd, _GWL_EXSTYLE, wanted)
        return bool(api.get_long(hwnd, _GWL_EXSTYLE) & flag) == on
    except Exception as exc:  # rơi xuống cách dùng cờ Qt
        log.debug("Đổi extended-style lỗi: %s", exc)
        return False


def release_mouse_capture(widget: QWidget) -> None:
    """Nhả "mouse capture" của Windows nếu CHÍNH cửa sổ này đang giữ (không làm gì nếu không / ngoài Windows).

    Khi người dùng đang nhấn giữ chuột trên cửa sổ mà cửa sổ lại chuyển sang click-through, capture còn sót
    sẽ tiếp tục kéo mọi thông điệp chuột về cửa sổ đó cho tới khi nhả nút. Gọi hàm này ngay sau khi đổi
    trạng thái để chuột trả về cho ứng dụng bên dưới. An toàn gọi bất cứ lúc nào, không bao giờ ném lỗi.
    """
    if sys.platform != "win32":
        return
    try:
        api = _api()
        captured = api.get_capture()
        if captured and int(captured) == int(widget.winId()):
            api.release_capture()
    except Exception as exc:  # noqa: BLE001
        log.debug("ReleaseCapture lỗi: %s", exc)


def set_click_through(widget: QWidget, on: bool) -> None:
    """Cho chuột xuyên qua cả cửa sổ xuống ứng dụng bên dưới (Hover Mode).

    Trên Windows chỉ đổi cờ ``WS_EX_TRANSPARENT`` của cửa sổ đang hiển thị: không ẩn/hiện lại
    nên không chớp, không mất vị trí hay tiêu điểm. Nơi khác (hoặc khi gọi API lỗi) dùng cờ
    ``Qt.WindowTransparentForInput``, phải ``show()`` lại để có hiệu lực.

    Gọi lại nhiều lần với cùng giá trị là an toàn (``MascotWindow.showEvent`` dùng để áp lại
    sau khi Qt tạo lại cửa sổ gốc).
    """
    native_ok = sys.platform == "win32" and widget.isVisible() and _set_ex_style(widget, _WS_EX_TRANSPARENT, on)
    # Cờ Qt chỉ dùng khi cách gốc không dùng được; khi TẮT thì luôn gỡ cờ Qt còn sót (nếu có)
    flag = Qt.WindowType.WindowTransparentForInput
    qt_wanted = on and not native_ok
    if bool(widget.windowFlags() & flag) == qt_wanted:
        return  # đã đúng: tránh show() lại -> showEvent -> gọi lại vô hạn
    was_visible = widget.isVisible()
    widget.setWindowFlag(flag, qt_wanted)
    if was_visible:
        widget.show()


class GlobalHotkey(QAbstractNativeEventFilter):
    """Phím tắt TOÀN CỤC (nhấn ở bất kỳ ứng dụng nào): phím bàn phím hoặc nút chuột giữa / Mouse 4 / 5.

    * Bàn phím: ``RegisterHotKey`` theo luồng giao diện (hWnd = NULL); Windows gửi ``WM_HOTKEY`` vào
      hàng đợi thông điệp, bộ lọc sự kiện gốc của Qt bắt được rồi gọi ``callback`` trên luồng giao diện
      (hoãn bằng ``QTimer.singleShot(0)`` để không xử lý nặng bên trong bộ lọc).
    * Chuột: hook ``WH_MOUSE_LL`` cài ở luồng giao diện (vòng lặp thông điệp của Qt chính là nơi nó chạy).
      Hook chỉ LẮNG NGHE: hàm gọi lại LUÔN trả về kết quả của ``CallNextHookEx`` và không bao giờ trả 1,
      nên không sự kiện chuột nào bị nuốt. (Bản cũ nuốt cả nhấn lẫn nhả của nút được gán; vì hook được cài
      ngay giữa lúc người dùng bấm nút để gán - lần NHẤN đã tới Qt, lần NHẢ lại bị nuốt - nút bị coi là còn
      đang giữ, "mouse capture" của Windows / Qt có thể kẹt lại và chuột như bị khoá toàn hệ thống.)
      Sự kiện do phần mềm khác giả lập thì bỏ qua. Chỉ nút giữa / Mouse 4 / Mouse 5 được lắng nghe,
      chuột trái / phải không bao giờ.

    Chỉ MỘT bộ lắng nghe tồn tại tại một thời điểm: :meth:`register` luôn gỡ sạch cái cũ (UnregisterHotKey /
    UnhookWindowsHookEx) trước khi đăng ký cái mới, nên các hook không bao giờ chồng chéo.
    Luôn gọi :meth:`unregister` khi thoát; hàm này idempotent nên gọi nhiều lần cũng được.
    """

    def __init__(self, callback: Callable[[], None]) -> None:
        super().__init__()
        self._callback = callback
        self._mode: str | None = None  # None | "key" | "mouse"
        self._installed = False
        self._hook = None  # handle của hook chuột
        self._hook_proc = None  # giữ tham chiếu: nếu bị GC thì Windows gọi vào bộ nhớ đã giải phóng
        self._mouse_button: str | None = None

    @staticmethod
    def supported() -> bool:
        return sys.platform == "win32"

    @property
    def registered(self) -> bool:
        return self._mode is not None

    def register(self, spec: str) -> bool:
        """Đăng ký ``spec`` (``"key:F12"``, ``"key:Ctrl+Alt+H"``, ``"mouse:x1"``... cả dạng cũ ``"F12"``), thay cái cũ.

        Trả về False nếu lỗi (khi đó KHÔNG còn phím nào đang đăng ký; người gọi tự khôi phục phím cũ).
        """
        self.unregister()
        binding = parse_binding(spec)
        app = QCoreApplication.instance()
        if binding is None or app is None or not self.supported():
            return False
        if binding.kind == "mouse":
            if not self._register_mouse(binding):
                return False
            self._mode = "mouse"
            return True
        if not self._register_key(binding):
            return False
        self._mode = "key"
        app.installNativeEventFilter(self)
        self._installed = True
        return True

    # -- bàn phím --------------------------------------------------------
    def _register_key(self, hotkey) -> bool:
        try:
            import ctypes

            if not _api().register(None, _HOTKEY_ID, hotkey.modifiers | _MOD_NOREPEAT, hotkey.vk):
                code = ctypes.get_last_error()
                if code == _ERROR_HOTKEY_ALREADY_REGISTERED:
                    log.warning("Phím tắt %s đã bị ứng dụng khác chiếm", hotkey.text)
                else:
                    log.warning("RegisterHotKey(%s) lỗi, mã %s", hotkey.text, code)
                return False
        except Exception:  # noqa: BLE001
            log.warning("Không đăng ký được phím tắt %s", hotkey.text, exc_info=True)
            return False
        return True

    def nativeEventFilter(self, event_type, message):  # noqa: N802
        # Chạy cho MỌI thông điệp gốc của Qt: thoát sớm, tuyệt đối không ném lỗi.
        if self._mode != "key":
            return False, 0
        try:
            if bytes(event_type) == b"windows_generic_MSG":
                from ctypes import wintypes

                msg = wintypes.MSG.from_address(int(message))
                if msg.message == _WM_HOTKEY and msg.wParam == _HOTKEY_ID:
                    QTimer.singleShot(0, self._callback)
                    return True, 0
        except Exception as exc:  # noqa: BLE001
            log.debug("Lỗi khi đọc thông điệp phím tắt: %s", exc)
        return False, 0

    # -- chuột -----------------------------------------------------------
    def _register_mouse(self, binding) -> bool:
        try:
            import ctypes

            api = _api()
            self._mouse_button = binding.button
            self._hook_proc = api.make_proc(self._on_mouse)
            handle = api.set_hook(_WH_MOUSE_LL, self._hook_proc, api.module_handle(None), 0)
            if not handle:
                log.warning("SetWindowsHookEx(%s) lỗi, mã %s", binding.text, ctypes.get_last_error())
                self._hook_proc = self._mouse_button = None
                return False
            self._hook = handle
            return True
        except Exception:  # noqa: BLE001
            log.warning("Không cài được hook chuột %s", binding.text, exc_info=True)
            self._hook_proc = self._mouse_button = None
            return False

    def _on_mouse(self, n_code, w_param, l_param):
        """Hàm gọi lại của hook chuột: phải NHANH, không bao giờ ném lỗi và KHÔNG BAO GIỜ nuốt sự kiện.

        Mọi nhánh đều kết thúc bằng ``return CallNextHookEx(...)``; tuyệt đối không ``return 1`` (nuốt click).
        """
        api = _api()
        try:
            if n_code == _HC_ACTION and self._mouse_button is not None:
                data = api.hook_struct.from_address(l_param)
                event = classify_mouse_message(w_param, data.mouseData)
                # chỉ kích hoạt khi NHẤN xuống nút đã gán; lần nhả và mọi nút khác đi qua như bình thường
                if (event is not None and event[0] == self._mouse_button and event[1]
                        and not data.flags & _LLMHF_INJECTED):
                    QTimer.singleShot(0, self._callback)  # hoãn: không xử lý nặng bên trong hook
        except Exception as exc:  # noqa: BLE001
            log.debug("Lỗi trong hook chuột: %s", exc)
        return api.call_next(self._hook, n_code, w_param, l_param)

    # -- chung -----------------------------------------------------------
    def unregister(self) -> None:
        """Hủy đăng ký / gỡ hook và bộ lọc (idempotent)."""
        mode, self._mode = self._mode, None
        if mode == "key":
            try:
                _api().unregister(None, _HOTKEY_ID)
            except Exception as exc:  # noqa: BLE001
                log.debug("UnregisterHotKey lỗi: %s", exc)
        self._mouse_button = None  # ngừng kích hoạt NGAY, kể cả khi còn thông điệp hook đang chờ xử lý
        if self._hook is not None:
            hook, self._hook = self._hook, None
            try:
                _api().unhook(hook)
            except Exception as exc:  # noqa: BLE001
                log.debug("UnhookWindowsHookEx lỗi: %s", exc)
        self._hook_proc = None  # chỉ thả tham chiếu SAU khi đã gỡ hook (tránh Windows gọi vào bộ nhớ đã giải phóng)
        if self._installed:
            self._installed = False
            app = QCoreApplication.instance()
            if app is not None:
                app.removeNativeEventFilter(self)
