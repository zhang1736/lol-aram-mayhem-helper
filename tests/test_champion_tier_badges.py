"""选人英雄 T 级彩色徽章回归测试。"""

from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from src.overlay.tier_badges import (  # noqa: E402
    BENCH_BADGE_GAP_RATIO,
    BENCH_SLOT_COUNT,
    BENCH_SLOT_CENTERS_X,
    BENCH_SLOT_STEP_X,
    bench_tier_badge_size,
    bench_tier_badge_positions,
    current_tier_badge_size,
    tier_badge,
)


@pytest.mark.parametrize("tier,label,background", [
    (0, "OP", "#D43A3A"),
    (1, "T1", "#2F74D0"),
    (2, "T2", "#2E9D63"),
    (3, "T3", "#D8B431"),
    (4, "T4", "#777F8A"),
    (5, "T5", "#8A5A3B"),
    (None, "—", "#555B66"),
])
def test_tier_badge_colors_and_labels(tier, label, background) -> None:
    actual_background, _foreground, actual_label = tier_badge(tier)
    assert actual_background == background
    assert actual_label == label


def test_bench_badge_positions_keep_lcu_order() -> None:
    width, height = bench_tier_badge_size(1280, 720)
    positions = bench_tier_badge_positions(1280, 720, width, height)
    assert len(positions) == BENCH_SLOT_COUNT
    assert [left for left, _top in positions] == [
        362, 420, 479, 537, 596, 655, 713, 772, 831, 889,
    ]
    # 徽章中心必须落在截图的真实席位中心上（旧 67px 步长会逐格右偏）
    assert [left + width // 2 for left, _top in positions] == list(
        BENCH_SLOT_CENTERS_X)
    assert BENCH_SLOT_STEP_X == pytest.approx(527 / 9)
    assert all(current[0] < following[0]
               for current, following in zip(positions, positions[1:]))
    assert len({top for _left, top in positions}) == 1


def test_bench_badge_positions_scale_without_accumulating_drift() -> None:
    width, height = bench_tier_badge_size(2560, 1440)
    positions = bench_tier_badge_positions(2560, 1440, width, height)
    centers = [left + width // 2 for left, _top in positions]
    assert centers == [center * 2 for center in BENCH_SLOT_CENTERS_X]


def test_tier_badges_are_compact_and_scale_with_client_window() -> None:
    assert current_tier_badge_size(1280, 720) == (30, 19)
    assert current_tier_badge_size(2560, 1440) == (60, 38)
    assert bench_tier_badge_size(1280, 720) == (30, 19)
    assert bench_tier_badge_size(2560, 1440) == (60, 38)


@pytest.mark.parametrize("width,height", [(1280, 720), (1920, 1080), (2560, 1440)])
def test_bench_badge_gap_is_about_four_fifths_of_previous(width, height) -> None:
    """对齐真实席位后，相邻徽章的空白间隙约为修正前 37px 的 4/5。"""
    step = width * BENCH_SLOT_STEP_X / 1280
    new_width, _ = bench_tier_badge_size(width, height)
    old_gap = 37 * width / 1280
    new_gap = step - new_width
    assert new_gap == pytest.approx(old_gap * BENCH_BADGE_GAP_RATIO, abs=2.5)


def test_champion_tier_widgets_are_positioned_per_bench_slot(qapp) -> None:
    overlay_module = pytest.importorskip("src.overlay.window")
    window = overlay_module.OverlayWindow()
    try:
        current = {
            "champion_id": 121, "name_cn": "狂野女猎手",
            "tier": 0, "tier_label": "OP",
        }
        bench = [
            {"slot": 1, "champion_id": 4, "name_cn": "卡牌大师",
             "tier": 3, "tier_label": "T3"},
            {"slot": 3, "champion_id": 110, "name_cn": "惩戒之箭",
             "tier": 1, "tier_label": "T1"},
        ]
        window.set_champion_tiers(current, bench, "韩国 / 黄金及以下")

        assert window._tier_current_badge.text() == "OP"
        assert not window._tier_current_badge.isHidden()
        assert "狂野女猎手" in window._tier_current_badge.toolTip()
        assert window._tier_bench_badges[0].text() == "T3"
        assert window._tier_bench_badges[1].isHidden()
        assert window._tier_bench_badges[2].text() == "T1"
        assert not window._tier_bench_badges[2].isHidden()
        assert "惩戒之箭" in window._tier_bench_badges[2].toolTip()
        assert window._tier_bench_badges[0].x() < window._tier_bench_badges[2].x()

        window.set_champion_tiers(None, [])
        assert window._tier_current_badge.isHidden()
        assert all(badge.isHidden() for badge in window._tier_bench_badges)
    finally:
        window.close()


@pytest.fixture(scope="module")
def qapp():
    qt_widgets = pytest.importorskip("PySide6.QtWidgets")
    application = qt_widgets.QApplication.instance()
    if application is None:
        application = qt_widgets.QApplication([])
    return application


__all__: list[str] = []
