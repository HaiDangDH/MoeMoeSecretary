"""Bộ điều khiển: nối giao diện, bộ thu thập, cache, âm thanh và cấu hình."""
from __future__ import annotations

import logging
import random
import threading
import time
from pathlib import Path
from typing import Iterable

from PySide6.QtCore import QFileSystemWatcher, QObject, Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QImage
from PySide6.QtWidgets import QApplication, QInputDialog, QMessageBox

from . import config as cfgmod
from . import locales, paths
from .affinity import (
    LOVE,
    LOVE_POINTS,
    TIER_VOICES,
    CharacterStatus,
    build_status,
    effective_tier,
    gift_milestone,
    milestone_reached,
    milestone_text,
)
from .audio import TAIL_S, VoicePlayer
from .bubble import BubbleWindow
from .cache import PreloadResult, ShipCache, process_image
from .config import Config
from .errors import AccessBlocked, NetworkError, NoImageError, ScraperError, ShipNotFound
from .focus_dialog import FocusModeDialog
from .help_dialog import HelpDialog
from .icons import make_icon, make_image
from .locales import tr
from .keyspec import format_hotkey, parse_binding
from .models import (
    SCHEMA_VERSION,
    VOICE_COMMISSION,
    VOICE_DETAILS,
    VOICE_MAIL,
    VOICE_PLEDGE,
    VOICE_PRESENT,
    VOICE_RETURN_MISSION,
    VOICE_SPECIAL_TOUCH,
    VOICE_START_MISSION,
    VOICE_TASK,
    VOICE_TOUCH,
    Quote,
    ShipData,
    Skin,
    is_oath_skin,
    is_post_oath_event,
    norm,
    voice_matches,
)
from .skinmatch import is_default, match_skins, quote_groups, skin_labels
from .overlay import MascotWindow
from .settings_dialog import SettingsDialog
from .timeutil import format_hms, remaining_seconds
from .tray_menu import AppMenu
from .winutil import GlobalHotkey, apply_topmost
from .workers import Dispatcher

log = logging.getLogger(__name__)

BASE_HEIGHT = 600  # chiều cao (px) của nhân vật khi scale = 1.0
# Đa nhấp chuột: sau MỖI lần nhấp chờ thêm CLICK_DEBOUNCE_MS; có nhấp tiếp thì cộng dồn, hết hạn thì chốt
# số lần (1-5). Đủ MAX_CLICKS thì chốt NGAY không chờ.
CLICK_DEBOUNCE_MS = 350
MAX_CLICKS = 5
CLICK_GAP_S = CLICK_DEBOUNCE_MS / 1000  # để hiển thị trong Trợ giúp
_CLICK_VOICES = {2: VOICE_DETAILS, 3: VOICE_TOUCH, 4: VOICE_SPECIAL_TOUCH}  # 1 = ngẫu nhiên, 5 = bậc Affinity
SAVE_DEBOUNCE_MS = 1500  # gộp các lần ghi config.yaml do tăng điểm tương tác liên tục
_IDLE_CYCLE = (VOICE_TASK, VOICE_MAIL, VOICE_COMMISSION)  # thoại tự động khi rảnh, luân phiên theo vòng
# Giữ bong bóng (và hiệu ứng nghi thức) cho tới khi giọng nói chạy hết (xem say_quote(hold=True))
VOICE_HOLD_MAX_S = 30.0  # chốt chặn: chờ tải + phát giọng nói quá lâu (mạng treo...) thì thôi giữ
HOLD_TAIL_MS = 1000  # bong bóng còn lại thêm chừng này sau khi giọng nói hết (khớp phần hạt tàn êm của hiệu ứng)
HOLD_FAIL_TAIL_MS = 2500  # không phát được tiếng (lỗi tải / giải mã / loa): chừa thời gian đọc chữ
SKIN_VOICE_DELAY_MS = 1100  # chờ thông báo "Đã đổi sang trang phục..." đọc xong rồi mới phát thoại riêng

_EVENT_PATTERNS = {
    "touch": ("secretary (idle)", "secretary (touch)", "details"),
    "greeting": ("login", "self introduction", "acquisition"),
    # Khi đổi trang phục: ưu tiên câu giới thiệu bộ đồ ("Acquisition"/"Ship Description")
    "skin": ("acquisition", "login", "self introduction", "ship description"),
}
_PRIORITY_KINDS = ("greeting", "skin")  # chọn theo thứ tự ưu tiên thay vì gộp tất cả


def _matches(event: str, pattern: str) -> bool:
    return event.strip().lower().startswith(pattern)


class Controller(QObject):
    def __init__(self, app: QApplication) -> None:
        super().__init__()
        self._app = app
        self.cfg: Config = cfgmod.load(paths.config_path())
        locales.set_language(self.cfg.language)

        self.cache = ShipCache(paths.cache_dir())
        self.player = VoicePlayer()
        self.dispatcher = Dispatcher(max_threads=2, parent=self)
        # Luồng riêng cho việc tải trước giọng nói: tải cả bộ thoại có thể kéo dài, không được chiếm
        # chỗ của việc tải ảnh nhân vật / trang phục ở hàng đợi chính.
        self.voice_dispatcher = Dispatcher(max_threads=1, parent=self)
        self._scraper = None
        self._scraper_lock = threading.Lock()

        # Trạng thái
        self.ship: ShipData | None = None
        self.skin_index = 0
        self._target_idx = 0
        self._skin_path: Path | None = None
        self._skin_groups: list[str | None] = []  # nhóm câu thoại riêng của từng trang phục
        self._skin_labels: list[str] = []  # tên hiển thị (ưu tiên tên chính thức từ mục thoại)
        self._skin_voice_token = 0
        self._hold_token = 0  # token của câu thoại đang được giữ bong bóng / hiệu ứng (0 = không giữ)
        self._hold_serial = 0  # bubble.serial của thông báo đang được giữ
        self._ship_gen = 0
        self._skin_req = 0
        self._voice_token = 0
        self._click_count = 0  # số lần nhấp đang gom (chờ hết CLICK_DEBOUNCE_MS để chốt)
        self._idle_idx = 0  # đang tới lượt mục nào trong _IDLE_CYCLE
        self._closing = threading.Event()  # báo cho các luồng nền biết ứng dụng đang thoát
        self._wanted_voices: frozenset[tuple[str, str]] = frozenset()  # (wiki_title, nhóm) cần tải trước
        self._help: HelpDialog | None = None
        self._settings: SettingsDialog | None = None
        self._focus_dialog: FocusModeDialog | None = None
        # Focus Mode
        self.is_focus_mode = False
        self.focus_remaining_seconds = 0
        self._focus_total = 0
        self._focus_deadline = 0.0  # mốc kết thúc theo đồng hồ đơn điệu
        self._last_quote: Quote | None = None
        self._dialog_open = False
        self._quitting = False
        self._hover = False  # Hover Mode chỉ sống trong phiên chạy: mỗi lần mở luôn bắt đầu ở trạng thái TẮT

        # Giao diện
        self.icon = make_icon(64)
        self.mascot = MascotWindow(on_top=self.cfg.always_on_top)
        self.mascot.set_opacity(self.cfg.opacity)
        self.bubble = BubbleWindow(on_top=self.cfg.always_on_top)
        self.menu = AppMenu(self.icon)
        self.mascot.setWindowIcon(self.icon)

        self.mascot.clicked.connect(self.on_click)
        self.mascot.long_pressed.connect(self.on_long_press)
        self.mascot.gift_clicked.connect(self.on_gift_clicked)
        self.mascot.ring_dropped.connect(self.on_ring_dropped)
        self.mascot.interacted.connect(self._reset_idle)
        self.mascot.context_requested.connect(self.menu.popup)
        self.mascot.context_requested.connect(lambda _pos: self._reset_idle())
        self.mascot.moved.connect(self._follow_bubble)
        self.mascot.action_requested.connect(self._on_action)
        self.mascot.quit_requested.connect(self.quit)

        # Phím tắt toàn cục: luôn được hủy khi thoát (xem quit() và aboutToQuit)
        self.hotkey = GlobalHotkey(self._on_hotkey)
        app.aboutToQuit.connect(self.hotkey.unregister)

        self.menu.choose_ship.connect(self.choose_ship_dialog)
        self.menu.next_skin.connect(lambda: self.change_skin(+1))
        self.menu.prev_skin.connect(lambda: self.change_skin(-1))
        self.menu.focus_requested.connect(self.show_focus_dialog)
        self.menu.focus_cancel_requested.connect(self.cancel_focus)
        self.menu.settings_requested.connect(self.show_settings)
        self.menu.open_data.connect(self.open_data_folder)
        self.menu.quit_requested.connect(self.quit)
        self.menu.tray_clicked.connect(self._bring_to_front)

        # Theo dõi config.yaml: lưu file là áp dụng ngay (hướng sự kiện, không polling)
        self._watcher = QFileSystemWatcher(self)
        self._reload_timer = QTimer(self)
        self._reload_timer.setSingleShot(True)
        self._reload_timer.setInterval(300)
        self._reload_timer.timeout.connect(self._reload_config)
        # Đếm thời gian không tương tác -> thoại tự động (xem _on_idle)
        self._idle_timer = QTimer(self)
        self._idle_timer.setSingleShot(True)
        self._idle_timer.timeout.connect(self._on_idle)
        # Giữ bong bóng + hiệu ứng tới khi giọng nói hết: hẹn giờ kết thúc (chốt chặn, rồi tính lại theo độ dài giọng)
        self._hold_timer = QTimer(self)
        self._hold_timer.setSingleShot(True)
        self._hold_timer.timeout.connect(self._on_hold_timeout)
        # Gom nhiều lần nhấp thành một cú nhấp 1-5 lần
        self._click_timer = QTimer(self)
        self._click_timer.setSingleShot(True)
        self._click_timer.setInterval(CLICK_DEBOUNCE_MS)
        self._click_timer.timeout.connect(self._resolve_clicks)
        # Gộp các lần ghi config.yaml khi điểm tương tác tăng liên tục
        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(SAVE_DEBOUNCE_MS)
        self._save_timer.timeout.connect(self._write_config)
        # Nhịp 1 giây của Focus Mode (số giây còn lại tính từ đồng hồ đơn điệu, không cộng dồn)
        self._focus_timer = QTimer(self)
        self._focus_timer.setInterval(1000)
        self._focus_timer.timeout.connect(self._focus_tick)

        self._watcher.fileChanged.connect(lambda _p: self._reload_timer.start())
        self._watcher.directoryChanged.connect(lambda _p: self._reload_timer.start())
        self._watch_config()

    # ================================================================ khởi động
    def start(self) -> None:
        self.mascot.set_image(make_image(180), 1.0)  # hình tạm trong lúc tải
        self.mascot.place_default()
        self.mascot.show()
        apply_topmost(self.mascot, self.cfg.always_on_top)
        self.mascot.set_floating(self.cfg.floating)
        self.menu.retranslate()
        self._register_hotkey()
        # Mở lại đúng nhân vật + trang phục đã lưu lần trước
        self.request_ship(self.cfg.ship_name, self.cfg.skin_name)
        self._reset_idle()

    def quit(self) -> None:
        if self._quitting:
            return
        self._quitting = True
        self._closing.set()  # các luồng nền (tải trước giọng nói...) tự dừng ở bước kế tiếp
        # Dừng MỌI timer trước khi đóng cửa sổ: không để timer nào bắn khi giao diện đang bị phá
        self._idle_timer.stop()
        self._reload_timer.stop()
        self._click_timer.stop()
        self._focus_timer.stop()
        self.mascot.shutdown()
        for name in ("_help", "_settings", "_focus_dialog"):
            dialog = getattr(self, name)
            if dialog is not None:
                dialog.close()
                dialog.deleteLater()
                setattr(self, name, None)
        self.hotkey.unregister()  # trả lại phím tắt / gỡ hook chuột
        self._persist_skin()
        if self._save_timer.isActive():  # còn điểm tương tác chưa ghi: ghi ngay, đừng để mất
            self._save_timer.stop()
            self._write_config()
        self.player.shutdown()
        self.menu.hide_tray()
        self.bubble.hide_message()  # dừng cả timer tự ẩn của bong bóng, không chỉ ẩn cửa sổ
        self.mascot.hide()
        self.voice_dispatcher.shutdown(1200)  # bỏ hàng đợi tải giọng nói, chờ file đang tải dở
        self.dispatcher.wait_done(800)
        if self._scraper is not None:
            try:
                self._scraper.close()
            except Exception:  # noqa: BLE001
                pass
        self._app.quit()

    # ================================================================ tiện ích
    def say(self, text: str, persist: bool = False, notice: str = "") -> None:
        """Hiện bong bóng: ``text`` = lời thoại nhân vật; ``notice`` = thông báo hệ thống (dòng riêng ở TRÊN)."""
        self.bubble.show_message(text, self.mascot.anchor_rect(), persist=persist, notice=notice)

    def say_notice(self, notice: str, persist: bool = False) -> None:
        """Chỉ có thông báo hệ thống (không kèm lời thoại): hiện theo kiểu thông báo - nhỏ, nghiêng, màu nhấn."""
        self.say("", persist=persist, notice=notice)

    def _follow_bubble(self) -> None:
        if self.bubble.isVisible():
            self.bubble.reposition(self.mascot.anchor_rect())

    def _bring_to_front(self) -> None:
        self.mascot.show()
        self.mascot.raise_()
        self.mascot.activateWindow()

    def _get_scraper(self):
        with self._scraper_lock:
            if self._scraper is None:
                from .scraper import AzurLaneScraper  # nhập muộn: giảm RAM lúc khởi động

                self._scraper = AzurLaneScraper()
            return self._scraper

    def _update(self, **changes) -> None:
        """Cập nhật cấu hình và ghi NGAY config.yaml (kèm mọi thay đổi đang chờ ghi)."""
        self.cfg = self.cfg.with_(**changes)
        self._save_timer.stop()
        self._write_config()
        self._reset_idle()  # đổi cài đặt cũng là một tương tác; đồng thời áp dụng khoảng rảnh mới

    def _update_deferred(self, **changes) -> None:
        """Cập nhật cấu hình trong bộ nhớ và hẹn ghi file sau SAVE_DEBOUNCE_MS (gộp nhiều lần thay đổi).

        Dùng cho điểm tương tác / hộp quà vốn thay đổi sau MỌI cú nhấp: ghi file mỗi lần vừa tốn vừa đánh
        thức bộ theo dõi config. Thoát ứng dụng luôn ghi nốt phần chưa ghi (xem ``quit``).
        """
        self.cfg = self.cfg.with_(**changes)
        self._save_timer.start()

    def _write_config(self) -> None:
        try:
            cfgmod.save(paths.config_path(), self.cfg)
        except OSError as exc:
            log.warning("Không ghi được config.yaml: %s", exc)

    # ================================================================ tải nhân vật
    def request_ship(self, name: str, skin_name: str = "") -> None:
        """Tải nhân vật ``name`` rồi mặc trang phục ``skin_name`` ("" / không tìm thấy = mặc định)."""
        name = name.strip()
        if not name:
            return
        self._reset_idle()
        self._ship_gen += 1
        gen = self._ship_gen
        self.say(tr("status.loading_ship", name=name), persist=True)
        self.dispatcher.submit(
            lambda: self._job_load_ship(name, skin_name),
            on_done=lambda res: self._on_ship_loaded(gen, res),
            on_error=lambda exc: self._on_ship_error(gen, exc),
        )

    def _job_load_ship(self, name: str, skin_name: str = "") -> tuple[ShipData, int, Path]:  # luồng nền
        ship = self.cache.find(name)
        if ship is not None and ship.skins and ship.version < SCHEMA_VERSION:
            # Cache cũ chưa có tên phụ của trang phục: tải lại dữ liệu (ảnh đã cache vẫn dùng được)
            try:
                fresh = self._get_scraper().fetch_ship(name)
                if fresh.skins:
                    self.cache.store(name, fresh)
                    ship = fresh
            except ScraperError as exc:
                log.info("Không làm mới được cache cũ của %s, dùng bản cũ: %r", name, exc)
        if ship is None or not ship.skins:
            ship = self._get_scraper().fetch_ship(name)
            if not ship.skins:
                raise NoImageError(ship.name)
            self.cache.store(name, ship)

        idx = self._find_skin(ship, skin_name)
        if idx is None:
            idx = 0
        try:
            return ship, idx, self._ensure_skin_file(ship, ship.skins[idx])
        except ScraperError as exc:
            if idx == 0:
                raise
            # Ảnh của trang phục đã lưu không tải được (mất mạng, cache bị xoá...): về mặc định
            log.info("Không nạp được trang phục %r, dùng trang phục đầu tiên: %r", skin_name, exc)
            return ship, 0, self._ensure_skin_file(ship, ship.skins[0])

    @staticmethod
    def _find_skin(ship: ShipData, skin_name: str) -> int | None:
        """Vị trí trang phục theo tên (so khớp chuẩn hoá; ưu tiên tên chính, sau đó tên phụ)."""
        target = norm(skin_name)
        if not target:
            return None
        for i, skin in enumerate(ship.skins):
            if norm(skin.name) == target:
                return i
        for i, skin in enumerate(ship.skins):
            if target in {norm(a) for a in skin.aliases}:
                return i
        return None

    def _ensure_skin_file(self, ship: ShipData, skin: Skin) -> Path:  # luồng nền
        """Đảm bảo ảnh đã thu nhỏ có trong cache (tải về + xử lý nếu chưa có)."""
        dest = self.cache.skin_path(ship, skin)
        if dest.exists():
            return dest
        raw = self.cache.raw_path(ship, skin)
        self._get_scraper().download(skin.image_url, raw)
        try:
            process_image(raw, dest)
        finally:
            raw.unlink(missing_ok=True)
        return dest

    def _on_ship_loaded(self, gen: int, result) -> None:
        if gen != self._ship_gen:
            return  # đã có yêu cầu mới hơn
        ship, idx, path = result
        self.ship = ship
        self.skin_index = self._target_idx = idx
        self._last_quote = None
        self._idle_idx = 0  # đổi nhân vật: vòng thoại khi rảnh bắt đầu lại từ Task
        self._click_timer.stop()  # các nhấp đang gom thuộc về nhân vật cũ
        self._click_count = 0
        self._skin_groups = match_skins(ship.skins, quote_groups(ship.quotes))
        self._skin_labels = skin_labels(ship.skins, self._skin_groups)
        for skin, label, group in zip(ship.skins, self._skin_labels, self._skin_groups):
            log.info("Trang phục %r (%s) -> thoại riêng: %r", skin.name, label, group)
        self._display(path)
        self.menu.set_tooltip(ship.name)
        # Ghi lại tên chuẩn của tàu và trang phục thật sự đang hiển thị (một lần ghi file)
        changes: dict[str, str] = {}
        if self.cfg.ship_name != ship.name:
            changes["ship_name"] = ship.name
        if self.cfg.skin_name != ship.skins[idx].name:
            changes["skin_name"] = ship.skins[idx].name
        if changes:
            self._update(**changes)
        self._reset_idle()
        self._ensure_voices()  # tải nền toàn bộ giọng của trang phục này + trang phục mặc định (nếu chưa)
        self._sync_icons()  # hộp quà đang chờ mở của nhân vật này (nếu có)
        self._refresh_settings()

        greeting = self._pick_quote("greeting")
        if greeting:
            self.say_quote(greeting)
        else:
            self.say(tr("status.ship_ready", name=ship.name))

    def _on_ship_error(self, gen: int, exc: Exception) -> None:
        if gen != self._ship_gen:
            return
        if isinstance(exc, ShipNotFound):
            self.say(tr("status.ship_not_found"))
        elif isinstance(exc, AccessBlocked):
            self.say(tr("status.access_blocked"))
        elif isinstance(exc, NetworkError):
            self.say(tr("status.network_error"))
        elif isinstance(exc, NoImageError):
            self.say(tr("status.no_image", name=str(exc)))
        else:
            log.error("Lỗi khi tải nhân vật: %r", exc)
            self.say(tr("status.network_error"))

    # ================================================================ hiển thị ảnh
    def _display(self, path: Path) -> None:
        """Nạp MỘT ảnh (trang phục đang xem) lên cửa sổ; ảnh cũ bị giải phóng."""
        image = QImage(str(path))
        if image.isNull():
            self.say(tr("status.no_image", name=self.ship.name if self.ship else ""))
            return
        self._skin_path = path
        dpr = self.mascot.devicePixelRatioF()
        target_h = max(32, round(BASE_HEIGHT * self.cfg.scale * dpr))
        if image.height() != target_h:
            image = image.scaledToHeight(target_h, Qt.TransformationMode.SmoothTransformation)
        if self.cfg.flipped:
            image = image.mirrored(True, False)
        self.mascot.set_image(image, dpr)

    # ================================================================ trang phục
    def _skin_label(self, idx: int) -> str:
        if 0 <= idx < len(self._skin_labels):
            return self._skin_labels[idx]
        return self.ship.skins[idx].name if self.ship else ""

    def change_skin(self, delta: int) -> None:
        ship = self.ship
        if ship is None:
            return
        count = len(ship.skins)
        if count < 2:
            self.say(tr("status.single_skin"))
            return
        self._show_skin((self._target_idx + delta) % count)

    def _show_skin(self, idx: int) -> None:
        """Chuyển tới trang phục ``idx``: dùng ảnh cache nếu có, không thì tải nền rồi mới đổi."""
        ship = self.ship
        if ship is None or not 0 <= idx < len(ship.skins):
            return
        self._reset_idle()
        self._target_idx = idx
        skin = ship.skins[idx]

        cached = self.cache.skin_path(ship, skin)
        if cached.exists():
            self._apply_skin(idx, cached)
            return

        self._skin_req += 1
        req, gen = self._skin_req, self._ship_gen
        self.say(tr("status.loading_skin", name=self._skin_label(idx)), persist=True)
        self.dispatcher.submit(
            lambda: self._ensure_skin_file(ship, skin),
            on_done=lambda path: self._on_skin_ready(gen, req, idx, path),
            on_error=lambda exc: self._on_skin_error(gen, req, exc),
        )

    def _on_skin_ready(self, gen: int, req: int, idx: int, path: Path) -> None:
        if gen != self._ship_gen or req != self._skin_req:
            return
        self._apply_skin(idx, path)

    def _on_skin_error(self, gen: int, req: int, exc: Exception) -> None:
        if gen != self._ship_gen or req != self._skin_req:
            return
        self._target_idx = self.skin_index
        if isinstance(exc, AccessBlocked):
            self.say(tr("status.access_blocked"))
        elif isinstance(exc, NetworkError):
            self.say(tr("status.network_error"))
        else:
            self.say(tr("status.no_image", name=""))

    def _apply_skin(self, idx: int, path: Path) -> None:
        if self.ship is None:
            return
        self.skin_index = self._target_idx = idx
        self._display(path)
        self._persist_skin()
        self._ensure_voices()  # lần đầu vào trang phục này -> tải nền cả bộ thoại; từng tải rồi -> bỏ qua
        self._sync_icons()  # sang Oath Skin: ẩn nhẫn; về trang phục thường (chưa trao): nhẫn hiện lại
        self._refresh_settings()  # trang phục cưới <-> thường làm đổi bậc Affinity hiển thị
        self.say(tr("status.skin_changed", name=self._skin_label(idx)))
        if self.cfg.skin_voice:
            # Đổi trang phục liên tiếp: chỉ trang phục cuối cùng được phát thoại (token chống thoại cũ)
            self._skin_voice_token += 1
            token = self._skin_voice_token
            QTimer.singleShot(SKIN_VOICE_DELAY_MS, lambda: self._speak_for_skin(token))

    def _persist_skin(self) -> None:
        """Ghi tên trang phục đang mặc vào config.yaml (bỏ qua nếu không đổi)."""
        ship = self.ship
        if ship is None or not 0 <= self.skin_index < len(ship.skins):
            return
        if norm(self.cfg.ship_name) != norm(ship.name):
            return  # config đang trỏ sang tàu khác (đang tải): không ghi nhầm trang phục của tàu cũ
        name = ship.skins[self.skin_index].name
        if name != self.cfg.skin_name:
            self._update(skin_name=name)

    def _speak_for_skin(self, token: int) -> None:
        if self._quitting or token != self._skin_voice_token or self.ship is None:
            return
        quote = self._pick_quote("skin")
        if quote is not None:
            self.say_quote(quote)

    # ================================================================ câu thoại
    # ================================================================ nhấp chuột & điểm tương tác
    def on_click(self) -> None:
        """Một lần nhấp chuột trái hợp lệ (không phải kéo / nhấn giữ / hộp quà).

        Không phát thoại ngay: mỗi lần nhấp chỉ cộng vào bộ đếm và (re)start timer ``CLICK_DEBOUNCE_MS``.
        Hết hạn mà không có nhấp tiếp -> chốt đó là cú nhấp 1 / 2 / 3 / 4 lần (``_resolve_clicks``); đủ
        ``MAX_CLICKS`` lần thì chốt luôn để lần nhấp thứ 5 phản hồi tức thì.
        """
        self._reset_idle()
        if self.ship is None:
            return
        self._click_count += 1
        if self._click_count >= MAX_CLICKS:
            self._resolve_clicks()
        else:
            self._click_timer.start()  # restart: kéo dài thời gian chờ nhấp kế tiếp

    def _resolve_clicks(self) -> None:
        """Chốt số lần nhấp liên tiếp (1-5): +1 điểm tương tác rồi phát thoại tương ứng."""
        self._click_timer.stop()
        count, self._click_count = self._click_count, 0
        if count <= 0 or self.ship is None or self._quitting:
            return
        points, prefix = self._register_interaction()  # +1 điểm cho CẢ cú nhấp (không phải +N)
        if count >= MAX_CLICKS:
            names = TIER_VOICES[effective_tier(points, self._is_oath_skin())]  # bậc Affinity theo điểm / Oath Skin
        else:
            names = _CLICK_VOICES.get(count)  # 1 nhấp: ngẫu nhiên (None)
        # say_quote() ngắt câu đang phát (và loại luôn câu đang tải dở) nên thoại luôn phát trọn vẹn
        if names is not None and self.play_voice_category(names, prefix=prefix):
            return
        # 1 nhấp, hoặc cả trang phục lẫn bản mặc định không có mục thoại đó: dùng câu chạm thường
        quote = self._pick_quote("touch")
        if quote is None:
            self.say_notice(prefix) if prefix else self.say(tr("status.no_quotes"))
            return
        self.say_quote(quote, prefix=prefix)

    def on_long_press(self) -> None:
        """Nhấn giữ chuột trái >= 1.5 s -> thoại Pledge của trang phục MẶC ĐỊNH (bất kể đang mặc bộ nào)."""
        self._reset_idle()
        self._click_timer.stop()  # nhấn giữ ngắt chuỗi nhấp; lần nhả chuột sau đó cũng không tính là nhấp
        self._click_count = 0
        if self.ship is None:
            return
        _points, prefix = self._register_interaction()
        if not self.play_voice_category(VOICE_PLEDGE, force_default=True, prefix=prefix):
            self.say_notice(prefix) if prefix else self.say(tr("status.no_quotes"))

    def _is_oath_skin(self) -> bool:
        """Trang phục đang mặc có phải trang phục cưới (Oath Skin) không?"""
        ship = self.ship
        if ship is None or not 0 <= self.skin_index < len(ship.skins):
            return False
        skin = ship.skins[self.skin_index]
        group = self._skin_groups[self.skin_index] if self.skin_index < len(self._skin_groups) else None
        return is_oath_skin(skin.name, skin.aliases, group)

    @staticmethod
    def _with_entry(mapping: dict, name: str, value) -> dict:
        """Bản sao của ``mapping`` với ``name`` -> ``value`` (bỏ khoá nếu ``value`` rỗng); không sửa bản gốc."""
        out = dict(mapping)
        if value:
            out[name] = value
        else:
            out.pop(name, None)
        return out

    def _points(self) -> int:
        return self.cfg.interaction_counts.get(self.ship.name, 0) if self.ship else 0

    def _register_interaction(self) -> tuple[int, str]:
        """+1 điểm tương tác cho nhân vật hiện tại. Trả về (điểm mới, thông báo thăng cấp / quà mới để gắn
        vào bong bóng, rỗng nếu không có gì)."""
        name = self.ship.name
        points = self._points() + 1
        changes: dict = {"interaction_counts": self._with_entry(self.cfg.interaction_counts, name, points)}
        notes: list[str] = []

        level = milestone_reached(points)
        if level is not None:
            notes.append(tr("status.affinity_up", name=name, level=milestone_text(level)))

        gift = gift_milestone(points)
        pending = list(self.cfg.pending_gifts.get(name, []))
        if gift is not None and gift not in pending and gift not in self.cfg.claimed_gifts.get(name, []):
            pending = sorted([*pending, gift])
            changes["pending_gifts"] = self._with_entry(self.cfg.pending_gifts, name, pending)
            notes.append(tr("status.gift_new", name=name))

        self._update_deferred(**changes)
        self._sync_icons()
        if points == LOVE_POINTS and self.should_show_oath_ring():
            notes.append(tr("status.ring_available", name=name))  # vừa đạt Love: Nhẫn Tuyên Thệ xuất hiện
        self._refresh_settings()
        return points, "\n".join(notes)

    # ================================================================ hộp quà Present
    def _sync_gift_icon(self) -> None:
        pending = self.cfg.pending_gifts.get(self.ship.name, []) if self.ship else []
        self.mascot.set_gift_visible(bool(pending))

    def _sync_icons(self) -> None:
        """Đồng bộ các biểu tượng nổi phía trên đầu nhân vật: hộp quà + Nhẫn Tuyên Thệ."""
        self._sync_gift_icon()
        self._sync_ring_icon()

    # ================================================================ Nhẫn Tuyên Thệ
    def _is_oathed(self, name: str | None = None) -> bool:
        """Nhân vật này đã được trao nhẫn chưa? Gắn với TÊN nhân vật (không phân biệt hoa/thường), không gắn với trang phục."""
        name = name if name is not None else (self.ship.name if self.ship else "")
        return bool(name) and norm(name) in {norm(n) for n in self.cfg.oathed_characters}

    def should_show_oath_ring(self) -> bool:
        """Biểu tượng Nhẫn Tuyên Thệ chỉ hiện khi ĐỒNG THỜI: (1) đạt mốc Love (>= 150 điểm), (2) nhân vật chưa
        được trao nhẫn, (3) trang phục đang mặc KHÔNG phải trang phục cưới (Oath Skin)."""
        return (
            self.ship is not None
            and self._points() >= LOVE_POINTS
            and not self._is_oathed()
            and not self._is_oath_skin()
        )

    def _sync_ring_icon(self) -> None:
        self.mascot.set_ring_visible(self.should_show_oath_ring())

    def on_ring_dropped(self) -> None:
        """Người dùng thả nhẫn trúng nhân vật: nghi thức trao nhẫn."""
        self._reset_idle()
        ship = self.ship
        # Phòng thủ: điều kiện có thể đã đổi trong lúc kéo; từ chối thì overlay tự đưa nhẫn về lại ô neo
        if ship is None or self._quitting or not self.should_show_oath_ring():
            return
        name = ship.name
        # Lưu NGAY (không chờ hẹn giờ): kết hôn là sự kiện một lần, không được mất khi thoát đột ngột
        self._update(oathed_characters=[*self.cfg.oathed_characters, name])
        self.mascot.set_ring_visible(False)  # ẩn vĩnh viễn: _is_oathed() từ nay luôn đúng cho nhân vật này
        self.mascot.start_ceremony()  # hào quang + cánh hoa + tia sáng bung tỏa 3.8 s (kéo dài nếu giọng Pledge còn dài hơn)
        self._sync_icons()
        self._refresh_settings()
        prefix = tr("status.oath_done", name=name)
        # Thoại Pledge: ưu tiên trang phục mặc định (force_default); thiếu nữa thì chỉ hiện thông báo chúc mừng
        # hold=True: bong bóng và hiệu ứng kéo dài cho tới khi giọng nói Pledge chạy hết
        if not self.play_voice_category(VOICE_PLEDGE, force_default=True, prefix=prefix, hold=True):
            self.say_notice(prefix)

    def on_gift_clicked(self) -> None:
        """Bấm vào hộp quà: mở một hộp (mốc nhỏ nhất đang chờ), phát thoại Present, cập nhật dữ liệu."""
        self._reset_idle()
        if self.ship is None:
            return
        name = self.ship.name
        pending = list(self.cfg.pending_gifts.get(name, []))
        if not pending:
            self._sync_icons()
            return
        milestone = pending.pop(0)
        claimed = sorted({*self.cfg.claimed_gifts.get(name, []), milestone})
        self._update_deferred(
            pending_gifts=self._with_entry(self.cfg.pending_gifts, name, pending),
            claimed_gifts=self._with_entry(self.cfg.claimed_gifts, name, claimed),
        )
        self._sync_icons()  # còn hộp khác thì biểu tượng vẫn hiện
        self._refresh_settings()
        prefix = tr("status.gift_opened", name=name, milestone=milestone)
        # Không có thoại Present ở cả trang phục lẫn bản mặc định -> dự phòng bằng Affinity (Love)
        if not self.play_voice_category(VOICE_PRESENT, prefix=prefix):
            if not self.play_voice_category(TIER_VOICES[LOVE], prefix=prefix):
                self.say_notice(prefix)

    def reset_character_progress(self) -> None:
        """Đặt lại điểm tương tác + lịch sử hộp quà của nhân vật hiện tại (người dùng đã xác nhận)."""
        if self.ship is None:
            return
        name = self.ship.name
        self._update(
            interaction_counts=self._with_entry(self.cfg.interaction_counts, name, 0),
            pending_gifts=self._with_entry(self.cfg.pending_gifts, name, []),
            claimed_gifts=self._with_entry(self.cfg.claimed_gifts, name, []),
            # Gỡ khỏi danh sách đã trao nhẫn để người dùng có thể trải nghiệm lại nghi thức (nhẫn sẽ hiện lại khi đủ 150 điểm)
            oathed_characters=[n for n in self.cfg.oathed_characters if norm(n) != norm(name)],
        )
        self._sync_icons()
        self._refresh_settings()
        self.say(tr("status.reset_done", name=name))

    def _group_quotes(self, group: str | None) -> list[Quote]:
        if self.ship is None or group is None:
            return []
        return [q for q in self.ship.quotes if q.skin == group]

    def _oath_unlocked(self) -> bool:
        """Đã mở khóa lời thoại sau kết hôn: nhân vật đã được trao nhẫn, hoặc đang mặc trang phục cưới."""
        return self._is_oathed() or self._is_oath_skin()

    def _playable(self, quotes: list[Quote]) -> list[Quote]:
        """Bỏ các mục thoại "sau kết hôn" (nếu Wiki có) khi nhân vật CHƯA kết hôn; đã kết hôn thì giữ nguyên toàn bộ.
        Chỉ lọc những gì sẽ được PHÁT - việc tải trước giọng nói vẫn tải đủ, để mở khóa là có tiếng ngay."""
        if self._oath_unlocked():
            return quotes
        return [q for q in quotes if not is_post_oath_event(q.event)]

    def _quotes_for_current_skin(self) -> list[Quote]:
        """Câu thoại RIÊNG của trang phục đang mặc (rỗng nếu trang phục này không có mục thoại riêng)."""
        if self.ship is None or self.skin_index >= len(self._skin_groups):
            return []
        return self._playable(self._group_quotes(self._skin_groups[self.skin_index]))

    def _default_quotes(self) -> list[Quote]:
        if self.ship is None:
            return []
        for skin, group in zip(self.ship.skins, self._skin_groups):
            if is_default(skin.name):
                return self._playable(self._group_quotes(group))
        return []

    @staticmethod
    def _filter(quotes: list[Quote], kind: str) -> list[Quote]:
        patterns = _EVENT_PATTERNS[kind]
        if kind in _PRIORITY_KINDS:
            for pattern in patterns:
                hits = [q for q in quotes if _matches(q.event, pattern)]
                if hits:
                    return hits
            return []
        return [q for q in quotes if any(_matches(q.event, p) for p in patterns)]

    def _pick_quote(self, kind: str) -> Quote | None:
        """Chọn câu thoại theo ngữ cảnh, ưu tiên thoại riêng của trang phục đang mặc.

        - Trang phục có thoại riêng: chỉ dùng thoại của nó (không trộn với trang phục mặc định);
          thiếu loại thoại cần thiết thì lùi về thoại chạm của chính nó.
        - Trang phục không có mục thoại riêng: dùng thoại của trang phục mặc định
          (riêng khi đổi trang phục thì im lặng, vì đó không phải giọng của bộ đồ này).
        """
        if self.ship is None:
            return None
        own = self._quotes_for_current_skin()
        if own:
            pool = self._filter(own, kind)
            if not pool and kind in _PRIORITY_KINDS:
                pool = self._filter(own, "touch")
            if not pool and kind != "skin":
                pool = self._filter(self._default_quotes(), kind)
        elif kind == "skin":
            return None
        else:
            pool = self._filter(self._default_quotes(), kind)
        if not pool:
            return None
        candidates = [q for q in pool if q != self._last_quote] or pool
        return random.choice(candidates)

    def play_voice_category(
        self,
        category_names: Iterable[str],
        fallback_to_default: bool = True,
        force_default: bool = False,
        prefix: str = "",
        hold: bool = False,
    ) -> bool:
        """Phát một câu thoại thuộc mục ``category_names`` (hiện bong bóng + giọng nói).

        - ``category_names``: các tên mục chấp nhận được, ví dụ ``("Start mission", "Starting mission")``.
          So khớp không phân biệt hoa/thường và dấu câu, cộng khớp theo từ khoá chuẩn
          (xem ``models.voice_matches``).
        - ``force_default=True``: bỏ qua trang phục hiện tại, chỉ lấy thoại của trang phục MẶC ĐỊNH.
        - ``fallback_to_default=True``: trang phục hiện tại không có mục đó (hoặc mục đó không có file
          âm thanh) thì lấy của trang phục mặc định.

        - ``prefix``: dòng thông báo thêm ở đầu bong bóng (thăng cấp, quà mới, hoàn thành Focus...).
        - ``hold``: giữ bong bóng (và hiệu ứng nghi thức nếu có) cho tới khi giọng nói chạy hết, xem ``say_quote``.

        Trả về True nếu đã phát / hiện được một câu; False nếu không tìm thấy gì (người gọi tự xử lý).
        """
        quote = self._pick_voice(tuple(category_names), fallback_to_default, force_default)
        if quote is None:
            return False
        self.say_quote(quote, prefix=prefix, hold=hold)
        return True

    def _pick_voice(self, names: tuple[str, ...], fallback_to_default: bool, force_default: bool) -> Quote | None:
        if self.ship is None or not names:
            return None
        default_hits = [q for q in self._default_quotes() if voice_matches(q.event, names)]
        if force_default:
            tiers = [default_hits]
        else:
            own_hits = [q for q in self._quotes_for_current_skin() if voice_matches(q.event, names)]
            tiers = [own_hits, default_hits] if fallback_to_default else [own_hits]
        if self.cfg.audio_volume > 0:
            # Ưu tiên câu CÓ file giọng: thoại của trang phục này -> của bản mặc định; chỉ khi không
            # đâu có giọng mới chịu hiện chữ không tiếng (thứ tự cũng theo trang phục -> mặc định)
            pools = [[q for q in tier if q.audio_url] for tier in tiers] + tiers
        else:
            pools = tiers  # đang tắt tiếng: có file giọng hay không không còn quan trọng
        for pool in pools:
            if pool:
                candidates = [q for q in pool if q != self._last_quote] or pool
                return random.choice(candidates)
        return None

    def say_quote(self, quote: Quote, prefix: str = "", hold: bool = False) -> None:
        """Hiện bong bóng thoại (giữ nguyên lời gốc, có thể kèm dòng thông báo ``prefix`` ở trên) và phát giọng nói.

        ``hold=True``: bong bóng KHÔNG tự tắt theo hẹn giờ chữ mà ở lại cho tới khi giọng nói chạy hết (rồi tắt sau
        ``HOLD_TAIL_MS``), và hiệu ứng nghi thức trao nhẫn (nếu đang chạy) được kéo dài tới lúc đó. Độ dài giọng chỉ
        biết sau khi tải + giải mã xong ở luồng nền, nên lúc đầu giữ với chốt chặn ``VOICE_HOLD_MAX_S``, rồi hẹn lại
        theo độ dài thật khi giọng bắt đầu phát (``_on_voice_started``). Không có tiếng để phát (tắt tiếng, câu không có
        file giọng) thì ``hold`` bị bỏ qua: bong bóng và hiệu ứng chạy theo nhịp mặc định.
        """
        self._last_quote = quote
        self._voice_token += 1
        token = self._voice_token
        self.player.stop()
        self._release_voice_hold()  # câu mới thay thế câu đang được giữ (nếu có)
        ship, url, volume = self.ship, quote.audio_url, self.cfg.audio_volume
        can_speak = ship is not None and bool(url) and volume > 0
        hold = hold and can_speak
        self.say(quote.text, persist=hold, notice=prefix)  # thông báo ở dòng riêng phía trên, lời thoại ở dưới
        if hold:
            self._begin_voice_hold(token)
        if not can_speak:
            return

        def job() -> float | None:  # luồng nền: tải (nếu chưa có) rồi phát; trả về độ dài giọng (giây) nếu đã phát
            path = self.cache.audio_path(ship, url)
            if not path.exists() or path.stat().st_size == 0:
                self._get_scraper().download(url, path)
            if token == self._voice_token:  # chưa có câu thoại mới hơn
                return self.player.play(path, volume, still_current=lambda: token == self._voice_token)
            return None

        self.dispatcher.submit(
            job,
            on_done=lambda duration: self._on_voice_started(token, duration),
            on_error=lambda _exc: self._on_voice_started(token, None),  # lỗi tải: thôi giữ, để bong bóng tự tắt
        )

    # ---- giữ bong bóng + hiệu ứng tới khi giọng nói hết ----------------------------------
    def _begin_voice_hold(self, token: int) -> None:
        self._hold_token = token
        self._hold_serial = self.bubble.serial
        self._hold_timer.start(int(VOICE_HOLD_MAX_S * 1000))  # chốt chặn; được hẹn lại theo độ dài giọng thật
        self.mascot.hold_ceremony(True)  # không có nghi thức đang chạy thì không làm gì

    def _on_voice_started(self, token: int, duration: float | None) -> None:
        """Gọi ở luồng giao diện khi việc tải + phát giọng của ``token`` xong: ``duration`` giây nếu đã phát, None nếu không."""
        if token != self._hold_token:
            return  # câu thường (không giữ) hoặc đã bị câu mới hơn thay thế
        if duration is None:
            self._end_voice_hold(token, HOLD_FAIL_TAIL_MS)  # không có tiếng: không giữ vô ích
            return
        # Hết giọng = lúc bắt đầu + độ dài + đệm TAIL_S (cùng đệm VoicePlayer dùng trước khi đóng loa)
        self._hold_timer.start(int((duration + TAIL_S) * 1000))

    def _on_hold_timeout(self) -> None:
        self._end_voice_hold(self._hold_token, HOLD_TAIL_MS)

    def _release_voice_hold(self) -> None:
        """Thôi giữ (không đụng tới bong bóng): hiệu ứng ngừng phát thêm và tàn êm."""
        if self._hold_token:
            self._hold_token = 0
            self._hold_timer.stop()
            self.mascot.hold_ceremony(False)

    def _end_voice_hold(self, token: int, tail_ms: int) -> None:
        """Giọng nói đã hết (hoặc không bao giờ phát): thả hiệu ứng và hẹn tắt bong bóng sau ``tail_ms``.

        Chỉ tắt nếu bong bóng đang hiện vẫn là thông báo của câu này; nếu giữa chừng đã có thông báo khác thay thế
        thì để nó tự tắt theo hẹn giờ riêng.
        """
        if not token or token != self._hold_token:
            return
        serial = self._hold_serial
        self._release_voice_hold()
        self.bubble.hide_after(tail_ms, serial)

    # ================================================================ điều khiển
    def _on_action(self, action: str) -> None:
        self._reset_idle()
        if action == "next_skin":
            self.change_skin(+1)
        elif action == "prev_skin":
            self.change_skin(-1)
        elif action == "toggle_top":
            self.set_always_on_top(not self.cfg.always_on_top)
        elif action == "toggle_flip":
            self.set_flipped(not self.cfg.flipped)
        elif action == "toggle_float":
            self.set_floating(not self.cfg.floating)
        self._load_settings()  # các công tắc T / S / F phải khớp với ô tương ứng trong Cài đặt

    def set_always_on_top(self, on: bool, notify: bool = True) -> None:
        self._update(always_on_top=on)
        apply_topmost(self.mascot, on)
        apply_topmost(self.bubble, on)
        if notify:
            self.say(tr("status.on_top_on" if on else "status.on_top_off"))

    def set_floating(self, on: bool, notify: bool = True) -> None:
        self._update(floating=on)
        self.mascot.set_floating(on)  # tắt hẳn timer khi không dùng
        if notify:
            self.say(tr("status.floating_on" if on else "status.floating_off"))

    def set_flipped(self, on: bool, notify: bool = True) -> None:
        self._update(flipped=on)
        if self._skin_path is not None:
            self._display(self._skin_path)
        if notify:
            self.say(tr("status.flip_on" if on else "status.flip_off"))

    def set_opacity(self, value: float, notify: bool = True) -> None:
        value = round(min(cfgmod.OPACITY_MAX, max(cfgmod.OPACITY_MIN, float(value))), 2)
        self._update(opacity=value)  # ghi config.yaml ngay
        self.mascot.set_opacity(value)
        if notify:
            self.say(tr("status.opacity_changed", percent=round(value * 100)))

    def _apply_hover(self, on: bool) -> None:
        self._hover = on
        self.mascot.set_hover_mode(on)
        self._refresh_settings()

    def set_hover_mode(self, on: bool, notify: bool = True) -> None:
        """Hover Mode: chuột xuyên qua nhân vật. Chỉ bật khi còn đường tắt lại (phím tắt hoặc khay)."""
        if self.is_focus_mode:
            # Focus Mode đang giữ Hover BẬT: mọi cách tắt (phím, nút, công tắc Cài đặt) đều bị chặn, chỉ nháy
            # viền khung đếm ngược để nhắc; công tắc trong Cài đặt được trả về đúng trạng thái.
            self.mascot.flash_countdown()
            self._refresh_settings()
            return
        if on and not (self.hotkey.registered or self.menu.tray is not None):
            self._refresh_settings()  # trả công tắc về TẮT
            self.say(tr("status.hover_unavailable", hotkey=self._hotkey_text()))
            return
        self._apply_hover(on)
        self._reset_idle()
        if not notify:
            return
        # Thông báo hệ thống (dòng trên) + thoại: bật -> "Start mission"; tắt -> "Return from mission"
        # (thiếu ở trang phục này thì lấy của bản mặc định; thiếu hẳn thì chỉ còn thông báo)
        if not on:
            notice = tr("status.hover_off")
        elif self.hotkey.registered:
            notice = tr("status.hover_on", hotkey=self._hotkey_text())
        else:
            notice = tr("status.hover_on_tray")
        if not self.play_voice_category(VOICE_START_MISSION if on else VOICE_RETURN_MISSION, prefix=notice):
            self.say_notice(notice)

    def _hotkey_text(self) -> str:
        """Phím / nút chuột Hover Mode ở dạng HIỂN THỊ (``"F12"``, ``"Mouse 4"``); config lưu ``"key:F12"`` / ``"mouse:x1"``."""
        return format_hotkey(self.cfg.hover_hotkey)

    def _on_hotkey(self) -> None:
        self.set_hover_mode(not self._hover)  # đang Focus Mode thì set_hover_mode tự chặn và nháy viền

    def _register_hotkey(self) -> None:
        """(Đăng ký lại) phím tắt Hover Mode theo config; lỗi thì báo bằng thông báo khay."""
        if not self.hotkey.supported():
            return  # chạy thử trên hệ điều hành khác: vẫn bật/tắt được qua menu
        if self.hotkey.register(self.cfg.hover_hotkey):
            return
        text = tr("status.hotkey_failed", hotkey=self._hotkey_text())
        if not self.menu.show_message(text):
            self.say(text)
        if self._hover and self.menu.tray is None and not self.is_focus_mode:
            self.set_hover_mode(False)  # đang bật mà mất cả đường tắt -> tắt luôn để khỏi bị khóa

    # ================================================================ thoại khi rảnh
    def _reset_idle(self) -> None:
        """Đếm lại từ 0 khoảng không tương tác (mọi thao tác của người dùng đều gọi hàm này)."""
        if self._quitting:
            return
        seconds = self.cfg.idle_voice_interval
        if seconds <= 0 or self.is_focus_mode:  # Focus Mode: im lặng hoàn toàn cho tới khi kết thúc
            self._idle_timer.stop()
        else:
            self._idle_timer.start(seconds * 1000)  # start() khi đang chạy = khởi động lại từ đầu

    def _on_idle(self) -> None:
        """Hết khoảng rảnh: phát một mục trong vòng Task -> Mail -> Commission rồi hẹn lần sau."""
        if self._quitting or self.is_focus_mode:
            return
        if self.ship is not None and not self._dialog_open and not self.mascot.is_pressed():
            count = len(_IDLE_CYCLE)
            for step in range(count):  # mục nào cả hai bản đều thiếu thì bỏ qua, thử mục kế tiếp
                idx = (self._idle_idx + step) % count
                if self.play_voice_category(_IDLE_CYCLE[idx]):
                    self._idle_idx = (idx + 1) % count
                    break
        self._reset_idle()

    def set_idle_interval(self, seconds: int, unit: str | None = None, notify: bool = True) -> None:
        """Đặt khoảng rảnh (luôn quy ra GIÂY; 0 = tắt). ``unit`` ("min" | "sec") chỉ là đơn vị HIỂN THỊ trong Cài đặt."""
        seconds = 0 if seconds <= 0 else min(cfgmod.IDLE_VOICE_MAX, max(cfgmod.IDLE_VOICE_MIN, int(seconds)))
        changes: dict = {"idle_voice_interval": seconds}
        if unit in cfgmod.IDLE_UNITS:
            changes["idle_voice_unit"] = unit  # nhớ đơn vị người dùng đã chọn cho lần mở Cài đặt sau
        self._update(**changes)  # ghi config.yaml + khởi động lại bộ đếm
        self._refresh_help()
        if notify:
            if seconds == 0:
                self.say(tr("status.idle_off"))
            else:
                self.say(tr("status.idle_changed", time=locales.format_duration(seconds)))

    # ================================================================ tải trước giọng nói
    def _wanted_voice_groups(self) -> list[str]:
        """Các nhóm thoại cần có sẵn: của trang phục đang mặc (ưu tiên) rồi tới của bản mặc định."""
        ship = self.ship
        if ship is None:
            return []
        groups: list[str] = []
        if 0 <= self.skin_index < len(self._skin_groups) and self._skin_groups[self.skin_index]:
            groups.append(self._skin_groups[self.skin_index])  # type: ignore[arg-type]
        for skin, group in zip(ship.skins, self._skin_groups):
            if is_default(skin.name):
                if group and group not in groups:
                    groups.append(group)
                break
        return groups

    def _ensure_voices(self) -> None:
        """Bảo đảm bộ thoại của trang phục đang mặc và của bản mặc định đã (hoặc đang được) tải nền.

        Nhóm đã có dấu mốc "tải trọn bộ" thì tác vụ nền thoát ngay mà không đụng tới mạng. Mỗi nhóm chỉ
        có tối đa một tác vụ (key) - đổi trang phục liên tục không đẻ ra nhiều luồng tải trùng nhau.
        """
        ship = self.ship
        if ship is None or self._quitting or self.cfg.audio_volume <= 0:
            return  # tắt tiếng (audio_volume = 0) thì không tải file âm thanh nào
        groups = self._wanted_voice_groups()
        # Cập nhật "cái gì còn cần": tác vụ của trang phục mà người dùng đã bỏ đi sẽ tự dừng
        self._wanted_voices = frozenset((ship.wiki_title, g) for g in groups)
        for group in groups:
            urls = [q.audio_url for q in self._group_quotes(group) if q.audio_url]
            self.voice_dispatcher.submit(
                lambda g=group, u=urls: self._job_preload_voices(ship, g, u),
                on_done=lambda res, g=group: self._on_voices_preloaded(ship, g, res),
                on_error=lambda exc, g=group: log.info("Tải trước giọng nói %s/%s lỗi: %r", ship.name, g, exc),
                key=f"voices:{ship.wiki_title}:{group}",
            )

    def _job_preload_voices(self, ship: ShipData, group: str, urls: list[str]) -> PreloadResult:  # luồng nền
        wanted = (ship.wiki_title, group)

        def keep_going() -> bool:
            return not self._closing.is_set() and wanted in self._wanted_voices

        # Chỉ dựng bộ thu thập (nhập httpx / bs4) khi thật sự cần ra mạng
        need_network = bool(urls) and not self.cache.voices_preloaded(ship, group, urls) and any(
            not self.cache.audio_ready(ship, u) for u in urls
        )
        scraper = self._get_scraper() if need_network else None
        return self.cache.preload_voices(ship, group, urls, scraper, keep_going)

    def _on_voices_preloaded(self, ship: ShipData, group: str, result: object) -> None:
        if self._quitting or not isinstance(result, PreloadResult):
            return
        # Tác vụ vừa bị dừng vì lúc đó nhóm này không còn cần, nhưng giờ người dùng đã quay lại -> làm tiếp
        if result.stopped and self.ship is ship and (ship.wiki_title, group) in self._wanted_voices:
            self._ensure_voices()

    # ================================================================ cài đặt
    def show_settings(self) -> None:
        """Mở cửa sổ Cài đặt (chỉ một cửa sổ duy nhất; bấm lại thì đưa nó lên trước)."""
        self._reset_idle()
        if self._settings is None:
            self._settings = self._build_settings()
        self._load_settings(force=True)
        self._settings.show_front()

    def _build_settings(self) -> SettingsDialog:
        dlg = SettingsDialog(self.icon)
        dlg.scale_changed.connect(self.set_scale_percent)
        dlg.opacity_changed.connect(lambda v: self.set_opacity(v / 100, notify=False))
        dlg.volume_changed.connect(self.set_volume)
        dlg.top_toggled.connect(lambda on: self.set_always_on_top(on, notify=False))
        dlg.floating_toggled.connect(lambda on: self.set_floating(on, notify=False))
        dlg.flip_toggled.connect(lambda on: self.set_flipped(on, notify=False))
        dlg.hover_toggled.connect(self.set_hover_mode)
        dlg.binding_changed.connect(self.set_hover_binding)
        dlg.binding_recording.connect(self._on_binding_recording)
        dlg.idle_changed.connect(lambda seconds, unit: self.set_idle_interval(seconds, unit, notify=False))
        dlg.language_changed.connect(self.set_language)
        dlg.help_requested.connect(self.show_help)
        dlg.reset_requested.connect(self.reset_character_progress)
        return dlg

    def _character_status(self) -> CharacterStatus:
        if self.ship is None:
            return CharacterStatus()
        pending = self.cfg.pending_gifts.get(self.ship.name, [])
        return build_status(self.ship.name, self._points(), self._is_oath_skin(), pending, self._is_oathed())

    def _refresh_settings(self) -> None:
        """Cập nhật khung trạng thái / công tắc Hover của cửa sổ Cài đặt đang mở (không đụng tới các ô đang gõ)."""
        dlg = self._settings
        if dlg is None or not dlg.isVisible():
            return
        dlg.set_status(self._character_status())
        dlg.set_hover(self._hover)
        dlg.set_focus_locked(self.is_focus_mode)

    def _load_settings(self, force: bool = False) -> None:
        """Nạp lại TẤT CẢ các ô từ cấu hình (khi mở cửa sổ, sau phím tắt T/S/F hoặc khi sửa config.yaml)."""
        dlg = self._settings
        if dlg is None or not (force or dlg.isVisible()):
            return
        dlg.load(self.cfg, self._hover, self.is_focus_mode)
        dlg.set_status(self._character_status())

    def set_scale_percent(self, percent: int) -> None:
        scale = round(min(cfgmod.SCALE_MAX, max(cfgmod.SCALE_MIN, percent / 100)), 2)
        self._update(scale=scale)
        if self._skin_path is not None:
            self._display(self._skin_path)  # dựng lại ảnh theo kích thước mới, giữ nguyên điểm chân

    def set_volume(self, volume: int) -> None:
        volume = min(100, max(0, int(volume)))
        was_silent = self.cfg.audio_volume <= 0
        self._update(audio_volume=volume)
        self.player.set_volume(volume)  # câu đang phát đổi âm lượng ngay, không chờ câu sau
        if was_silent and volume > 0:
            self._ensure_voices()  # vừa bật tiếng lại: bù phần giọng nói chưa tải

    def _on_binding_recording(self, recording: bool) -> None:
        """Ô ghi phím bắt đầu / kết thúc chờ: gỡ phím tắt toàn cục trong lúc ghi (nếu không hệ điều hành nuốt
        mất chính phím đó), ghi xong hoặc huỷ thì đăng ký lại theo cấu hình."""
        if recording:
            self.hotkey.unregister()
        elif not self._quitting and not self.hotkey.registered:
            # Huỷ ghi (Esc / nhấp ra ngoài / đóng cửa sổ) -> đăng ký lại phím theo cấu hình. Ghi xong thì
            # set_hover_binding đã đăng ký phím mới rồi nên không làm lại (tránh gỡ-cài hook thừa).
            self._register_hotkey()

    def set_hover_binding(self, spec: str) -> None:
        """Gán phím / nút chuột mới cho Hover Mode; đăng ký thất bại (đã bị ứng dụng khác chiếm...) thì giữ phím cũ."""
        binding = parse_binding(spec)  # nhận dạng lưu "key:F12" / "mouse:x1" (và cả dạng cũ "F12")
        old = self.cfg.hover_hotkey  # dạng lưu
        if binding is None or binding.spec == old:
            self._load_settings()
            return
        # register() luôn gỡ SẠCH phím / hook cũ trước khi đăng ký cái mới nên các hook không bao giờ chồng nhau
        if self.hotkey.supported() and not self.hotkey.register(binding.spec):
            self.hotkey.register(old)  # khôi phục phím cũ
            text = tr("status.bind_failed", hotkey=binding.text, old=format_hotkey(old))
            if not self.menu.show_message(text):
                self.say(text)
            self._load_settings(force=True)  # trả ô ghi phím về phím cũ
            return
        self._update(hover_hotkey=binding.spec)
        self._refresh_help()
        self.say_notice(tr("status.bind_changed", hotkey=binding.text))

    # ================================================================ Focus Mode
    def show_focus_dialog(self) -> None:
        self._reset_idle()
        if self.is_focus_mode:
            return
        if self._focus_dialog is None:
            self._focus_dialog = FocusModeDialog(self.icon)
            self._focus_dialog.start_requested.connect(self.start_focus)
        self._focus_dialog.set_seconds(self.cfg.focus_last_seconds)
        self._focus_dialog.show_front()

    def start_focus(self, seconds: int) -> None:
        """Bắt đầu Focus Mode ``seconds`` giây: bật Hover Mode (khóa), hiện đếm ngược, nói Start mission."""
        if self.is_focus_mode or self._quitting:
            return
        seconds = min(cfgmod.FOCUS_MAX, max(cfgmod.FOCUS_MIN, int(seconds)))
        if self.menu.tray is None:
            # Hover Mode bị khóa suốt phiên: chỉ icon khay mới huỷ được giữa chừng
            self.say(tr("focus.no_tray"))
            return
        self._update(focus_last_seconds=seconds)  # nhớ lần nhập gần nhất
        self.is_focus_mode = True
        self._focus_total = seconds
        self.focus_remaining_seconds = seconds
        self._focus_deadline = time.monotonic() + seconds
        self._idle_timer.stop()  # không nói chen vào khi đang tập trung
        self._click_timer.stop()
        self._click_count = 0
        self.menu.set_focus_active(True)
        self._apply_hover(True)
        self._show_focus_clock()
        self._focus_timer.start()
        prefix = tr("status.focus_started", time=format_hms(seconds))
        if not self.play_voice_category(VOICE_START_MISSION, prefix=prefix):
            self.say_notice(prefix)

    def _show_focus_clock(self) -> None:
        text = format_hms(self.focus_remaining_seconds)
        self.mascot.set_countdown(text)
        self.menu.set_focus_remaining(text)

    def _focus_tick(self) -> None:
        if not self.is_focus_mode or self._quitting:
            return
        self.focus_remaining_seconds = remaining_seconds(self._focus_deadline, time.monotonic())
        if self.focus_remaining_seconds <= 0:
            self._finish_focus(completed=True)
        else:
            self._show_focus_clock()

    def _finish_focus(self, completed: bool) -> None:
        """Kết thúc Focus Mode (hết giờ hoặc bị huỷ): ẩn đếm ngược, tắt Hover Mode, mở khóa."""
        if not self.is_focus_mode:
            return
        self._focus_timer.stop()
        self.is_focus_mode = False
        self.focus_remaining_seconds = 0
        self.mascot.set_countdown(None)
        self.menu.set_focus_active(False)
        self._apply_hover(False)
        self._reset_idle()
        if completed:
            prefix = tr("status.focus_done", time=format_hms(self._focus_total))
            if not self.play_voice_category(VOICE_RETURN_MISSION, prefix=prefix):
                self.say_notice(prefix)
        else:
            self.say(tr("status.focus_cancelled"))

    def cancel_focus(self) -> None:
        """"Hủy Focus Mode" từ menu: hỏi xác nhận rồi mới huỷ."""
        if not self.is_focus_mode:
            return
        if self._confirm(tr("focus.confirm_title"), tr("focus.confirm_text")):
            self._finish_focus(completed=False)  # nếu trong lúc hỏi đã hết giờ thì đây là no-op

    def _confirm(self, title: str, text: str) -> bool:
        box = QMessageBox()
        box.setIcon(QMessageBox.Icon.Question)
        box.setWindowTitle(title)
        box.setText(text)
        box.setWindowIcon(self.icon)
        box.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        box.setDefaultButton(QMessageBox.StandardButton.No)
        box.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
        return box.exec() == QMessageBox.StandardButton.Yes

    # ================================================================ trợ giúp
    def show_help(self) -> None:
        """Mở cửa sổ Trợ giúp (chỉ một cửa sổ duy nhất; bấm lại thì đưa nó lên trước)."""
        self._reset_idle()
        if self._help is None:
            self._help = HelpDialog(self.icon)
        self._help.refresh(self._hotkey_text(), self.cfg.idle_voice_interval, CLICK_GAP_S)
        self._help.show_front()

    def _refresh_help(self) -> None:
        """Cửa sổ Trợ giúp đang mở: dựng lại chữ khi đổi ngôn ngữ / phím tắt / khoảng rảnh."""
        if self._help is not None and self._help.isVisible():
            self._help.refresh(self._hotkey_text(), self.cfg.idle_voice_interval, CLICK_GAP_S)

    def set_language(self, lang: str, notify: bool = True) -> None:
        locales.set_language(lang)
        self._update(language=locales.get_language())
        self.menu.retranslate(self.ship.name if self.ship else "")
        if self._settings is not None:
            self._settings.retranslate()
        if self._focus_dialog is not None:
            self._focus_dialog.retranslate()
        self._refresh_help()
        if notify:
            self.say(tr("status.language_changed"))

    def choose_ship_dialog(self) -> None:
        if self._dialog_open:
            return
        self._dialog_open = True
        self._reset_idle()
        try:
            dialog = QInputDialog()
            dialog.setWindowTitle(tr("dialog.title"))
            dialog.setLabelText(tr("dialog.label"))
            dialog.setInputMode(QInputDialog.InputMode.TextInput)
            dialog.setTextValue(self.ship.name if self.ship else self.cfg.ship_name)
            dialog.setOkButtonText(tr("dialog.ok"))
            dialog.setCancelButtonText(tr("dialog.cancel"))
            dialog.setWindowIcon(self.icon)
            dialog.setMinimumWidth(440)
            dialog.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
            if dialog.exec():
                name = dialog.textValue().strip()
                if name:
                    self.request_ship(name)
        finally:
            self._dialog_open = False
            self._reset_idle()

    def open_data_folder(self) -> None:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(paths.app_dir())))

    # ================================================================ config.yaml tự áp dụng
    def _watch_config(self) -> None:
        path = paths.config_path()
        if path.exists() and str(path) not in self._watcher.files():
            self._watcher.addPath(str(path))
        folder = str(path.parent)
        if folder not in self._watcher.directories():
            self._watcher.addPath(folder)

    def _reload_config(self) -> None:
        if self._quitting:  # lần ghi config cuối cùng của quit() có thể đánh thức watcher: bỏ qua
            return
        path = paths.config_path()
        if not path.exists():  # đang được trình soạn thảo ghi lại
            return
        self._watch_config()
        new = cfgmod.load(path)
        if new == self.cfg:
            return  # chính chương trình vừa ghi, hoặc không đổi gì
        if self._save_timer.isActive():
            # Điểm tương tác / hộp quà mới nhất đang nằm trong bộ nhớ, chưa kịp ghi: file cũ hơn -> giữ bản trong bộ nhớ
            new = new.with_(
                interaction_counts=self.cfg.interaction_counts,
                pending_gifts=self.cfg.pending_gifts,
                claimed_gifts=self.cfg.claimed_gifts,
            )
        old, self.cfg = self.cfg, new

        locales.set_language(new.language)
        self.menu.retranslate(self.ship.name if self.ship else "")
        if self._settings is not None:
            self._settings.retranslate()
        if self._focus_dialog is not None:
            self._focus_dialog.retranslate()

        if old.always_on_top != new.always_on_top:
            apply_topmost(self.mascot, new.always_on_top)
            apply_topmost(self.bubble, new.always_on_top)
        if old.floating != new.floating:
            self.mascot.set_floating(new.floating)
        if (old.scale != new.scale or old.flipped != new.flipped) and self._skin_path is not None:
            self._display(self._skin_path)
        if old.opacity != new.opacity:
            self.mascot.set_opacity(new.opacity)
        if old.hover_hotkey != new.hover_hotkey:
            self._register_hotkey()
        if old.audio_volume <= 0 < new.audio_volume:
            self._ensure_voices()  # vừa bật tiếng lại: bù phần giọng nói chưa tải
        if old.audio_volume != new.audio_volume:
            self.player.set_volume(new.audio_volume)
        self._sync_icons()
        self._load_settings()
        self._refresh_help()
        self._reset_idle()  # sửa config cũng là tương tác; đồng thời áp dụng idle_voice_interval mới

        current = norm(self.ship.name) if self.ship else ""
        if norm(new.ship_name) != norm(old.ship_name) and norm(new.ship_name) != current:
            self.request_ship(new.ship_name, new.skin_name)  # sẽ hiện "Đang tải dữ liệu của ..."
        elif new.skin_name != old.skin_name and self._select_skin_named(new.skin_name):
            pass  # đã hiện "Đã đổi sang trang phục: ..."
        else:
            self.say(tr("status.config_reloaded"))

    def _select_skin_named(self, skin_name: str) -> bool:
        """Đổi sang trang phục theo tên người dùng vừa sửa trong config; False nếu không có gì để đổi."""
        idx = self._find_skin(self.ship, skin_name) if self.ship else None
        if idx is None or idx == self._target_idx:
            return False
        self._show_skin(idx)
        return True
