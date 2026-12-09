"""刀14（编号 cobsquay-14 · 样本 QY-BPS-OVER-14）主链路唯一齐套闸门。

主链路定稿：「线速预算越阈禁标齐套绿」。当班选定 **甲路径**，选定后不许改口，
不与乙路径（越线只留告警草稿、回线后单次点亮）混用。

唯一裁决规则（无锁存、无旁路、无第二套点灯逻辑）：

* 取某泊位「最新一条线速采样」的实测 bps 与该样本登记的预算 budget_bps；
* bps 有效（>0）且 ``bps <= budget``  -> verdict=within_budget，齐套绿灯亮；
* ``bps > budget``                     -> verdict=over_budget，绿灯立即熄灭，
  正式吊次册必须拒收该泊位本班交割并登记拒帧廊；
* 尚无采样或读数非法                    -> verdict=no_reading，灯不亮；
  交割闸门不把「无读数」误判成「越线」，其余升册校验照常。

线速预算面（/api/lineperf/board）、齐套绿灯面（/api/lineperf/kit 与前端灯组件）、
交割旁路面（/api/hoist/formal）以及拒帧廊登记，全部只允许消费本模块的
``gate_state_for_berth`` 投影，保证终态假绿各面同源一致。
"""

from __future__ import annotations

from typing import Any

from cobsquay import db
from cobsquay.lineperf.budget_rules import line_within_budget

# 裁决结论码
VERDICT_WITHIN = "within_budget"
VERDICT_OVER = "over_budget"
VERDICT_UNKNOWN = "no_reading"

# 当班选定的路径标识（前端灯语与审计可据此核对「单选不混用」）
SELECTED_PATH = "A"

VERDICT_TEXT: dict[str, str] = {
    VERDICT_WITHIN: "线速停在预算线内，齐套绿灯允许点亮",
    VERDICT_OVER: "线速越出预算线，齐套绿灯必须熄灭，正式吊次册拒收本班交割",
    VERDICT_UNKNOWN: "尚无有效线速读数，齐套灯保持熄灭",
}

# 拒帧廊原因码（与 refuse/reason_catalog.py 的目录保持同一字符串）
REFUSE_CODE_LINE_BUDGET = "line_budget_over"
REFUSE_TEXT_LINE_BUDGET = VERDICT_TEXT[VERDICT_OVER]

# 升册接口返回给前端/评测的错误码
FORMAL_ERROR_LINE_BUDGET = "line_budget_over"


def evaluate_reading(bps: Any, budget: Any) -> tuple[str, bool]:
    """纯函数裁决：返回 ``(verdict, kit_green)``。

    甲路径语义：越线瞬间即灭；回到线内即恢复（每次采样独立裁决，
    不存在「回线只准点亮一次」的乙路径锁存）。
    """
    try:
        bps_f = float(bps)
        budget_f = float(budget)
    except (TypeError, ValueError):
        return VERDICT_UNKNOWN, False
    if bps_f <= 0 or budget_f <= 0:
        return VERDICT_UNKNOWN, False
    if line_within_budget(bps_f, budget_f):
        return VERDICT_WITHIN, True
    return VERDICT_OVER, False


def over_percent(bps: float, budget: float) -> float | None:
    if budget is None or budget <= 0:
        return None
    return round((float(bps) - float(budget)) / float(budget) * 100.0, 2)


def _empty_state(berth_id: int, berth: Any = None) -> dict[str, Any]:
    return {
        "berth_id": berth_id,
        "berth_code": berth["code"] if berth is not None else None,
        "berth_name": berth["name"] if berth is not None else None,
        "lane": berth["lane"] if berth is not None else None,
        "gate_path": SELECTED_PATH,
        "sample_id": None,
        "sample_ref": None,
        "sampled_at": None,
        "bps": None,
        "budget_bps": None,
        "in_budget": False,
        "kit_green": False,
        "verdict": VERDICT_UNKNOWN,
        "reason_code": VERDICT_UNKNOWN,
        "reason_text": VERDICT_TEXT[VERDICT_UNKNOWN],
        "over_percent": None,
    }


def gate_state_for_berth(berth_id: int, conn: Any = None) -> dict[str, Any]:
    """某泊位当前齐套灯的唯一权威投影（基于最新一条线速采样）。"""
    own_conn = conn is None
    if own_conn:
        conn = db.connect()
    try:
        berth = conn.execute(
            "SELECT id, code, name, lane FROM berths WHERE id = ?",
            (berth_id,),
        ).fetchone()
        if berth is None:
            return _empty_state(berth_id, None)
        row = conn.execute(
            """
            SELECT id, sample_ref, bps, budget_bps, stable, kit_green, sampled_at
            FROM lineperf_samples
            WHERE berth_id = ?
            ORDER BY id DESC
            LIMIT 1
            """,
            (berth_id,),
        ).fetchone()
    finally:
        if own_conn:
            conn.close()

    state = _empty_state(berth_id, berth)
    if row is None:
        return state

    verdict, green = evaluate_reading(row["bps"], row["budget_bps"])
    bps = float(row["bps"])
    budget = float(row["budget_bps"])
    state.update(
        {
            "sample_id": row["id"],
            "sample_ref": row["sample_ref"] if "sample_ref" in row.keys() else None,
            "sampled_at": row["sampled_at"],
            "bps": bps,
            "budget_bps": budget,
            "in_budget": verdict == VERDICT_WITHIN,
            "kit_green": green,
            "verdict": verdict,
            "reason_code": verdict,
            "reason_text": VERDICT_TEXT[verdict],
            "over_percent": over_percent(bps, budget) if verdict == VERDICT_OVER else 0.0,
        }
    )
    return state


def gate_states_for_all_berths(conn: Any = None) -> list[dict[str, Any]]:
    """全部泊位的灯态投影（线速板灯组 / 正式册灯组共用）。"""
    own_conn = conn is None
    if own_conn:
        conn = db.connect()
    try:
        berth_ids = [r["id"] for r in conn.execute("SELECT id FROM berths ORDER BY id").fetchall()]
    finally:
        if own_conn:
            conn.close()
    return [gate_state_for_berth(berth_id, conn=conn if not own_conn else None) for berth_id in berth_ids]


def delivery_blocked(state: dict[str, Any]) -> bool:
    """交割闸门：仅当最新读数明确越线时硬拒收（甲路径）。

    no_reading 不属于「越线」，不在刀14 范围内拦截；帧解码/版本等既有校验仍生效。
    """
    return state.get("verdict") == VERDICT_OVER


def refusal_text_for(state: dict[str, Any]) -> str:
    """生成拒帧廊登记文案，数值全部来自同一投影，避免各面措辞/数值不一致。"""
    pct = state.get("over_percent")
    pct_text = f"，越阈 +{pct}%" if pct is not None else ""
    ref = state.get("sample_ref") or f"#{state.get('sample_id')}"
    return (
        f"{REFUSE_TEXT_LINE_BUDGET}（样本 {ref}：实测 {state.get('bps'):g} bps "
        f"> 预算 {state.get('budget_bps'):g} bps{pct_text}）"
    )
