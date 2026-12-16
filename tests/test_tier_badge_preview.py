"""T 级徽章测试显示（按钮 / 全局快捷键）回归测试。"""

from __future__ import annotations

import argparse
import os
import sys
import time

import pytest


os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

PREVIEW_SECONDS = 0.4


@pytest.fixture(scope="module")
def qapp():
    qt = pytest.importorskip("PySide6.QtWidgets")
    yield qt.QApplication.instance() or qt.QApplication([])


@pytest.fixture()
def isolated_home(monkeypatch, tmp_path):
    monkeypatch.setenv("LOL_HEX_HELPER_HOME", str(tmp_path))
    return tmp_path


def _controller(qapp, isolated_home):
    from src.config import load_settings
    from src.ui.app_ui import AppController

    args = argparse.Namespace(
        no_overlay=False, once=False, gui=True, resident=True,
        wait_client=30, wait_game=30, champ_timeout=5,
        scan_interval=0.25, stats_repository=None)
    return AppController(load_settings(), args)


def _spin(seconds: float) -> None:
    from PySide6 import QtCore, QtTest

    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        QtCore.QCoreApplication.processEvents()
        QtTest.QTest.qWait(20)


def test_main_window_has_tier_badge_test_button(qapp, isolated_home) -> None:
    from PySide6 import QtWidgets

    from src.ui.hotkeys import TIER_PREVIEW_HOTKEY_LABEL
    from src.ui.main_window import MainWindow

    clicked: list[int] = []
    window = MainWindow(
        on_settings=lambda: None,
        on_preview_overlay=lambda: None,
        on_reconnect=lambda: None,
        on_quit=lambda: None,
        on_debug=lambda: None,
        on_preview_tiers=lambda: clicked.append(1),
    )
    try:
        buttons = {b.text(): b for b in
                   window.findChildren(QtWidgets.QPushButton)}
        assert "测试 T 级徽章" in buttons
        assert TIER_PREVIEW_HOTKEY_LABEL in buttons["测试 T 级徽章"].toolTip()
        buttons["测试 T 级徽章"].click()
        assert clicked == [1]
    finally:
        window.set_force_quit()
        window.close()


def test_tier_badge_preview_shows_mock_badges_and_clears(qapp, isolated_home) -> None:
    from src.core.state_hub import HUB
    from src.overlay.manager import OverlayMode

    HUB.update(offers=[], overlay_visible=False, gameflow="InProgress",
               champ_select_current_tier=None, champ_select_bench_tiers=[])
    controller = _controller(qapp, isolated_home)
    try:
        assert controller.show_tier_badge_preview(PREVIEW_SECONDS) is True
        assert controller.overlay_mode is OverlayMode.PREVIEW
        assert controller._tier_badge_preview_active is True
        window = controller.overlay_window
        assert window is not None
        assert window._tier_current_badge.text() == "OP"
        assert not window._tier_current_badge.isHidden()
        bench = window._tier_bench_badges
        assert all(not badge.isHidden() for badge in bench)
        assert [badge.text() for badge in bench] == [
            "T1", "T2", "T3", "T4", "T5", "OP", "T1", "T2", "T3", "T4"]
        assert controller._last_overlay_payload == []

        # 测试显示期间，真实游戏的清理逻辑不能把它清掉
        controller.sync_overlay()
        assert not window._tier_current_badge.isHidden()
        assert controller._tier_badge_preview_active is True

        _spin(PREVIEW_SECONDS + 0.25)
        assert controller._tier_badge_preview_active is False
        assert controller.overlay_mode is OverlayMode.HIDDEN
        assert window._tier_current_badge.isHidden()
        assert all(badge.isHidden() for badge in bench)
    finally:
        controller.shutdown()


def test_tier_badge_preview_toggle_hides_and_shows_again(qapp, isolated_home) -> None:
    from src.core.state_hub import HUB
    from src.overlay.manager import OverlayMode

    HUB.update(offers=[], overlay_visible=False, gameflow="None",
               champ_select_current_tier=None, champ_select_bench_tiers=[])
    controller = _controller(qapp, isolated_home)
    try:
        assert controller.toggle_tier_badge_preview(PREVIEW_SECONDS) is True
        assert controller._tier_badge_preview_active is True
        window = controller.overlay_window
        assert not window._tier_current_badge.isHidden()

        assert controller.toggle_tier_badge_preview(PREVIEW_SECONDS) is True
        assert controller._tier_badge_preview_active is False
        assert controller.overlay_mode is OverlayMode.HIDDEN
        assert window._tier_current_badge.isHidden()

        assert controller.toggle_tier_badge_preview(PREVIEW_SECONDS) is True
        assert controller._tier_badge_preview_active is True
        assert not window._tier_current_badge.isHidden()
    finally:
        controller.shutdown()


def test_real_augment_select_interrupts_tier_badge_preview(qapp, isolated_home) -> None:
    from src.core.state_hub import HUB
    from src.overlay.manager import OverlayMode

    HUB.update(offers=[], overlay_visible=False, gameflow="InProgress",
               champ_select_current_tier=None, champ_select_bench_tiers=[])
    controller = _controller(qapp, isolated_home)
    try:
        controller.show_tier_badge_preview(5.0)
        window = controller.overlay_window
        real = [{"augment_id": 1077, "name_cn": "灵魂虹吸",
                 "performance": 97.24, "popular": 6.82, "recommended": True}]
        HUB.update(offers=real)
        controller.sync_overlay()
        assert controller.overlay_mode is OverlayMode.LIVE
        assert controller._tier_badge_preview_active is False
        assert window._tier_current_badge.isHidden()
        assert all(badge.isHidden() for badge in window._tier_bench_badges)
        assert controller._last_overlay_payload == real
    finally:
        HUB.update(offers=[], overlay_visible=False, gameflow="None")
        controller.shutdown()


@pytest.mark.skipif(sys.platform != "win32", reason="Windows 全局热键")
def test_windows_global_hotkey_dispatches_callback(qapp) -> None:
    import ctypes

    from src.ui.hotkeys import GlobalHotkey, WM_HOTKEY

    hits: list[int] = []
    hotkey = GlobalHotkey(lambda: hits.append(1), hotkey_id=0x4C49,
                          vk=0x78)             # F9，测试用独立 ID
    if not hotkey.register():
        pytest.skip("系统热键不可用或按键被占用")
    try:
        thread_id = ctypes.windll.kernel32.GetCurrentThreadId()
        posted = ctypes.windll.user32.PostThreadMessageW(
            thread_id, WM_HOTKEY, 0x4C49, 0)
        assert posted
        _spin(0.3)
        assert hits == [1]
    finally:
        hotkey.unregister()
    assert hotkey.registered is False


__all__: list[str] = []
