"""Kiểm thử điểm tương tác / bậc Affinity / hộp quà / bố cục cửa sổ / thời gian Focus (thuần tính toán, không cần Qt).

Chạy:  python -m tests.test_affinity      hoặc      pytest
"""
from __future__ import annotations

import itertools

from src import affinity as a
from src.overlay_layout import FLOAT_MAX_AMP, FLOAT_PAD, ICON_BOB, TOP_PAD, Box, compute_layout, float_pad_for
from src.timeutil import format_hms, join_hms, remaining_seconds, split_hms


def test_tier_thresholds():
    expected = {0: a.STRANGER, 49: a.STRANGER, 50: a.FRIENDLY, 99: a.FRIENDLY, 100: a.LIKE, 149: a.LIKE, 150: a.LOVE, 5000: a.LOVE}
    for points, tier in expected.items():
        assert a.tier_for_points(points) == tier, points
        assert a.effective_tier(points, oath_skin=False) == tier
    # Trang phục cưới luôn là Love, kể cả 0 điểm
    assert all(a.effective_tier(p, oath_skin=True) == a.LOVE for p in (0, 10, 49, 149))
    assert a.tier_label(10, False) == "Stranger" and a.tier_label(120, False) == "Like"
    assert a.tier_label(0, True) == "Love (Oath Skin)"
    # Mỗi bậc có đúng một tên mục thoại, khớp với tên trên Wiki
    assert a.TIER_VOICES[a.LOVE] == ("Affinity (Love)",) and a.TIER_VOICES[a.STRANGER] == ("Affinity (Stranger)",)


def test_milestones_and_gifts():
    assert [p for p in range(0, 400) if a.milestone_reached(p)] == [50, 100, 150]
    assert a.milestone_text(50) == "Friendly (50)" and a.milestone_text(100) == "Like (100)" and a.milestone_text(150) == "Love (150)"
    assert [p for p in range(0, 5001) if a.gift_milestone(p)] == [1000, 2000, 3000, 4000, 5000]
    assert a.gift_milestone(0) is None and a.gift_milestone(999) is None and a.gift_milestone(1001) is None
    assert [a.next_gift_milestone(p) for p in (0, 1, 999, 1000, 1500, 1999, 2000)] == [1000, 1000, 1000, 2000, 2000, 2000, 3000]


def test_character_status():
    st = a.build_status("Nagato", 1234, False, [1000])
    assert (st.ship_name, st.points, st.tier, st.oath_skin, st.next_gift, st.pending) == ("Nagato", 1234, a.LOVE, False, 2000, (1000,))
    st = a.build_status("Nagato", 20, True)
    assert st.tier == a.LOVE and st.oath_skin and st.pending == () and st.next_gift == 1000
    assert a.CharacterStatus().ship_name == "" and a.CharacterStatus().tier == a.STRANGER


def test_overlay_layout_invariants():
    for sw, sh in ((60, 120), (120, 240), (300, 600), (450, 900), (900, 1800)):
        amp = min(FLOAT_MAX_AMP, max(3.0, sh * 0.01))  # biên độ lơ lửng thực tế của MascotWindow
        sizes = set()
        for icons, countdown in itertools.product([(), ("gift",), ("ring",), ("ring", "gift")], (False, True)):
            lay = compute_layout(sw, sh, amp, icons, countdown)
            sizes.add((lay.width, lay.height, lay.sprite))
            boxes = list(lay.icons.values()) + ([lay.countdown] if lay.countdown else [])
            for box in boxes:  # không bị cắt mép, nằm trên đầu nhân vật
                assert box.x >= 0 and box.right <= lay.width and box.y >= ICON_BOB - 0.01 and box.bottom <= lay.sprite.y
            for left, right in itertools.combinations(lay.icons.values(), 2):
                assert not left.intersects(right)  # nhẫn và hộp quà không đè nhau
            if lay.countdown and lay.icons:  # khung đếm ngược (kể cả mũi nhọn) không đè biểu tượng (kể cả khi nhấp nhô)
                assert all(ic.y - ICON_BOB >= lay.tail_tip[1] for ic in lay.icons.values())
            if len(lay.icons) == 2:
                assert lay.icons["ring"].right < lay.icons["gift"].x  # nhẫn lệch trái, hộp quà lệch phải
            if len(lay.icons) == 1:
                only = next(iter(lay.icons.values()))
                assert abs(only.x + only.w / 2 - lay.width / 2) < 1e-9  # một mình thì ở giữa
            assert lay.sprite.y - amp >= 0 and lay.sprite.bottom + amp <= lay.height  # lơ lửng không bị cắt
            # đệm trong suốt chừa sẵn ±16 px trên và dưới để nhân vật dao động mà KHÔNG phải move() cửa sổ
            assert lay.float_pad >= FLOAT_PAD == 16
            assert lay.sprite.y - lay.float_pad == TOP_PAD and lay.height - lay.sprite.bottom == lay.float_pad
            assert 0 <= lay.used_top < lay.sprite.y
        assert len(sizes) == 1, "kích thước cửa sổ không được đổi khi biểu tượng hiện / ẩn"
    assert TOP_PAD > 0 and float_pad_for(1.0) == FLOAT_PAD and float_pad_for(40.0) == 42  # biên độ lớn -> đệm rộng hơn
    assert FLOAT_MAX_AMP < FLOAT_PAD
    assert Box(0, 0, 10, 10).contains(0, 0) and not Box(0, 0, 10, 10).contains(10, 5)


def test_focus_time_helpers():
    assert format_hms(0) == "00:00:00" and format_hms(3725) == "01:02:05" and format_hms(10**9) == "23:59:59"
    assert split_hms(3725) == (1, 2, 5) and join_hms(1, 2, 5) == 3725 and split_hms(-5) == (0, 0, 0)
    # Làm tròn lên; hết giờ thì 0; đồng hồ nhảy vọt (máy ngủ) vẫn về 0 chứ không âm
    assert remaining_seconds(105.2, 100.0) == 6 and remaining_seconds(100.0, 100.0) == 0
    assert remaining_seconds(99.0, 100.0) == 0 and remaining_seconds(100.01, 100.0) == 1 and remaining_seconds(160.0, 100.0) == 60


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("OK  ", name)
    print("Tất cả kiểm thử Affinity đã qua.")
