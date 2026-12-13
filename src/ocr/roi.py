"""三卡 / 四卡 ROI 与分辨率缩放。

基准分辨率 2560x1440。实测依据（Day 3 截图；仓库内保留的是脱敏卡片样本）：
    三张卡的名称中心 x = 798 / 1288 / 1778，间距精确 490
    四张卡（新乐队效果）的中心 x = 515 / 1032 / 1550 / 2066
    名称文字像素落在 y 576..610
    只裁名称行（y 566..616）时三张卡全部 exact 1.000；
    若带上下方「综合 / 伤害 / 伤害速度」标签行（y 555..630）则 1079 匹配失败。

因此 TITLE_ROI 只覆盖名称行，绝不 OCR 整张卡。
"""

from __future__ import annotations

from dataclasses import dataclass

BASE_WIDTH = 2560
BASE_HEIGHT = 1440

#: 卡片中心（基准分辨率）
CARD_CENTERS_X = (798, 1288, 1778)
CARD_CENTERS_BY_COUNT: dict[int, tuple[int, ...]] = {
    3: CARD_CENTERS_X,
    4: (515, 1032, 1550, 2066),
}
SUPPORTED_SLOT_COUNTS = (3, 4)

#: 名称行 ROI（基准分辨率）：x 中心 ±215，y 562..620
TITLE_HALF_WIDTH = 215
TITLE_TOP = 562
TITLE_BOTTOM = 620

#: 整张卡的范围（用于 Overlay 定位，不做 OCR）
CARD_HALF_WIDTH = 245
CARD_HALF_WIDTH_BY_COUNT = {3: 245, 4: 234}
CARD_TOP = 470
CARD_BOTTOM = 700

#: 支持的分辨率（第一版）
SUPPORTED_RESOLUTIONS = ((1920, 1080), (2560, 1440), (3840, 2160))


@dataclass(frozen=True)
class Box:
    left: int
    top: int
    width: int
    height: int

    @property
    def right(self) -> int:
        return self.left + self.width

    @property
    def bottom(self) -> int:
        return self.top + self.height

    def as_tuple(self) -> tuple[int, int, int, int]:
        return (self.left, self.top, self.width, self.height)


@dataclass(frozen=True)
class RoiSet:
    """一组随分辨率缩放后的 ROI。"""

    screen_width: int
    screen_height: int
    scale_x: float
    scale_y: float
    title_boxes: tuple[Box, ...]
    card_boxes: tuple[Box, ...]

    @property
    def slot_count(self) -> int:
        return len(self.title_boxes)

    def title_box(self, index: int) -> Box:
        """index: 0/1/2 -> CARD_1/CARD_2/CARD_3。"""
        return self.title_boxes[index]

    def card_box(self, index: int) -> Box:
        return self.card_boxes[index]

    def capture_bounds(self) -> Box:
        """当前全部名称行 ROI 的最小外接范围（用于 mss 一次截取）。"""
        left = min(b.left for b in self.title_boxes)
        top = min(b.top for b in self.title_boxes)
        right = max(b.right for b in self.title_boxes)
        bottom = max(b.bottom for b in self.title_boxes)
        return Box(left, top, right - left, bottom - top)


def compute_scale(width: int, height: int) -> tuple[float, float]:
    return width / BASE_WIDTH, height / BASE_HEIGHT


def _scale_box(left: float, top: float, right: float, bottom: float,
               scale_x: float, scale_y: float,
               screen_width: int, screen_height: int) -> Box:
    box_left = max(0, int(round(left * scale_x)))
    box_top = max(0, int(round(top * scale_y)))
    box_right = min(screen_width, int(round(right * scale_x)))
    box_bottom = min(screen_height, int(round(bottom * scale_y)))
    return Box(box_left, box_top,
               max(1, box_right - box_left), max(1, box_bottom - box_top))


def build_roi_set(width: int, height: int, count: int = 3) -> RoiSet:
    """按当前分辨率生成 3/4 张卡的 ROI。"""
    centers = CARD_CENTERS_BY_COUNT.get(int(count))
    if centers is None:
        raise ValueError("不支持的卡牌数量: %s" % count)
    scale_x, scale_y = compute_scale(width, height)
    card_half_width = CARD_HALF_WIDTH_BY_COUNT[count]

    title_boxes = []
    card_boxes = []
    for center in centers:
        title_boxes.append(_scale_box(
            center - TITLE_HALF_WIDTH, TITLE_TOP,
            center + TITLE_HALF_WIDTH, TITLE_BOTTOM,
            scale_x, scale_y, width, height))
        card_boxes.append(_scale_box(
            center - card_half_width, CARD_TOP,
            center + card_half_width, CARD_BOTTOM,
            scale_x, scale_y, width, height))

    return RoiSet(
        screen_width=width,
        screen_height=height,
        scale_x=scale_x,
        scale_y=scale_y,
        title_boxes=tuple(title_boxes),
        card_boxes=tuple(card_boxes),
    )


def build_layout_probe_bounds(width: int, height: int) -> Box:
    """同时覆盖三卡与四卡候选中心，用于一次性判断布局。"""
    boxes = [build_roi_set(width, height, count).capture_bounds()
             for count in SUPPORTED_SLOT_COUNTS]
    left = min(box.left for box in boxes)
    top = min(box.top for box in boxes)
    right = max(box.right for box in boxes)
    bottom = max(box.bottom for box in boxes)
    return Box(left, top, right - left, bottom - top)


def layout_scores(frame, width: int, height: int) -> dict[int, float]:
    """给 3/4 卡候选布局打廉价视觉分。

    每张卡取当前名称 ROI 的高亮像素比例和边缘比例，整组取最小卡槽分。
    只要任一卡槽没有名称，分数就会很低，避免动画中间帧误切换布局。
    """
    try:
        import cv2
        import numpy as np
    except ImportError:
        return {}
    probe = build_layout_probe_bounds(width, height)
    scores: dict[int, float] = {}
    for count in SUPPORTED_SLOT_COUNTS:
        roi = build_roi_set(width, height, count)
        slot_scores = []
        for box in roi.title_boxes:
            top = box.top - probe.top
            left = box.left - probe.left
            image = frame[top:top + box.height, left:left + box.width]
            if image is None or image.size == 0:
                slot_scores.append(0.0)
                continue
            gray = cv2.cvtColor(np.asarray(image), cv2.COLOR_RGB2GRAY)
            bright = float((gray > 170).mean())
            edge = float((cv2.Canny(gray, 50, 150) > 0).mean())
            slot_scores.append(bright + edge * 0.5)
        scores[count] = min(slot_scores) if slot_scores else 0.0
    return scores


def detect_layout_count(frame, width: int, height: int,
                        min_score: float = 0.025,
                        min_margin: float = 1.20) -> int | None:
    """根据同一帧的三个/四个名称槽位视觉证据返回布局数量。"""
    scores = layout_scores(frame, width, height)
    if not scores:
        return None
    ordered = sorted(scores.items(), key=lambda item: item[1], reverse=True)
    best_count, best_score = ordered[0]
    second_score = ordered[1][1] if len(ordered) > 1 else 0.0
    if best_score < min_score:
        return None
    if best_score < second_score * min_margin:
        return None
    return best_count


__all__ = [
    "Box", "RoiSet", "build_roi_set", "compute_scale",
    "build_layout_probe_bounds", "layout_scores", "detect_layout_count",
    "BASE_WIDTH", "BASE_HEIGHT", "CARD_CENTERS_X", "CARD_CENTERS_BY_COUNT",
    "CARD_HALF_WIDTH_BY_COUNT", "SUPPORTED_SLOT_COUNTS", "SUPPORTED_RESOLUTIONS",
    "TITLE_TOP", "TITLE_BOTTOM", "TITLE_HALF_WIDTH",
    "CARD_TOP", "CARD_BOTTOM", "CARD_HALF_WIDTH",
]
