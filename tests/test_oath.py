"""Kiểm thử Nhẫn Tuyên Thệ: dữ liệu lưu trữ, nhận diện lời thoại sau kết hôn, hệ thống hạt, nội suy nhẫn bay về.

Thuần tính toán (không cần Qt). Chạy:  python -m tests.test_oath      hoặc      pytest
"""
from __future__ import annotations

import random
import tempfile
from pathlib import Path

from src import affinity as a
from src import config as cfgmod
from src.models import is_oath_skin, is_post_oath_event
from src.overlay_layout import RING_RETURN_S, Box, clamp_point, ease_out_cubic, lerp_point
from src.particles import (
    AMBIENT_FADE_S, AMBIENT_START_S, CEREMONY_S, GLOW_S, HEART, MAX_PARTICLES, PETAL, PETAL_COUNT, PETAL_SIZE,
    SPARKLE, SPARKLE_COUNT, Particle, ParticleSystem, ambient_gain, glow_curve,
)


def test_oathed_characters_config():
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "config.yaml"
        assert cfgmod.load(path).oathed_characters == []  # mặc định: chưa ai được trao nhẫn
        cfg = cfgmod.Config(oathed_characters=["Nagato", "Saint Louis", "Weird: Name"])
        cfgmod.save(path, cfg)
        assert cfgmod.load(path) == cfg  # khứ hồi đúng, kể cả tên có dấu hai chấm

        read = lambda text: (path.write_text(text, encoding="utf-8"), cfgmod.load(path))[1]  # noqa: E731
        # Trùng tên (không phân biệt hoa/thường), rỗng, khoảng trắng, sai kiểu -> làm sạch, giữ thứ tự
        assert read("oathed_characters: [Nagato, nagato, '', ' Belfast ']\n").oathed_characters == ["Nagato", "Belfast"]
        assert read("oathed_characters: Solo\n").oathed_characters == ["Solo"]
        assert read("oathed_characters: {a: 1}\n").oathed_characters == []
        assert read("oathed_characters:\n").oathed_characters == []
        assert read("ship_name: Belfast\n").oathed_characters == []  # config cũ chưa có khóa này vẫn chạy


def test_post_oath_events_and_pledge_never_locked():
    for event in ("Affinity (Love) (Oath)", "After Oath", "Married Idle", "Wedding Touch"):
        assert is_post_oath_event(event), event
    # Chính lời tuyên thệ nói ngay lúc trao nhẫn nên KHÔNG được khoá; thoại thường cũng không
    for event in ("Pledge", "Oath", "Vow", "Affinity (Love)", "Secretary (Touch)", "Login", ""):
        assert not is_post_oath_event(event), event
    assert is_oath_skin("Wedding") and not is_oath_skin("Default")


def test_oath_status_labels():
    assert a.oath_status_key(False, False) == "settings.oath_none"
    assert a.oath_status_key(True, False) == "settings.oath_done"
    assert a.oath_status_key(False, True) == "settings.oath_skin"
    assert a.oath_status_key(True, True) == "settings.oath_done_skin"
    assert a.build_status("Nagato", 150, False, [], True).oathed and not a.build_status("Nagato", 150, False).oathed
    assert a.LOVE_POINTS == 150 and a.tier_for_points(a.LOVE_POINTS) == a.LOVE  # điều kiện hiện nhẫn = đạt Love


def test_ceremony_particles_last_about_four_seconds():
    area = Box(24, 100, 300, 600)
    for seed in (1, 7, 42):
        ps = ParticleSystem(random.Random(seed))
        ps.burst(area, (170, 400), CEREMONY_S)  # đúng giá trị MascotWindow.start_ceremony truyền vào
        assert ps.alive
        t = peak = 0.0
        kinds: set[str] = set()
        while ps.alive and t < 6:
            ps.step(1 / 60)
            t += 1 / 60
            peak = max(peak, sum(1 for p in ps.items if p.delay <= 0))  # chỉ đếm hạt đã hiện
            kinds |= {p.kind for p in ps.items}
            assert len(ps.items) <= MAX_PARTICLES
        assert 3.5 <= t <= 4.0, (seed, t)  # đúng cỡ 3.5 - 4.0 giây
        assert kinds == {PETAL, HEART, SPARKLE} and peak > 60  # dày đặc: cánh hoa + trái tim + tia sáng cùng lúc
        assert not ps.alive and ps.items == []  # dọn sạch, không để hạt mồ côi


def test_particle_bounds_alpha_and_time_step():
    p = Particle(PETAL, 0, 0, 0, 0, life=1.0, size=5, color=(255, 255, 255))
    alphas = []
    for age in (0.0, 0.06, 0.12, 0.5, 0.8, 0.95, 1.0):
        p.age = age
        alphas.append(p.alpha)
    assert alphas[0] == 0 and alphas[3] == 1 and alphas[-1] == 0 and all(0 <= v <= 1 for v in alphas)

    ps = ParticleSystem(random.Random(2))
    for _ in range(1000):
        ps.trail(10, 10, 3)  # kéo nhẫn rất lâu cũng không nở vô hạn
    assert len(ps.items) == MAX_PARTICLES
    for _ in range(60):
        ps.step(1 / 60)
    assert not ps.alive, "vệt sáng phải tàn trong dưới 1 giây"

    ps = ParticleSystem(random.Random(3))
    ps.burst(Box(0, 0, 100, 100), (50, 50), CEREMONY_S)
    ps.step(5.0)  # máy treo / khung hình trễ: bước thời gian bị kẹp, hạt không "nhảy" cả đoạn
    assert ps._elapsed <= 0.1 + 1e-9
    ParticleSystem().step(1 / 60)  # chưa có gì: không lỗi


def test_ceremony_petals_sparkles_glow_and_timing():
    """Nghi thức trao nhẫn: 55-75 cánh hoa (12-24 px), 30-40 hạt sáng, hào quang 0.8 s, tổng 3.5-4.0 s."""
    assert 3.5 <= CEREMONY_S <= 4.0 and GLOW_S == 0.8
    area = Box(24, 120, 300, 600)
    for seed in range(40):
        ps = ParticleSystem(random.Random(seed))
        ps.burst(area, (170, 420), CEREMONY_S)
        kinds = {k: [p for p in ps.items if p.kind == k] for k in (PETAL, SPARKLE, HEART)}
        assert PETAL_COUNT[0] <= len(kinds[PETAL]) <= PETAL_COUNT[1] and (55, 75) == PETAL_COUNT
        assert SPARKLE_COUNT[0] <= len(kinds[SPARKLE]) <= SPARKLE_COUNT[1] and (30, 40) == SPARKLE_COUNT
        assert kinds[HEART] and len(ps.items) <= MAX_PARTICLES
        assert all(PETAL_SIZE[0] <= p.size <= PETAL_SIZE[1] and (12, 24) == PETAL_SIZE for p in kinds[PETAL])
        assert all(p.delay + p.life <= CEREMONY_S + 1e-9 for p in ps.items), "không hạt nào sống quá thời lượng"
        assert len({p.variant for p in kinds[PETAL]}) > 1, "cánh hoa có nhiều tông màu"
        assert ps.glow is not None and ps.glow[3] == 0.0  # vừa bắt đầu: hào quang chưa kịp sáng

        peak, t, glow_off_at = 0.0, 0.0, None
        while ps.alive and t < 10:
            ps.step(1 / 60)
            t += 1 / 60
            peak = max(peak, ps.glow[3] if ps.glow else 0.0)
            if glow_off_at is None and ps.glow is None:
                glow_off_at = t
        assert 3.5 <= t <= 4.0, (seed, t)  # tổng thời gian nghi thức
        assert peak > 0.9 and 0.75 <= glow_off_at <= 0.85, "hào quang bùng sáng rồi tắt trong ~0.8 s đầu"

    # Cánh hoa: bắn lên rồi chao lượn rơi chậm (vận tốc dọc tiến dần tới vận tốc rơi cuối, luôn hướng xuống)
    ps = ParticleSystem(random.Random(7))
    ps.burst(area, (170, 420), CEREMONY_S)
    launched = [p for p in ps.items if p.kind == PETAL and p.delay < 0.2 and p.vy < 0]
    assert len(launched) >= 20
    for _ in range(int(2.5 * 60)):
        ps.step(1 / 60)
    settled = [p for p in launched if not p.dead]
    assert settled and all(0 < p.vy <= p.fall + 1.0 for p in settled), "đã rơi chậm với vận tốc gần cuối"
    assert all(abs(p.vx) < 120 for p in settled)

    # Đường cong hào quang: nở dần, sáng vọt rồi mờ về 0 đúng 0.8 s
    assert glow_curve(0.0)[1] == 0.0 and glow_curve(GLOW_S)[1] == 0.0 and glow_curve(5.0)[1] == 0.0
    radii = [glow_curve(i * GLOW_S / 20)[0] for i in range(21)]
    assert radii == sorted(radii) and radii[0] < 0.3 and radii[-1] == 1.0
    assert glow_curve(0.1)[1] > 0.9 and glow_curve(0.7)[1] < glow_curve(0.4)[1]
    assert all(0.0 <= glow_curve(i / 100)[1] <= 1.0 for i in range(0, 100))

    # Hạt đang chờ (delay) chưa hiện: alpha = 0, rồi hiện dần
    waiting = Particle(PETAL, 0, 0, 0, 0, life=1.0, size=15, color=(255, 255, 255), delay=0.5)
    assert waiting.alpha == 0.0
    waiting.delay, waiting.age = 0.0, 0.5
    assert waiting.alpha > 0.9


def _run_ceremony(hold_at, release_at, seed=3, limit=60.0):
    """Chạy nghi thức: bật giữ ở ``hold_at`` giây, thả ở ``release_at`` giây; trả về (giây kết thúc, số hạt tối đa)."""
    ps = ParticleSystem(random.Random(seed))
    ps.burst(Box(24, 120, 300, 600), (170, 420), CEREMONY_S)
    t, peak, state = 0.0, 0, "idle"
    while t < limit:
        if state == "idle" and hold_at is not None and t >= hold_at:
            ps.set_hold(True)
            state = "held"
        if state == "held" and release_at is not None and t >= release_at:
            ps.set_hold(False)
            state = "released"
        ps.step(1 / 60)
        t += 1 / 60
        peak = max(peak, len(ps.items))
        if not ps.alive:
            return t, peak
    return None, peak


def test_ceremony_hold_lasts_until_voice_ends():
    """Giữ nghi thức theo giọng nói: kéo dài tới khi giọng hết (+ tàn êm), không bao giờ ngắn hơn 3.8 s."""
    end, _ = _run_ceremony(None, None)
    assert 3.5 <= end <= 4.0  # không giữ: như cũ
    end, _ = _run_ceremony(0.1, 2.1)  # giọng ngắn hơn 3.8 s: vẫn đủ 3.8 s, không bị cắt
    assert 3.5 <= end <= 4.0
    for voice_s in (5.0, 8.0, 14.0, 30.0):  # giọng dài: hiệu ứng chạy tới lúc giọng hết, rồi tàn trong < 1 s
        end, peak = _run_ceremony(0.1, voice_s)
        assert voice_s <= end <= voice_s + AMBIENT_FADE_S + 0.3, (voice_s, end)
        assert peak <= MAX_PARTICLES
    # Mưa duy trì không làm thay đổi phần mở màn đã duyệt: trước AMBIENT_START_S giống hệt bản không giữ
    assert ambient_gain(AMBIENT_START_S) > 1.0 and ambient_gain(10.0) == 1.0 and ambient_gain(100.0) == 1.0
    a, b = ParticleSystem(random.Random(5)), ParticleSystem(random.Random(5))
    for ps in (a, b):
        ps.burst(Box(24, 120, 300, 600), (170, 420), CEREMONY_S)
    b.set_hold(True)
    for _ in range(int(AMBIENT_START_S * 60) - 2):
        a.step(1 / 60)
        b.step(1 / 60)
    assert [(p.kind, p.x, p.y) for p in a.items] == [(p.kind, p.x, p.y) for p in b.items]
    assert not any(p.ambient for p in b.items)

    # Giữ mãi không thả (controller có chốt chặn 30 s): số hạt vẫn bị chặn; thả thì tắt hẳn trong ~1 s
    ps = ParticleSystem(random.Random(1))
    ps.burst(Box(24, 120, 300, 600), (170, 420), CEREMONY_S)
    ps.set_hold(True)
    for _ in range(60 * 40):
        ps.step(1 / 60)
        assert len(ps.items) <= MAX_PARTICLES
    assert ps.alive and ps.holding
    ps.set_hold(False)
    for _ in range(60 * 2):
        ps.step(1 / 60)
    assert not ps.alive and not ps.holding

    # Không có nghi thức (hoặc đã tắt hẳn): set_hold(True) bị bỏ qua, không "hồi sinh" hiệu ứng
    idle = ParticleSystem()
    idle.set_hold(True)
    assert not idle.holding and not idle.alive
    done = ParticleSystem(random.Random(1))
    done.burst(Box(24, 120, 300, 600), (170, 420), CEREMONY_S)
    while done.alive:
        done.step(1 / 60)
    done.set_hold(True)
    assert not done.holding and not done.alive
    cleared = ParticleSystem(random.Random(2))
    cleared.burst(Box(0, 0, 100, 100), (50, 50))
    cleared.set_hold(True)
    cleared.clear()
    assert not cleared.alive and not cleared.holding


def test_ring_return_interpolation():
    assert ease_out_cubic(0) == 0 and ease_out_cubic(1) == 1 and ease_out_cubic(5) == 1 and ease_out_cubic(-1) == 0
    steps = [ease_out_cubic(i / 20) for i in range(21)]
    assert steps == sorted(steps) and steps[10] > 0.5  # tăng đều, nhanh lúc đầu rồi chậm dần
    assert lerp_point((0, 0), (100, 50), 0) == (0, 0) and lerp_point((0, 0), (100, 50), 1) == (100, 50)
    # Khoảng cách tới đích giảm đơn điệu theo thời gian: nhẫn bay về mượt, không giật lùi
    dists = [abs(100 - lerp_point((0, 0), (100, 0), k / 30)[0]) for k in range(31)]
    assert dists == sorted(dists, reverse=True) and dists[-1] == 0
    assert 0.1 < RING_RETURN_S < 1.0
    assert clamp_point((-5, 900), 300, 600) == (0, 600) and clamp_point((150, 300), 300, 600, 19) == (150, 300)
    assert clamp_point((1, 1), 300, 600, 19) == (19, 19)


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("OK  ", name)
    print("Tất cả kiểm thử Nhẫn Tuyên Thệ đã qua.")
