"""切出游戏再切回来后的扫描恢复回归测试。"""

from __future__ import annotations

import asyncio

import numpy as np
import pytest

from src.core.state_hub import StateHub
from src.data.augment_repository import AugmentRepository
from src.ocr.card_reader import (
    LAYOUT_PARTIAL_GRACE_SECONDS,
    CardReader,
)
from src.ocr.gate import (
    AUGMENT_SCAN_TIMEOUT,
    AugmentScanGate,
    BandFeature,
    ScanMode,
)
from src.ocr.matcher import AugmentMatcher
from src.ocr.roi import build_roi_set


class _Clock:
    def __init__(self, now: float = 0.0) -> None:
        self.now = now

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


def _gate(clock: _Clock) -> AugmentScanGate:
    return AugmentScanGate(scan_interval=0.25, watchdog_interval=0.35,
                           clock=clock)


def test_gate_pause_freezes_state_and_resume_immediately_rearms() -> None:
    clock = _Clock(100.0)
    gate = _gate(clock)
    gate.update_stage(2, clock.now)
    assert gate.mode(clock.now) is ScanMode.FAST

    gate.pause(clock.now)
    clock.advance(AUGMENT_SCAN_TIMEOUT * 5)
    assert gate.mode(clock.now) is ScanMode.WATCHDOG
    # 暂停期间桌面/其他窗口的静止画面不能驱动重开
    assert gate.observe(BandFeature(band_hash="browser", stable=True),
                        clock.now) is False

    gate.resume(clock.now)
    assert gate.mode(clock.now) is ScanMode.FAST
    assert gate.history[-1][1] == "FOREGROUND_RESUMED"
    assert gate.window_deadline == clock.now + AUGMENT_SCAN_TIMEOUT


def test_gate_resume_keeps_visible_offers_fast() -> None:
    clock = _Clock(10.0)
    gate = _gate(clock)
    gate.update_stage(1, clock.now)
    gate.note_offers(True, clock.now)
    gate.pause(clock.now)
    assert gate.mode(clock.now) is ScanMode.WATCHDOG
    clock.advance(30.0)
    gate.resume(clock.now)
    assert gate.offers_visible is True
    assert gate.mode(clock.now) is ScanMode.FAST


class _PartialTrapCapture:
    """3 卡画面，但 4 卡布局的第 1 个 ROI 也放了一个能命中的标题。"""

    def __init__(self) -> None:
        self.size = (2560, 1440)
        self.frame = np.zeros((1440, 2560, 3), dtype=np.uint8)
        roi3 = build_roi_set(2560, 1440, 3)
        for index, code in enumerate((1, 2, 3)):
            box = roi3.title_box(index)
            self.frame[box.top + 1, box.left + 1] = (10 * (index + 1), code, 0)
        # 4 卡布局的第一个 ROI 左上角再埋一个"玻璃大炮"标记：
        # 3 卡画面下用 4 卡 ROI 会只命中 slot0（部分命中陷阱）。
        roi4 = build_roi_set(2560, 1440, 4)
        box4 = roi4.title_box(0)
        self.frame[box4.top + 1, box4.left + 1] = (10, 1, 0)

    def build_roi_set(self, count: int = 3):
        return build_roi_set(*self.size, count=count)

    def grab_region(self, box):
        return self.frame[box.top:box.bottom, box.left:box.right].copy()


class _SlotEngine:
    """按标记像素返回海克斯名称；没有标记的槽返回空字符串。"""

    NAMES = {1: "玻璃大炮", 2: "最万用的瞄准镜", 3: "战争交响乐"}

    def recognize_texts(self, image, use_det=None):  # noqa: ARG002
        code = int(image[1, 1, 1])
        return [self.NAMES.get(code, "")]


def test_partial_match_on_wrong_layout_recovers_after_grace() -> None:
    """切回游戏后若布局被锁错：不能因一个槽碰巧命中而整局卡死。"""
    clock = _Clock(0.0)
    reader = CardReader(
        _PartialTrapCapture(), _SlotEngine(),
        AugmentMatcher(AugmentRepository().load()),
        interval=0.0, clock=clock)
    # 模拟门控/回退把布局锁在了错误的 4 卡上
    reader._switch_layout(4, "test")
    reader._layout_locked = True

    first = reader.read_once()
    assert first.readings[0].matched
    assert not first.complete

    offer = first
    for _ in range(20):
        clock.advance(0.25)
        offer = reader.read_once()
        if offer.complete:
            break
    assert clock.now - 0.25 >= LAYOUT_PARTIAL_GRACE_SECONDS
    assert reader.layout_count == 3
    assert offer.complete
    assert offer.signature == (1325, 1115, 1079)


def test_reset_slots_unlocks_stale_layout_for_visual_detection() -> None:
    from pathlib import Path

    screenshot = (Path(__file__).resolve().parents[1] / "research"
                  / "captures" / "augment_cards_fixture.png")
    if not screenshot.exists():
        pytest.skip("缺少真实 OCR 样本")
    pytest.importorskip("rapidocr_onnxruntime")
    from src.ocr.engine import OcrEngine
    from tests.test_card_reader import ReplayCapture

    engine = OcrEngine()
    if not engine.available:
        pytest.skip("RapidOCR 不可用")
    clock = _Clock(0.0)
    reader = CardReader(
        ReplayCapture(screenshot), engine,
        AugmentMatcher(AugmentRepository().load()),
        interval=0.0, clock=clock)
    reader._switch_layout(4, "stale")
    assert reader._layout_locked is True

    reader.reset_slots("游戏窗口回到前台")
    assert reader._layout_locked is False
    assert reader._layout_misses == 0
    assert reader._layout_partial_since is None

    clock.advance(0.25)
    offer = reader.read_once()
    # 视觉检测在首帧就识别出正确的 3 卡布局，不需要等两轮失败回退
    assert reader.layout_count == 3
    assert offer.complete


@pytest.fixture()
def isolated_home(monkeypatch, tmp_path):
    monkeypatch.setenv("LOL_HEX_HELPER_HOME", str(tmp_path))
    return tmp_path


class _RecorderHub(StateHub):
    def __init__(self) -> None:
        super().__init__()
        self.events: list[dict] = []

    def update(self, **fields):
        self.events.append(dict(fields))
        return super().update(**fields)


def test_play_one_game_pauses_all_probing_out_of_foreground_and_resumes_scan(
        monkeypatch, temp_database, isolated_home) -> None:
    """切出游戏时不能拿别的窗口做 probe；切回来后必须立刻恢复扫描并出推荐。"""
    from src import live
    from src.ocr import foreground
    from tests.session_harness import (
        FakeCardReader,
        FakeLiveClient,
        ScriptedLcuClient,
        install_fakes,
        make_args,
        seed_provider,
    )

    state = {"phase": "ChampSelect"}

    def phase_for(n: int) -> str:
        if n == 3 and state["phase"] == "ChampSelect":
            state["phase"] = "InProgress"
        return state["phase"]

    client = ScriptedLcuClient(phase_for=phase_for, champion_id=131)
    live_client = FakeLiveClient(available=True, champion_alias="Diana",
                                 champion_name="皎月女神", level=1)

    def on_read(call_index: int) -> None:
        state["phase"] = "Lobby"

    reader = FakeCardReader(script=lambda n: (2064, 1116, 1180),
                            on_read=on_read)
    installed = install_fakes(monkeypatch, client=client, live=live_client,
                              reader=reader)
    assert installed.reader is reader
    recorder = _RecorderHub()
    monkeypatch.setattr(live, "HUB", recorder)

    checks = {"n": 0}
    snap = {}

    def fake_is_foreground() -> bool:
        checks["n"] += 1
        n = checks["n"]
        if n == 4:
            live_client.level = 3       # 切出去期间升到 3 级（stage 1）
        if n <= 6:
            return False
        if "at_resume" not in snap:
            snap["at_resume"] = (reader.probe_calls, reader.read_calls)
        return True

    monkeypatch.setattr(foreground, "league_game_is_foreground",
                        fake_is_foreground)
    provider = seed_provider(temp_database)
    asyncio.run(live.play_one_game(
        live.Settings(),
        make_args(scan_interval=0.01, level_poll_interval=0.01,
                  watchdog_interval=0.01),
        client, provider, live.HubOverlay()))

    assert snap["at_resume"] == (0, 0), "不在前台时不允许 probe / OCR"
    assert reader.read_calls >= 1, "回到前台后必须恢复扫描"
    assert any(event.get("offers") for event in recorder.events), \
        "恢复扫描后必须重新显示海克斯推荐"


__all__: list[str] = []
