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

#: 顶部备选席 10 个格子在 1280x720 客户端内的实测中心 x（逐格截图量取）。
#: 旧值按 67px 等距推算，从第 2 格起每格右偏约 8.5px，到第 10 格累计偏离 42px；
#: 实际格子宽 50px、中心步长约 58.56px（不是 67px）。
BENCH_SLOT_COUNT = 10
BENCH_SLOT_CENTERS_X = (377, 435, 494, 552, 611, 670, 728, 787, 846, 904)
BENCH_FIRST_CENTER_X = BENCH_SLOT_CENTERS_X[0]
BENCH_SLOT_STEP_X = ((BENCH_SLOT_CENTERS_X[-1] - BENCH_SLOT_CENTERS_X[0])
                     / (BENCH_SLOT_COUNT - 1))
BENCH_BADGE_TOP_Y = 66
#: 相邻徽章左右空白相对修正前（37px@1280）收紧后的目标比例。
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
    """顶部备选席徽章尺寸：与当前英雄徽章一致。

    真实席位中心间距约 58.56px@1280，30px 宽的徽章两侧空白约 28.6px
    （约为修正前 37px 间隙的 4/5）。之前把间距当成 67px 并加宽徽章，
    只是让间隙看起来变小，整体仍然向右漂移；现在位置按实测中心修正。
    """
    return current_tier_badge_size(client_width, client_height)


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
        center_x = BENCH_SLOT_CENTERS_X[index] * scale_x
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
    "BENCH_SLOT_CENTERS_X",
]
