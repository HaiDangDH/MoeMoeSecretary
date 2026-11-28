"""Đọc / ghi ``config.yaml`` (luôn dùng UTF-8).

File được ghi lại từ một mẫu có chú thích tiếng Việt để người dùng dễ chỉnh sửa
bằng Notepad. Chương trình theo dõi file này (QFileSystemWatcher) nên lưu file là
áp dụng ngay, không cần chạy lại.
"""
from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field, replace
from pathlib import Path

import yaml

from .keyspec import parse_binding

log = logging.getLogger(__name__)

SUPPORTED_LANGUAGES = ("vi", "en")

SCALE_MIN, SCALE_MAX = 0.2, 3.0  # 20% - 300%
OPACITY_MIN, OPACITY_MAX = 0.1, 1.0
IDLE_VOICE_MIN, IDLE_VOICE_MAX = 10, 86400  # giây; 0 = tắt hẳn
IDLE_UNITS = ("min", "sec")  # đơn vị HIỂN THỊ của ô "thoại khi rảnh" trong Cài đặt (giá trị luôn lưu bằng giây)
FOCUS_MIN, FOCUS_MAX = 1, 24 * 3600 - 1  # giây: tối thiểu 1 giây, tối đa 23:59:59
DEFAULT_FOCUS_SECONDS = 25 * 60

DEFAULT_SHIP = "Nagato"
DEFAULT_HOVER_HOTKEY = "key:F12"  # dạng lưu: "key:<phím>" hoặc "mouse:<middle|x1|x2>"

_TEMPLATE = """\
# Moe Moe Secretary - Cấu hình (UTF-8)
# Lưu file này là chương trình tự áp dụng ngay, không cần mở lại.

# Tên tàu trên Azur Lane Wiki (ví dụ: Nagato, Enterprise, Belfast, New Jersey)
ship_name: {ship_name}

# Trang phục đang mặc của nhân vật trên (tên trang phục trên Wiki, ví dụ: Default).
# Chương trình tự ghi khi bạn đổi trang phục hoặc thoát; để trống = trang phục mặc định.
skin_name: {skin_name}

# Ngôn ngữ giao diện: vi (Tiếng Việt) hoặc en (English)
language: {language}

# Tỷ lệ kích thước nhân vật. 1.0 = cao khoảng 600 px (cho phép 0.2 - 3.0, tức 20% - 300%)
scale: {scale}

# Hiệu ứng lơ lửng nhẹ nhàng (true / false)
floating: {floating}

# Luôn hiển thị trên cùng các cửa sổ khác (true / false)
always_on_top: {always_on_top}

# Âm lượng giọng nói từ 0 đến 100 (0 = tắt tiếng, không tải file âm thanh)
audio_volume: {audio_volume}

# Tự phát câu thoại riêng của trang phục khi đổi trang phục [J]/[K] (true / false)
skin_voice: {skin_voice}

# Lật ngang hình ảnh nhân vật (true / false)
flipped: {flipped}

# Độ trong suốt của nhân vật: 1.0 = rõ nét hoàn toàn, 0.1 = gần như vô hình (cho phép 0.1 - 1.0)
opacity: {opacity}

# Phím / nút chuột TOÀN CỤC bật/tắt Hover Mode (chuột xuyên qua nhân vật, không kéo/nhấp/mở menu được).
# Nên đặt trong cửa sổ Cài đặt (nút ghi phím). Định dạng có tiền tố để phân biệt rõ loại đầu vào:
#   Bàn phím: key:F12, key:Pause, key:Ctrl+Alt+H
#   Chuột:    mouse:middle (nút giữa), mouse:x1 (Mouse 4), mouse:x2 (Mouse 5)
# Chuột trái / phải KHÔNG bao giờ được gán. Cấu hình cũ không tiền tố (F12, Mouse 4...) vẫn đọc được.
# Phím bàn phím bị chiếm ở MỌI ứng dụng khi chương trình đang chạy (phím chữ đứng một mình sẽ
# không gõ được nữa). Nút chuột chỉ được LẮNG NGHE: vẫn hoạt động bình thường ở ứng dụng khác.
hover_hotkey: {hover_hotkey}

# Thoại tự động khi KHÔNG tương tác: sau ngần này GIÂY nhân vật tự nói lần lượt
# Task -> Mail -> Commission rồi lặp lại. 300 = 5 phút; 0 = tắt. Cho phép 10 - 86400.
idle_voice_interval: {idle_voice_interval}

# Đơn vị hiển thị của ô trên trong cửa sổ Cài đặt: min (Phút) hoặc sec (Giây).
# Chỉ ảnh hưởng cách hiển thị; giá trị thật luôn tính bằng giây ở dòng trên.
idle_voice_unit: {idle_voice_unit}

# ---- Dữ liệu do chương trình tự ghi (không cần sửa tay) -------------------------------
# Điểm tương tác của từng nhân vật (mỗi lần nhấp / nhấn giữ hợp lệ +1). Dùng để chọn bậc thoại
# Affinity (Stranger / Friendly / Like / Love) và mở hộp quà ở mỗi mốc 1000 điểm.
interaction_counts:{interaction_counts}

# Các mốc hộp quà đang chờ mở / đã mở của từng nhân vật
pending_gifts:{pending_gifts}
claimed_gifts:{claimed_gifts}

# Các nhân vật đã được trao Nhẫn Tuyên Thệ (gắn với TÊN nhân vật, đổi trang phục không mất).
# Xoá một tên khỏi danh sách (hoặc dùng nút "Đặt lại" trong Cài đặt) để trao nhẫn lại.
oathed_characters:{oathed_characters}

# Focus Mode: thời lượng đặt gần nhất, tính bằng giây (1 - 86399)
focus_last_seconds: {focus_last_seconds}
"""


@dataclass(frozen=True)
class Config:
    ship_name: str = DEFAULT_SHIP
    skin_name: str = ""  # "" = trang phục mặc định (đầu danh sách)
    language: str = "vi"
    scale: float = 1.0
    floating: bool = True
    always_on_top: bool = True
    audio_volume: int = 50
    skin_voice: bool = True
    flipped: bool = False
    opacity: float = 1.0
    hover_hotkey: str = DEFAULT_HOVER_HOTKEY
    idle_voice_interval: int = 300  # giây
    idle_voice_unit: str = "min"  # "min" | "sec": đơn vị hiển thị trong Cài đặt
    # Dữ liệu theo từng nhân vật (khoá = tên tàu). Luôn thay cả dict qua with_(), không sửa tại chỗ.
    interaction_counts: dict[str, int] = field(default_factory=dict)
    pending_gifts: dict[str, list[int]] = field(default_factory=dict)
    claimed_gifts: dict[str, list[int]] = field(default_factory=dict)
    oathed_characters: list[str] = field(default_factory=list)  # tên các tàu đã trao nhẫn
    focus_last_seconds: int = DEFAULT_FOCUS_SECONDS

    def with_(self, **changes) -> "Config":
        return replace(self, **changes)


def _as_bool(value, default: bool) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        v = value.strip().lower()
        if v in ("true", "yes", "on", "1", "bật"):
            return True
        if v in ("false", "no", "off", "0", "tắt"):
            return False
    if isinstance(value, (int, float)):
        return bool(value)
    return default


def _as_float(value, default: float) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    return number if math.isfinite(number) else default  # chặn nan / inf


def _as_int(value, default: int) -> int:
    try:
        return int(float(value))
    except (TypeError, ValueError, OverflowError):  # OverflowError: YAML ".inf"
        return default


def _as_count_map(raw) -> dict[str, int]:
    """{tên: số nguyên dương}; mục sai kiểu / không dương bị bỏ."""
    if not isinstance(raw, dict):
        return {}
    out: dict[str, int] = {}
    for key, value in raw.items():
        name, number = str(key).strip(), _as_int(value, 0)
        if name and number > 0:
            out[name] = number
    return out


def _as_name_list(raw) -> list[str]:
    """Danh sách tên không rỗng, không trùng (không phân biệt hoa/thường), giữ thứ tự xuất hiện."""
    if isinstance(raw, str):
        raw = [raw]
    if not isinstance(raw, (list, tuple)):
        return []
    out: list[str] = []
    seen: set[str] = set()
    for item in raw:
        name = str(item).strip() if item is not None else ""
        if name and name.casefold() not in seen:
            seen.add(name.casefold())
            out.append(name)
    return out


def _as_gift_map(raw) -> dict[str, list[int]]:
    """{tên: [các mốc quà tăng dần, không trùng]}; mục rỗng bị bỏ."""
    if not isinstance(raw, dict):
        return {}
    out: dict[str, list[int]] = {}
    for key, value in raw.items():
        name = str(key).strip()
        items = value if isinstance(value, (list, tuple)) else [value]
        milestones = sorted({n for n in (_as_int(v, 0) for v in items) if n > 0})
        if name and milestones:
            out[name] = milestones
    return out


def sanitize(raw: dict | None) -> Config:
    """Chuyển dict đọc từ YAML thành Config hợp lệ (giá trị sai -> mặc định)."""
    d = Config()
    raw = raw if isinstance(raw, dict) else {}

    ship = str(raw.get("ship_name") or d.ship_name).strip() or d.ship_name
    lang = str(raw.get("language") or d.language).strip().lower()
    if lang not in SUPPORTED_LANGUAGES:
        lang = d.language

    skin = raw.get("skin_name")
    skin = str(skin).strip() if skin is not None else d.skin_name

    scale = min(SCALE_MAX, max(SCALE_MIN, _as_float(raw.get("scale"), d.scale)))
    volume = min(100, max(0, _as_int(raw.get("audio_volume"), d.audio_volume)))
    opacity = round(min(OPACITY_MAX, max(OPACITY_MIN, _as_float(raw.get("opacity"), d.opacity))), 2)

    # Luôn lưu dạng chuẩn có tiền tố: "f12" / "F12" -> "key:F12", "ctrl+alt+h" -> "key:Ctrl+Alt+H",
    # "Mouse 4" -> "mouse:x1". Chuột trái / phải và giá trị lạ -> quay về mặc định.
    raw_hotkey = str(raw.get("hover_hotkey") or d.hover_hotkey).strip()
    binding = parse_binding(raw_hotkey)
    if binding is None:
        log.warning("hover_hotkey %r không hợp lệ, dùng %s", raw_hotkey, d.hover_hotkey)
        binding = parse_binding(d.hover_hotkey)
    hotkey = binding.spec

    idle = _as_int(raw.get("idle_voice_interval"), d.idle_voice_interval)
    idle = 0 if idle <= 0 else min(IDLE_VOICE_MAX, max(IDLE_VOICE_MIN, idle))  # 0 = tắt; còn lại kẹp 10 - 86400
    unit = str(raw.get("idle_voice_unit") or "").strip().lower()
    if unit not in IDLE_UNITS:  # chưa có / sai -> chọn đơn vị vừa vặn với giá trị đang lưu
        unit = "min" if idle % 60 == 0 else "sec"

    return Config(
        ship_name=ship,
        skin_name=skin,
        language=lang,
        scale=scale,
        floating=_as_bool(raw.get("floating"), d.floating),
        always_on_top=_as_bool(raw.get("always_on_top"), d.always_on_top),
        audio_volume=volume,
        skin_voice=_as_bool(raw.get("skin_voice"), d.skin_voice),
        flipped=_as_bool(raw.get("flipped"), d.flipped),
        opacity=opacity,
        hover_hotkey=hotkey,
        idle_voice_interval=idle,
        idle_voice_unit=unit,
        interaction_counts=_as_count_map(raw.get("interaction_counts")),
        pending_gifts=_as_gift_map(raw.get("pending_gifts")),
        claimed_gifts=_as_gift_map(raw.get("claimed_gifts")),
        oathed_characters=_as_name_list(raw.get("oathed_characters")),
        focus_last_seconds=min(FOCUS_MAX, max(FOCUS_MIN, _as_int(raw.get("focus_last_seconds"), d.focus_last_seconds))),
    )


def _yaml_str(value: str) -> str:
    """Chuỗi YAML an toàn (giữ nguyên Unicode)."""
    dumped = yaml.safe_dump(value, allow_unicode=True, default_flow_style=True, width=10_000)
    return dumped.splitlines()[0].removesuffix("...").strip() if dumped else '""'


def _yaml_list(items: list[str]) -> str:
    """Nội dung sau ``tên_khoá:`` cho một danh sách: `` []`` khi rỗng, ngược lại mỗi mục một dòng ``- tên``."""
    if not items:
        return " []"
    return "".join(f"\n  - {_yaml_str(name)}" for name in items)


def _yaml_map(mapping: dict, fmt) -> str:
    """Nội dung sau ``tên_khoá:`` cho một dict: `` {}`` khi rỗng, ngược lại mỗi mục một dòng thụt 2 ô."""
    if not mapping:
        return " {}"
    rows = sorted(mapping.items(), key=lambda kv: kv[0].casefold())
    return "".join(f"\n  {_yaml_str(name)}: {fmt(value)}" for name, value in rows)


def render(cfg: Config) -> str:
    return _TEMPLATE.format(
        ship_name=_yaml_str(cfg.ship_name),
        skin_name=_yaml_str(cfg.skin_name),
        language=cfg.language,
        scale=f"{cfg.scale:g}",
        floating=str(cfg.floating).lower(),
        always_on_top=str(cfg.always_on_top).lower(),
        audio_volume=cfg.audio_volume,
        skin_voice=str(cfg.skin_voice).lower(),
        flipped=str(cfg.flipped).lower(),
        opacity=f"{cfg.opacity:g}",
        hover_hotkey=_yaml_str(cfg.hover_hotkey),
        idle_voice_interval=cfg.idle_voice_interval,
        idle_voice_unit=cfg.idle_voice_unit,
        interaction_counts=_yaml_map(cfg.interaction_counts, str),
        pending_gifts=_yaml_map(cfg.pending_gifts, lambda v: "[" + ", ".join(map(str, v)) + "]"),
        claimed_gifts=_yaml_map(cfg.claimed_gifts, lambda v: "[" + ", ".join(map(str, v)) + "]"),
        oathed_characters=_yaml_list(cfg.oathed_characters),
        focus_last_seconds=cfg.focus_last_seconds,
    )


def save(path: Path, cfg: Config) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".yaml.tmp")
    tmp.write_text(render(cfg), encoding="utf-8")
    tmp.replace(path)


def load(path: Path) -> Config:
    """Đọc config; nếu chưa có file thì tạo file mặc định."""
    if not path.exists():
        cfg = Config()
        try:
            save(path, cfg)
        except OSError as exc:  # thư mục chỉ đọc...
            log.warning("Không tạo được %s: %s", path, exc)
        return cfg
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8-sig"))
    except (OSError, yaml.YAMLError) as exc:
        log.warning("Không đọc được %s: %s", path, exc)
        return Config()
    return sanitize(raw)
