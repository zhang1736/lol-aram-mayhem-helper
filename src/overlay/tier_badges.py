"""选人英雄 T 级徽章的颜色、文案和屏幕位置映射。"""

from __future__ import annotations

from typing import Optional


#: (背景色, 前景色, 文案)。颜色按用户指定：
#: OP 红、T1 蓝、T2 绿、T3 黄、T4 灰、T5 棕。
TIER_BADGE_COLORS = {
    -1: ("#555B66", "#F2F4F7", "—"),
    0: ("#D43A3A", "#FFFFFF", "OP"),
    1: ("#2F74D0", "#FFFFFF", "T1"),
    2: ("#2E9D63", "#FFFFFF", "T2"),
    3: ("#D8B431", "#161616", "T3"),
    4: ("#777F8A", "#FFFFFF", "T4"),
    5: ("#8A5A3B", "#FFFFFF", "T5"),
}

#: League Client 选人界面基准截图尺寸（research 中的真实界面截图）。
CHAMP_SELECT_BASE_WIDTH = 1280
CHAMP_SELECT_BASE_HEIGHT = 720

#: 顶部备选席：第一格中心 x=378，槽位中心间距精确按 67px；徽章紧贴格子下沿。
#: 不能用 67.5px，否则第 6~10 个徽章会累计右偏 3~5px。
BENCH_SLOT_COUNT = 10
BENCH_FIRST_CENTER_X = 378
BENCH_SLOT_STEP_X = 67
BENCH_BADGE_TOP_Y = 66
#: 相邻备选席徽章之间的间隙收紧比例（相对当前间隙）。徽章仍需保持
#: 以各自席位中心对齐，因此通过加宽徽章本体来缩小视觉间隙。
BENCH_BADGE_GAP_RATIO = 4 / 5

#: 当前已选英雄：挂在英雄中文名下方。
CURRENT_BADGE_CENTER_X = 640
CURRENT_BADGE_TOP_Y = 497


def tier_badge(tier: Optional[int]) -> tuple[str, str, str]:
    """返回 (背景色, 前景色, 文案)。"""
    try:
        key = int(tier) if tier is not None else -1
    except (TypeError, ValueError):
        key = -1
    return TIER_BADGE_COLORS.get(key, TIER_BADGE_COLORS[-1])


def current_tier_badge_size(client_width: int,
                            client_height: int) -> tuple[int, int]:
    """当前英雄徽章尺寸。"""
    width = max(28, round(int(client_width) * 30 / CHAMP_SELECT_BASE_WIDTH))
    height = max(18, round(int(client_height) * 19 / CHAMP_SELECT_BASE_HEIGHT))
    return width, height


def bench_tier_badge_size(client_width: int,
                          client_height: int) -> tuple[int, int]:
    """顶部备选席徽章尺寸：保持居中于席位，把相邻徽章间隙缩为当前 4/5。"""
    base_width, height = current_tier_badge_size(client_width, client_height)
    slot_step = (BENCH_SLOT_STEP_X * int(client_width)
                 / CHAMP_SELECT_BASE_WIDTH)
    current_gap = max(0.0, slot_step - base_width)
    width = round(slot_step - current_gap * BENCH_BADGE_GAP_RATIO)
    width = max(base_width, int(width))
    return width, height


def current_tier_badge_position(client_width: int, client_height: int,
                                badge_width: int,
                                badge_height: int) -> tuple[int, int]:
    """当前英雄徽章左上角（相对于 League Client 窗口）。"""
    scale_x = client_width / CHAMP_SELECT_BASE_WIDTH
    scale_y = client_height / CHAMP_SELECT_BASE_HEIGHT
    center_x = CURRENT_BADGE_CENTER_X * scale_x
    top = CURRENT_BADGE_TOP_Y * scale_y
    return round(center_x - badge_width / 2), round(top)


def bench_tier_badge_positions(client_width: int, client_height: int,
                               badge_width: int,
                               badge_height: int) -> list[tuple[int, int]]:
    """按顶部备选席 1..10 顺序返回徽章左上角。

    这里只计算位置，不排序英雄。LCU 的 ``benchChampions`` 顺序就是画面
    从左到右的席位顺序，调用方必须按该顺序把数据放进来。
    """
    scale_x = client_width / CHAMP_SELECT_BASE_WIDTH
    scale_y = client_height / CHAMP_SELECT_BASE_HEIGHT
    top = round(BENCH_BADGE_TOP_Y * scale_y)
    positions: list[tuple[int, int]] = []
    for index in range(BENCH_SLOT_COUNT):
        center_x = (BENCH_FIRST_CENTER_X + BENCH_SLOT_STEP_X * index) * scale_x
        # 宽度为奇数时不能再用 round(center - width/2)，否则银行家舍入会左偏。
        positions.append((round(center_x) - badge_width // 2, top))
    return positions


__all__ = [
    "TIER_BADGE_COLORS",
    "tier_badge",
    "current_tier_badge_size",
    "bench_tier_badge_size",
    "current_tier_badge_position",
    "bench_tier_badge_positions",
    "BENCH_SLOT_COUNT",
]
