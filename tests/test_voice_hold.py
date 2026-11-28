"""Giữ bong bóng thoại + hiệu ứng nghi thức cho tới khi giọng nói chạy hết (``Controller.say_quote(hold=True)``).

Gọi trực tiếp các phương thức THẬT của ``Controller`` trên một đối tượng giả (không dựng cửa sổ, loa, mạng) nên chạy
nhanh và xác định. Cần PySide6 để nhập module ``controller`` (tự bỏ qua nếu chưa cài).
"""
from __future__ import annotations

import inspect
import types

try:
    from src import controller as C
    from src.models import Quote
except ImportError:  # chưa cài PySide6 (hoặc phụ thuộc khác)
    C = None


class Skip(Exception):
    pass


class _Timer:
    def __init__(self):
        self.ms, self.active, self.history = None, False, []

    def start(self, ms):
        self.ms, self.active = ms, True
        self.history.append(ms)

    def stop(self):
        self.active = False


class _Bubble:
    def __init__(self):
        self.serial, self.persist, self.msg, self.hide_ms, self.hide_calls = 0, None, None, None, []

    def show_message(self, text, anchor, persist=False, notice=""):
        self.serial += 1
        self.persist, self.msg = persist, (text, notice)

    def hide_after(self, ms, serial=None):  # cùng ngữ nghĩa với BubbleWindow.hide_after
        self.hide_calls.append((ms, serial))
        if serial is None or serial == self.serial:
            self.hide_ms = ms


class _Mascot:
    def __init__(self):
        self.holds = []

    def anchor_rect(self):
        return None

    def hold_ceremony(self, on):
        self.holds.append(on)


class _Player:
    def __init__(self):
        self.result, self.played = 5.0, []

    def stop(self):
        pass

    def play(self, path, volume, still_current=None):
        if still_current is not None and not still_current():
            return None
        self.played.append(path)
        return self.result


class _Dispatcher:
    def __init__(self):
        self.queue = []

    def submit(self, job, on_done=None, on_error=None, key=None):
        self.queue.append((job, on_done, on_error))

    def run_all(self):  # chạy việc nền ngay tại chỗ rồi gọi lại như Dispatcher thật (ở luồng giao diện)
        while self.queue:
            job, done, error = self.queue.pop(0)
            try:
                value = job()
            except Exception as exc:  # noqa: BLE001
                if error:
                    error(exc)
            else:
                if done:
                    done(value)


class _Path:
    def exists(self):
        return True

    def stat(self):
        return types.SimpleNamespace(st_size=10)


def _controller():
    if C is None:
        raise Skip("chưa cài PySide6")
    me = types.SimpleNamespace()
    me._voice_token = me._hold_token = me._hold_serial = 0
    me._last_quote = None
    me.player, me.bubble, me.mascot, me._hold_timer, me.dispatcher = _Player(), _Bubble(), _Mascot(), _Timer(), _Dispatcher()
    me.cache = types.SimpleNamespace(audio_path=lambda ship, url: _Path())
    me.cfg = types.SimpleNamespace(audio_volume=70)
    me.ship = object()
    me._get_scraper = lambda: types.SimpleNamespace(download=lambda url, path: None)
    for name in ("say", "say_quote", "_begin_voice_hold", "_on_voice_started", "_on_hold_timeout",
                 "_release_voice_hold", "_end_voice_hold"):
        setattr(me, name, types.MethodType(getattr(C.Controller, name), me))
    return me


def _quote(url="File:x.ogg", text="Lời thề"):
    kwargs = {}
    for name, param in inspect.signature(Quote).parameters.items():
        kwargs[name] = {"event": "Pledge", "text": text, "audio_url": url}.get(name, "" if param.default is inspect._empty else param.default)
    return Quote(**kwargs)


def test_hold_until_voice_ends_then_tail():
    me = _controller()
    me.say_quote(_quote(text="Lời thề"), prefix="Chúc mừng!", hold=True)
    assert me.bubble.persist is True and me.bubble.msg == ("Lời thề", "Chúc mừng!")  # giữ; thông báo và lời thoại tách riêng
    assert me.mascot.holds == [True] and me._hold_token == 1
    assert me._hold_timer.ms == int(C.VOICE_HOLD_MAX_S * 1000)  # lúc đầu mới có chốt chặn (chưa biết độ dài giọng)

    me.dispatcher.run_all()  # tải + giải mã + bắt đầu phát: giờ biết giọng dài 5.0 s
    assert me._hold_timer.history[-1] == int((5.0 + C.TAIL_S) * 1000)  # hẹn lại theo độ dài thật
    assert me.bubble.hide_calls == []  # chưa hết giọng: bong bóng vẫn ở đó

    me._on_hold_timeout()  # tới lúc giọng chạy hết
    assert me.mascot.holds == [True, False] and me._hold_token == 0
    assert me.bubble.hide_calls == [(C.HOLD_TAIL_MS, 1)] and me.bubble.hide_ms == C.HOLD_TAIL_MS


def test_hold_is_ignored_when_nothing_is_spoken():
    for url, volume in (("", 70), ("File:x.ogg", 0)):  # câu không có file giọng / đang tắt tiếng
        me = _controller()
        me.cfg.audio_volume = volume
        me.say_quote(_quote(url=url), prefix="p", hold=True)
        assert me.bubble.persist is False, "không có tiếng thì bong bóng tự tắt theo nhịp mặc định"
        assert me._hold_token == 0 and me.mascot.holds == [] and not me._hold_timer.active
        assert me.dispatcher.queue == []


def test_hold_released_when_playback_or_download_fails():
    me = _controller()
    me.player.result = None  # miniaudio thiếu / file hỏng / không mở được loa
    me.say_quote(_quote(), hold=True)
    me.dispatcher.run_all()
    assert me.mascot.holds == [True, False] and me.bubble.hide_ms == C.HOLD_FAIL_TAIL_MS and not me._hold_timer.active

    me = _controller()  # lỗi tải mạng ngay trong job
    me.cache.audio_path = lambda ship, url: types.SimpleNamespace(exists=lambda: False, stat=lambda: None)

    def fail(url, path):
        raise RuntimeError("mất mạng")

    me._get_scraper = lambda: types.SimpleNamespace(download=fail)
    me.say_quote(_quote(), hold=True)
    me.dispatcher.run_all()
    assert me.mascot.holds == [True, False] and me.bubble.hide_ms == C.HOLD_FAIL_TAIL_MS


def test_new_quote_or_notice_never_gets_hidden_by_old_hold():
    me = _controller()  # người dùng bấm nhân vật lúc đang giữ: câu mới thay thế
    me.say_quote(_quote(text="A"), hold=True)
    me.say_quote(_quote(url="File:y.ogg", text="B"), hold=False)
    assert me.mascot.holds == [True, False] and me._hold_token == 0 and not me._hold_timer.active
    assert me.bubble.persist is False and me.bubble.msg[0] == "B"
    me.dispatcher.run_all()
    assert len(me.player.played) == 1, "chỉ câu B được phát; câu A (token cũ) bị bỏ qua"
    assert me.bubble.hide_ms is None, "không được tắt bong bóng của câu mới"

    me = _controller()  # thông báo khác chen vào bong bóng đang giữ
    me.say_quote(_quote(), hold=True)
    me.dispatcher.run_all()
    me.say("Đã đổi cài đặt")
    me._on_hold_timeout()
    assert me.mascot.holds == [True, False] and me.bubble.hide_ms is None

    me = _controller()  # kết quả muộn của câu cũ không phá phiên giữ hiện tại
    me.say_quote(_quote(text="A"), hold=True)
    me.say_quote(_quote(url="File:z.ogg", text="C"), hold=True)
    me._on_voice_started(1, 3.0)
    assert me._hold_token == 2 and me._hold_timer.ms == int(C.VOICE_HOLD_MAX_S * 1000)


def test_hold_watchdog_and_very_long_voice():
    me = _controller()  # không bao giờ có kết quả (mạng treo): chốt chặn thả sau VOICE_HOLD_MAX_S
    me.say_quote(_quote(), hold=True)
    assert me._hold_timer.ms == int(C.VOICE_HOLD_MAX_S * 1000)
    me._on_hold_timeout()
    assert me.mascot.holds == [True, False] and me.bubble.hide_ms == C.HOLD_TAIL_MS

    me = _controller()  # giọng dài hơn chốt chặn: hẹn lại theo độ dài thật
    me.player.result = 45.0
    me.say_quote(_quote(), hold=True)
    me.dispatcher.run_all()
    assert me._hold_timer.ms == int((45.0 + C.TAIL_S) * 1000)


def test_voice_player_returns_duration_or_none():
    """``VoicePlayer.play`` chỉ trả về độ dài (giây) khi đã THỰC SỰ phát; mọi trường hợp khác là None."""
    from pathlib import Path

    from src.audio import TAIL_S, VoicePlayer

    player = VoicePlayer()
    missing = Path("khong-ton-tai.ogg")
    assert player.play(missing, 0) is None  # âm lượng 0: không phát
    assert player.play(missing, 50) is None  # thiếu file (hoặc thiếu miniaudio): không phát
    assert player.play(missing, 50, still_current=lambda: False) is None  # đã bị câu mới hơn thay thế
    assert 0 < TAIL_S < 1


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
    print(f"Kiểm thử giữ bong bóng theo giọng nói: {ran} đạt, {skipped} bỏ qua.")
