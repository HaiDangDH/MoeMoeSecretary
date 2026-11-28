"""Đa ngôn ngữ siêu nhẹ: chỉ là một từ điển, không tốn tài nguyên.

Mặc định là Tiếng Việt (``vi``), có thể chuyển sang English (``en``).
Lời thoại gốc của nhân vật lấy từ Wiki được giữ nguyên, không dịch.
"""
from __future__ import annotations

DEFAULT_LANGUAGE = "vi"
LANGUAGE_NAMES = {"vi": "Tiếng Việt", "en": "English"}

_STRINGS: dict[str, dict[str, str]] = {
    # ---- Menu ---------------------------------------------------------
    "menu.choose_ship": {"vi": "Chọn nhân vật...", "en": "Choose character..."},
    "menu.next_skin": {"vi": "Trang phục tiếp theo [J]", "en": "Next skin [J]"},
    "menu.prev_skin": {"vi": "Trang phục trước [K]", "en": "Previous skin [K]"},
    "menu.always_on_top": {"vi": "Luôn hiển thị trên cùng [T]", "en": "Always on top [T]"},
    "menu.floating": {"vi": "Hiệu ứng lơ lửng [F]", "en": "Floating effect [F]"},
    "menu.flip": {"vi": "Lật ngang nhân vật [S]", "en": "Flip horizontally [S]"},
    "menu.hover_mode": {
        "vi": "Chế độ Hover - chuột xuyên qua [{hotkey}]",
        "en": "Hover mode - click-through [{hotkey}]",
    },
    "menu.opacity": {"vi": "Độ trong suốt", "en": "Opacity"},
    "menu.idle_voice": {"vi": "Thoại khi rảnh", "en": "Idle voice"},
    "menu.idle_off": {"vi": "Tắt", "en": "Off"},
    "menu.language": {"vi": "Ngôn ngữ", "en": "Language"},
    "menu.open_data": {"vi": "Mở thư mục dữ liệu", "en": "Open data folder"},
    "menu.help": {"vi": "Trợ giúp", "en": "Help"},
    "menu.quit": {"vi": "Thoát", "en": "Quit"},
    "tray.tooltip": {"vi": "Moe Moe Secretary - {name}", "en": "Moe Moe Secretary - {name}"},
    # ---- Hộp thoại chọn nhân vật --------------------------------------
    "dialog.title": {"vi": "Chọn nhân vật", "en": "Choose character"},
    "dialog.label": {
        "vi": "Nhập tên tàu (ví dụ: Enterprise, Belfast, New Jersey):",
        "en": "Enter a ship name (e.g. Enterprise, Belfast, New Jersey):",
    },
    "dialog.ok": {"vi": "Đổi ngay", "en": "Switch"},
    "dialog.cancel": {"vi": "Hủy", "en": "Cancel"},
    # ---- Trạng thái / thông báo --------------------------------------
    "status.loading_ship": {
        "vi": "Đang tải dữ liệu của {name}...",
        "en": "Loading data for {name}...",
    },
    "status.loading_skin": {
        "vi": "Đang tải trang phục: {name}...",
        "en": "Loading skin: {name}...",
    },
    "status.skin_changed": {
        "vi": "Đã đổi sang trang phục: {name}",
        "en": "Switched to skin: {name}",
    },
    "status.single_skin": {
        "vi": "Nhân vật này chỉ có một trang phục.",
        "en": "This character only has one skin.",
    },
    "status.ship_not_found": {
        "vi": "Không tìm thấy nhân vật trên Wiki, vui lòng kiểm tra lại tên",
        "en": "Character not found on the Wiki, please check the name",
    },
    "status.network_error": {
        "vi": "Không kết nối được tới Wiki. Vui lòng kiểm tra mạng rồi thử lại.",
        "en": "Could not reach the Wiki. Please check your connection and try again.",
    },
    "status.access_blocked": {
        "vi": "Wiki từ chối truy cập (lỗi 403). Có thể Wiki đang chặn ứng dụng tự động; xem file moe_moe_secretary.log hoặc thử lại sau.",
        "en": "The Wiki refused access (error 403). It may be blocking automated clients; see moe_moe_secretary.log or try again later.",
    },
    "status.no_image": {
        "vi": "Không tìm thấy hình ảnh của {name} trên Wiki.",
        "en": "No image of {name} was found on the Wiki.",
    },
    "status.no_quotes": {
        "vi": "Nhân vật này chưa có câu thoại trên Wiki.",
        "en": "No quotes for this character on the Wiki yet.",
    },
    "status.ship_ready": {
        "vi": "{name} đã sẵn sàng!",
        "en": "{name} is ready!",
    },
    "status.on_top_on": {
        "vi": "Đã bật: luôn hiển thị trên cùng",
        "en": "Always on top: on",
    },
    "status.on_top_off": {
        "vi": "Đã tắt: luôn hiển thị trên cùng",
        "en": "Always on top: off",
    },
    "status.floating_on": {"vi": "Đã bật hiệu ứng lơ lửng", "en": "Floating effect: on"},
    "status.floating_off": {"vi": "Đã tắt hiệu ứng lơ lửng", "en": "Floating effect: off"},
    "status.flip_on": {"vi": "Đã lật ngang nhân vật", "en": "Character flipped"},
    "status.flip_off": {"vi": "Đã trả lại hướng ban đầu", "en": "Original direction restored"},
    "status.opacity_changed": {
        "vi": "Độ trong suốt: {percent}%",
        "en": "Opacity: {percent}%",
    },
    "status.hover_on": {
        "vi": "Hover Mode: BẬT - chuột xuyên qua nhân vật. Nhấn {hotkey} để tắt.",
        "en": "Hover mode: ON - clicks pass through the character. Press {hotkey} to turn it off.",
    },
    "status.hover_on_tray": {
        "vi": "Hover Mode: BẬT - chuột xuyên qua nhân vật. Tắt bằng menu ở icon khay hệ thống.",
        "en": "Hover mode: ON - clicks pass through the character. Turn it off from the tray icon menu.",
    },
    "status.hover_off": {
        "vi": "Hover Mode: TẮT - đã nhận chuột trở lại.",
        "en": "Hover mode: OFF - the character reacts to the mouse again.",
    },
    "status.hover_unavailable": {
        "vi": "Không bật được Hover Mode: không có phím tắt {hotkey} lẫn icon khay hệ thống để tắt lại.",
        "en": "Cannot enable hover mode: neither the {hotkey} hotkey nor a tray icon is available to turn it off.",
    },
    "status.hotkey_failed": {
        "vi": "Không đăng ký được phím tắt {hotkey} (có thể đã bị ứng dụng khác dùng). Hãy đổi hover_hotkey trong config.yaml.",
        "en": "Could not register the {hotkey} hotkey (it may be used by another app). Change hover_hotkey in config.yaml.",
    },
    "status.idle_changed": {
        "vi": "Thoại khi rảnh: mỗi {time} không tương tác.",
        "en": "Idle voice: after {time} without interaction.",
    },
    "status.idle_off": {"vi": "Đã tắt thoại khi rảnh.", "en": "Idle voice turned off."},
    # ---- Cửa sổ Trợ giúp -----------------------------------------------
    "help.title": {"vi": "Trợ giúp - Moe Moe Secretary", "en": "Help - Moe Moe Secretary"},
    "help.close": {"vi": "Đóng", "en": "Close"},
    "help.intro": {
        "vi": "Các thao tác với nhân vật trên màn hình:",
        "en": "How to interact with the character on your screen:",
    },
    "help.click.t": {"vi": "Click chuột trái (1 lần)", "en": "Left click (once)"},
    "help.click.d": {
        "vi": "Tương tác cơ bản: nhân vật nói một câu thoại ngẫu nhiên.",
        "en": "Basic interaction: the character says a random line.",
    },
    "help.multi.t": {"vi": "Click chuột trái 2 / 3 / 4 lần liên tiếp", "en": "Left click 2 / 3 / 4 times in a row"},
    "help.multi.d": {
        "vi": "Các lần click phải cách nhau dưới {gap} giây (chương trình chờ một nhịp để biết bạn click mấy lần). "
        "<b>2 lần</b>: thoại <b>Details</b>; <b>3 lần</b>: <b>Secretary (Touch)</b>; "
        "<b>4 lần</b>: <b>Secretary (Special Touch)</b>.",
        "en": "Clicks must be less than {gap} s apart (the app waits a beat to count them). "
        "<b>2 clicks</b>: <b>Details</b>; <b>3 clicks</b>: <b>Secretary (Touch)</b>; "
        "<b>4 clicks</b>: <b>Secretary (Special Touch)</b>.",
    },
    "help.love.t": {"vi": "Click chuột trái 5 lần liên tiếp", "en": "Left click 5 times in a row"},
    "help.love.d": {
        "vi": "Thoại <b>Affinity</b> theo điểm tương tác của nhân vật (mỗi lần click / nhấn giữ hợp lệ +1 điểm): "
        "<b>Stranger</b> 0 - 49, <b>Friendly</b> 50 - 99, <b>Like</b> 100 - 149, <b>Love</b> từ 150. "
        "Khi đang mặc <b>trang phục cưới (Oath Skin)</b> nhân vật luôn nói <b>Love</b>. Chạm mốc 50 / 100 / 150 sẽ có thông báo.",
        "en": "The <b>Affinity</b> line for the character's points (each valid click / hold gives +1): "
        "<b>Stranger</b> 0 - 49, <b>Friendly</b> 50 - 99, <b>Like</b> 100 - 149, <b>Love</b> 150+. "
        "While wearing the <b>wedding skin (Oath Skin)</b> the character always says <b>Love</b>. "
        "Reaching 50 / 100 / 150 shows a notification.",
    },
    "help.hold.t": {"vi": "Nhấn giữ chuột trái (> 1.5 giây)", "en": "Press and hold left button (> 1.5 s)"},
    "help.hold.d": {
        "vi": "Kích hoạt lời thoại <b>Pledge</b> - luôn dùng thoại của <b>trang phục mặc định</b>, "
        "bất kể nhân vật đang mặc bộ nào. Nhả chuột sau đó không tính là một cú click.",
        "en": "Triggers the <b>Pledge</b> line - always the one from the <b>default skin</b>, whatever "
        "outfit is being worn. Releasing afterwards does not count as a click.",
    },
    "help.drag.t": {"vi": "Nhấn giữ chuột trái + di chuyển", "en": "Hold left button + move"},
    "help.drag.d": {
        "vi": "Kéo thả để đổi vị trí hiển thị của nhân vật trên màn hình.",
        "en": "Drag to move the character around the screen.",
    },
    "help.gift.t": {"vi": "Hộp quà Present", "en": "Present box"},
    "help.gift.d": {
        "vi": "Mỗi <b>1000 điểm</b> tương tác (1000, 2000, 3000...) một hộp quà xuất hiện phía trên nhân vật. "
        "Click vào hộp quà để mở: nhân vật nói thoại <b>Present</b>. Hộp quà chưa mở được giữ lại cho tới khi bạn mở.",
        "en": "Every <b>1000 points</b> (1000, 2000, 3000...) a gift box appears above the character. "
        "Click it to open: the character says the <b>Present</b> line. Unopened gifts are kept until you open them.",
    },
    "help.ring.t": {"vi": "Nhẫn Tuyên Thệ (Promise Ring)", "en": "Promise Ring"},
    "help.ring.d": {
        "vi": "Khi đạt <b>150 điểm thân mật (Love)</b> trên trang phục thường, <b>nhấn giữ và kéo biểu tượng Nhẫn "
        "Tuyên Thệ</b> (hiện phía trên đầu, bên trái hộp quà) <b>thả vào nhân vật</b> để thực hiện nghi thức trao nhẫn: "
        "hiệu ứng cánh hoa, nhân vật nói <b>Pledge</b>. Thả ra ngoài nhân vật thì nhẫn tự bay về. Nhẫn chỉ trao một lần "
        "cho mỗi nhân vật (giữ nguyên khi đổi trang phục) và không hiện khi đang mặc Oath Skin. Muốn trải nghiệm lại: "
        "<b>Cài đặt</b> &rarr; Đặt lại điểm tương tác.",
        "en": "When you reach <b>150 affinity points (Love)</b> on a normal skin, <b>press, hold and drag the Promise Ring "
        "icon</b> (above the head, left of the gift box) <b>onto the character</b> to perform the ring ceremony: "
        "petal effects and the character says <b>Pledge</b>. Releasing outside the character makes the ring fly back. "
        "The ring is given once per character (kept across skins) and is not shown while wearing the Oath Skin. "
        "To redo it: <b>Settings</b> &rarr; Reset interaction points.",
    },
    "help.right.t": {"vi": "Click chuột phải", "en": "Right click"},
    "help.right.d": {
        "vi": "Mở menu nhanh: đổi nhân vật, đổi trang phục, <b>Focus Mode</b>, mở thư mục dữ liệu, <b>Cài đặt</b>, "
        "thoát. Kích thước, âm lượng, độ trong suốt, Hover Mode, thoại khi rảnh, ngôn ngữ... nằm trong "
        "<b>Cài đặt</b>. Menu này cũng có ở icon khay hệ thống.",
        "en": "Opens the quick menu: change character, change skin, <b>Focus Mode</b>, open data folder, "
        "<b>Settings</b>, quit. Size, volume, opacity, Hover Mode, idle voice, language... are in "
        "<b>Settings</b>. The same menu is available from the system tray icon.",
    },
    "help.hover.t": {"vi": "Phím tắt Hover Mode: {hotkey}", "en": "Hover Mode hotkey: {hotkey}"},
    "help.hover.d": {
        "vi": "Bật/tắt chế độ xuyên thấu chuột (chuột đi xuyên qua nhân vật xuống ứng dụng bên dưới). "
        "Nhân vật nói <b>Start mission</b> khi bật và <b>Return from mission</b> khi tắt. "
        "Phím hoạt động ở mọi ứng dụng; đổi trong <b>Cài đặt</b> (gán một phím, tổ hợp phím, hoặc nút chuột "
        "giữa / Mouse 4 / Mouse 5).",
        "en": "Toggles click-through mode (the mouse passes through the character to the app below). "
        "The character says <b>Start mission</b> when turned on and <b>Return from mission</b> when "
        "turned off. The key works in any app; change it in <b>Settings</b> (a key, a combination, or the "
        "middle / Mouse 4 / Mouse 5 button).",
    },
    "help.focus.t": {"vi": "Focus Mode", "en": "Focus Mode"},
    "help.focus.d": {
        "vi": "Chuột phải &rarr; <b>Focus Mode</b>, đặt giờ : phút : giây rồi Bắt đầu. Nhân vật tự bật Hover Mode, "
        "hiện khung <b>đếm ngược</b> phía trên đầu; trong lúc đó phím tắt Hover bị khóa. Hết giờ nhân vật báo "
        "hoàn thành và trả chuột lại. Muốn dừng sớm: chuột phải vào icon khay hệ thống &rarr; <b>Hủy Focus Mode</b>.",
        "en": "Right click &rarr; <b>Focus Mode</b>, set hours : minutes : seconds and Start. The character turns "
        "Hover Mode on and shows a <b>countdown</b> above its head; the Hover hotkey is locked meanwhile. When "
        "time is up it announces completion and gives the mouse back. To stop early: right-click the tray icon "
        "&rarr; <b>Cancel Focus Mode</b>.",
    },
    "help.idle.t": {"vi": "Tự động nói khi rảnh", "en": "Automatic idle voice"},
    "help.idle.d": {
        "vi": "Sau <b>{time}</b> không tương tác, nhân vật tự nói lần lượt <b>Task</b>, <b>Mail</b>, "
        "<b>Commission</b> rồi lặp lại. Mọi thao tác (click, kéo, đổi trang phục, đổi nhân vật, "
        "Hover Mode...) đều đếm lại từ đầu. Chỉnh trong <b>Cài đặt</b>.",
        "en": "After <b>{time}</b> without interaction, the character says <b>Task</b>, <b>Mail</b>, "
        "<b>Commission</b> in turn, then repeats. Any interaction (click, drag, changing skin or "
        "character, Hover Mode...) restarts the countdown. Adjust it in <b>Settings</b>.",
    },
    "help.idle.off": {
        "vi": "Đang <b>tắt</b>. Bật trong <b>Cài đặt</b> (mục thoại khi rảnh).",
        "en": "Currently <b>off</b>. Turn it on in <b>Settings</b> (idle voice).",
    },
    "help.keys.t": {"vi": "Phím và chuột giữa", "en": "Keys and middle button"},
    "help.keys.d": {
        "vi": "Khi cửa sổ nhân vật đang được chọn: <b>J / K</b> đổi trang phục, <b>T</b> luôn trên cùng, "
        "<b>S</b> lật ngang, <b>F</b> lơ lửng, <b>Esc</b> hoặc <b>click chuột giữa</b> để thoát.",
        "en": "While the character window is focused: <b>J / K</b> change skin, <b>T</b> always on top, "
        "<b>S</b> flip, <b>F</b> floating, <b>Esc</b> or <b>middle click</b> to quit.",
    },
    # ---- Menu / khay ---------------------------------------------------------
    "menu.focus": {"vi": "Focus Mode...", "en": "Focus Mode..."},
    "menu.focus_cancel": {"vi": "Hủy Focus Mode", "en": "Cancel Focus Mode"},
    "menu.settings": {"vi": "Cài đặt...", "en": "Settings..."},
    "tray.tooltip_focus": {"vi": "{name} - Focus còn {time}", "en": "{name} - Focus {time} left"},
    # ---- Cửa sổ Cài đặt ------------------------------------------------------
    "settings.title": {"vi": "Cài đặt - Moe Moe Secretary", "en": "Settings - Moe Moe Secretary"},
    "settings.group_display": {"vi": "Hiển thị và âm thanh", "en": "Display and sound"},
    "settings.scale": {"vi": "Kích thước nhân vật", "en": "Character size"},
    "settings.volume": {"vi": "Âm lượng giọng nói", "en": "Voice volume"},
    "settings.group_modes": {"vi": "Chế độ và phím tắt", "en": "Modes and hotkeys"},
    "settings.hover": {"vi": "Hover Mode (chuột xuyên qua nhân vật)", "en": "Hover Mode (mouse passes through)"},
    "settings.hover_locked": {
        "vi": "Đang khóa vì Focus Mode đang chạy.",
        "en": "Locked while Focus Mode is running.",
    },
    "settings.bind_label": {"vi": "Phím / nút chuột bật-tắt Hover Mode", "en": "Hover Mode key / mouse button"},
    "settings.bind_waiting": {"vi": "Hãy nhấn phím hoặc nút chuột...", "en": "Press a key or mouse button..."},
    "settings.bind_none": {"vi": "(chưa gán)", "en": "(not set)"},
    "settings.bind_risky_key": {
        "vi": "Lưu ý: phím {hotkey} sẽ bị chiếm ở MỌI ứng dụng (không dùng để gõ / thao tác được nữa) khi chương trình đang chạy.",
        "en": "Note: the {hotkey} key will be captured in EVERY app (it will stop working normally) while this program runs.",
    },
    "settings.bind_risky_mouse": {
        "vi": "Lưu ý: nút {button} chỉ được lắng nghe, không bị chặn - nó vẫn hoạt động ở ứng dụng khác "
        "(ví dụ Back / Forward, dán bằng nút giữa) nên có thể vừa bật/tắt Hover Mode vừa kích hoạt chức năng đó.",
        "en": "Note: the {button} button is only listened to, never blocked - it still works in other apps "
        "(e.g. Back / Forward, middle-click paste), so it may toggle Hover Mode and trigger that action too.",
    },
    "settings.idle": {"vi": "Thoại khi rảnh (0 = tắt)", "en": "Idle voice (0 = off)"},
    "settings.unit_minute": {"vi": "Phút", "en": "Minutes"},
    "settings.unit_second": {"vi": "Giây", "en": "Seconds"},
    "settings.apply": {"vi": "Áp dụng", "en": "Apply"},
    "settings.applied": {"vi": "Đã áp dụng ✓", "en": "Applied ✓"},
    "settings.help": {"vi": "Hướng dẫn sử dụng", "en": "User guide"},
    "settings.group_status": {"vi": "Nhân vật hiện tại", "en": "Current character"},
    "settings.status_none": {"vi": "Chưa có nhân vật nào được tải.", "en": "No character loaded yet."},
    "settings.points": {"vi": "Điểm tương tác của {name}: {points}", "en": "{name}'s interaction points: {points}"},
    "settings.tier": {"vi": "Cấp thân mật đang áp dụng: {tier}", "en": "Affinity level in use: {tier}"},
    "settings.next_gift": {"vi": "Mốc hộp quà kế tiếp: {milestone} điểm", "en": "Next gift milestone: {milestone} points"},
    "settings.gift_waiting": {
        "vi": "Đang có {count} hộp quà chờ mở (bấm vào hộp quà trên đầu nhân vật).",
        "en": "{count} gift box(es) waiting (click the box above the character).",
    },
    "settings.reset": {"vi": "Đặt lại điểm tương tác nhân vật này", "en": "Reset this character's interaction points"},
    "settings.reset_title": {"vi": "Xác nhận đặt lại", "en": "Confirm reset"},
    "settings.reset_confirm": {
        "vi": "Đặt lại điểm tương tác của {name} về 0, xóa lịch sử hộp quà và gỡ trạng thái đã trao nhẫn của nhân vật này?\n"
        "(Bạn có thể trải nghiệm lại nghi thức trao Nhẫn Tuyên Thệ khi đủ 150 điểm.)\nThao tác này không hoàn tác được.",
        "en": "Reset {name}'s interaction points to 0, clear the gift history and remove the ring from this character?\n"
        "(You can redo the Promise Ring ceremony once 150 points are reached again.)\nThis cannot be undone.",
    },
    "settings.oath_status": {"vi": "Trạng thái Tuyên thệ: {status}", "en": "Oath status: {status}"},
    "settings.oath_none": {"vi": "Chưa trao nhẫn", "en": "No ring given yet"},
    "settings.oath_done": {"vi": "Đã trao nhẫn 💍", "en": "Ring given 💍"},
    "settings.oath_skin": {"vi": "Đang mặc Oath Skin", "en": "Wearing the Oath Skin"},
    "settings.oath_done_skin": {"vi": "Đã trao nhẫn 💍 (đang mặc Oath Skin)", "en": "Ring given 💍 (wearing the Oath Skin)"},
    # ---- Focus Mode ----------------------------------------------------------
    "focus.title": {"vi": "Focus Mode", "en": "Focus Mode"},
    "focus.intro": {
        "vi": "Đặt thời gian tập trung. Trong lúc đó chuột sẽ xuyên qua nhân vật và có khung đếm ngược phía trên đầu.",
        "en": "Set your focus time. Meanwhile the mouse passes through the character and a countdown is shown above its head.",
    },
    "focus.hours": {"vi": "giờ", "en": "h"},
    "focus.minutes": {"vi": "phút", "en": "min"},
    "focus.seconds": {"vi": "giây", "en": "s"},
    "focus.start": {"vi": "Bắt đầu", "en": "Start"},
    "focus.cancel": {"vi": "Hủy", "en": "Cancel"},
    "focus.confirm_title": {"vi": "Hủy Focus Mode", "en": "Cancel Focus Mode"},
    "focus.confirm_text": {
        "vi": "Bạn có chắc muốn hủy Focus Mode đang chạy không?",
        "en": "Are you sure you want to cancel the running Focus Mode?",
    },
    "focus.no_tray": {
        "vi": "Không thể bắt đầu Focus Mode vì máy không có khay hệ thống để hủy giữa chừng.",
        "en": "Cannot start Focus Mode: there is no system tray icon to cancel it from.",
    },
    # ---- Thông báo ---------------------------------------------------------------
    "status.affinity_up": {
        "vi": "Mức độ thân mật với {name} đã đạt {level}!",
        "en": "Affinity with {name} reached {level}!",
    },
    "status.gift_new": {
        "vi": "Có quà tặng cho {name}",
        "en": "There is a gift for {name}",
    },
    "status.gift_opened": {
        "vi": "Đã mở hộp quà mốc {milestone} điểm của {name}!",
        "en": "Opened {name}'s {milestone}-point gift!",
    },
    "status.reset_done": {
        "vi": "Đã đặt lại điểm tương tác của {name}.",
        "en": "{name}'s interaction points were reset.",
    },
    "status.oath_done": {
        "vi": "Đã trao Nhẫn Tuyên Thệ cho {name}!",
        "en": "Promise Ring given to {name}!",
    },
    "status.ring_available": {
        "vi": "Nhẫn Tuyên Thệ đã xuất hiện! Kéo nó thả vào {name}.",
        "en": "The Promise Ring has appeared! Drag it onto {name}.",
    },
    "status.focus_started": {
        "vi": "Bắt đầu Focus Mode: {time}. Chúc bạn tập trung!",
        "en": "Focus Mode started: {time}. Stay focused!",
    },
    "status.focus_done": {
        "vi": "Hoàn thành Focus Mode ({time})! Làm tốt lắm, Chỉ huy.",
        "en": "Focus Mode complete ({time})! Well done, Commander.",
    },
    "status.focus_cancelled": {"vi": "Đã hủy Focus Mode.", "en": "Focus Mode cancelled."},
    "status.focus_locked": {
        "vi": "Hover Mode đang bị khóa vì Focus Mode chưa kết thúc.",
        "en": "Hover Mode is locked until Focus Mode ends.",
    },
    "status.bind_failed": {
        "vi": "Không đăng ký được {hotkey}; giữ nguyên {old}.",
        "en": "Could not register {hotkey}; keeping {old}.",
    },
    "status.bind_changed": {"vi": "Đã gán {hotkey} cho Hover Mode.", "en": "{hotkey} is now the Hover Mode key."},
    # ---- Đơn vị thời gian --------------------------------------------
    "unit.hour": {"vi": "{n} giờ", "en": "{n} h"},
    "unit.minute": {"vi": "{n} phút", "en": "{n} min"},
    "unit.second": {"vi": "{n} giây", "en": "{n} s"},
    "status.language_changed": {
        "vi": "Đã chuyển sang Tiếng Việt",
        "en": "Language switched to English",
    },
    "status.config_reloaded": {
        "vi": "Đã áp dụng cấu hình mới",
        "en": "New configuration applied",
    },
}


class _State:
    language = DEFAULT_LANGUAGE


def set_language(lang: str) -> None:
    _State.language = lang if lang in LANGUAGE_NAMES else DEFAULT_LANGUAGE


def get_language() -> str:
    return _State.language


def tr(key: str, **kwargs) -> str:
    """Dịch một khóa sang ngôn ngữ hiện tại (thiếu bản dịch -> rơi về Tiếng Việt)."""
    entry = _STRINGS.get(key)
    if entry is None:
        return key
    text = entry.get(_State.language) or entry.get(DEFAULT_LANGUAGE) or key
    return text.format(**kwargs) if kwargs else text


def format_duration(seconds: int) -> str:
    """Số giây -> chuỗi dễ đọc theo ngôn ngữ hiện tại: 300 -> "5 phút", 90 -> "90 giây", 7200 -> "2 giờ"."""
    if seconds >= 3600 and seconds % 3600 == 0:
        return tr("unit.hour", n=seconds // 3600)
    if seconds >= 60 and seconds % 60 == 0:
        return tr("unit.minute", n=seconds // 60)
    return tr("unit.second", n=seconds)
