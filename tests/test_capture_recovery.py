"""常驻截图会话失步与前台门控回归测试。"""

from __future__ import annotations

from types import SimpleNamespace

import numpy as np

from src.ocr.card_reader import CardReader
from src.ocr.capture import ScreenCapture
from src.ocr.foreground import should_scan_foreground
from src.ocr.roi import build_roi_set


class _DummyScreenCapture:
    def __init__(self, width=2560, height=1440) -> None:
        self.monitors = [None, {"left": 0, "top": 0,
                                "width": width, "height": height}]
        self.closed = 0

    def close(self) -> None:
        self.closed += 1


def test_screen_capture_size_refreshes_after_resolution_change() -> None:
    capture = ScreenCapture()
    capture._sct = _DummyScreenCapture(1280, 720)
    assert capture.size == (1280, 720)

    capture._sct.monitors[1]["width"] = 2560
    capture._sct.monitors[1]["height"] = 1440
    assert capture.size == (2560, 1440)


def test_screen_capture_recovery_releases_stale_session() -> None:
    capture = ScreenCapture()
    dummy = _DummyScreenCapture()
    capture._sct = dummy
    assert capture.size == (2560, 1440)

    capture.recover_capture_session()

    assert dummy.closed == 1
    assert capture._sct is None
    assert capture._size is None


def test_foreground_gate_only_scans_league_game() -> None:
    assert should_scan_foreground("D:/Games/League of Legends.exe", True)
    assert not should_scan_foreground("C:/Program Files/Chrome/chrome.exe", True)
    assert not should_scan_foreground(None, True)
    assert should_scan_foreground("C:/Windows/explorer.exe", False)


class _BlackCapture:
    size = (2560, 1440)

    def __init__(self) -> None:
        self.recover_calls = 0

    def build_roi_set(self, count=3):
        return build_roi_set(*self.size, count=count)

    def grab_region(self, box):
        return np.zeros((box.height, box.width, 3), dtype=np.uint8)

    def recover_capture_session(self) -> None:
        self.recover_calls += 1


class _EmptyEngine:
    def recognize_texts(self, image, use_det=False):  # noqa: ARG002
        return []


class _NoMatchMatcher:
    def match(self, raw):  # noqa: ARG002
        return SimpleNamespace(augment_id=None, confidence=0.0, method="none")


def test_card_reader_recovers_capture_after_two_all_slot_misses() -> None:
    capture = _BlackCapture()
    tick = [0.0]
    reader = CardReader(
        capture, ocr_engine=_EmptyEngine(), matcher=_NoMatchMatcher(),
        min_slot_ocr_interval=0.0, clock=lambda: tick[0])

    reader.read_once()
    reader.read_once()
    assert capture.recover_calls == 0  # 第二帧先强制轮换布局
    assert reader.layout_count == 4
    tick[0] = 3.1
    reader.read_once()

    assert capture.recover_calls == 1
    assert reader._slot_hashes is None
    assert reader._layout_locked is False
