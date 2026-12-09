"""线速预算规则：按岸线车道给出缺省预算，以及刀14 甲路径的唯一点灯判定。"""

from __future__ import annotations

LANE_BUDGET = {
    "北岸干线": 128_000.0,
    "南岸支线": 96_000.0,
    "集装箱深槽": 160_000.0,
}

DEFAULT_BUDGET = 128_000.0


def budget_for_lane(lane: str) -> float:
    return LANE_BUDGET.get(lane, DEFAULT_BUDGET)


def line_within_budget(bps: float, budget: float) -> bool:
    """甲路径唯一预算判据：读数有效且不越预算线（``bps <= budget``）。"""
    try:
        bps_f = float(bps)
        budget_f = float(budget)
    except (TypeError, ValueError):
        return False
    return bps_f > 0 and budget_f > 0 and bps_f <= budget_f


def kit_green_allowed(bps: float, budget: float, stable: bool | None = None) -> bool:
    """齐套绿灯是否允许点亮。

    刀14（cobsquay-14）当班选定甲路径：线速一越预算线绿灯必须熄灭。
    ``stable`` 是同一比较的历史入参，保留签名兼容；点灯与否只认
    :func:`line_within_budget` 这一条规则，禁止任何旁路再点亮。
    """
    return line_within_budget(bps, budget)


def stability_label(bps: float, budget: float) -> str:
    try:
        bps_f = float(bps)
        budget_f = float(budget)
    except (TypeError, ValueError):
        return "读数非法"
    if bps_f <= budget_f:
        return "稳定"
    over = ((bps_f - budget_f) / budget_f) * 100.0 if budget_f > 0 else 0.0
    return f"越阈 +{over:.1f}%"
