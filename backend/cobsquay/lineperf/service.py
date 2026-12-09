"""线速稳定板：采样、预算与齐套绿标记。

刀14（cobsquay-14）后，齐套灯只有一个权威来源：
:mod:`cobsquay.lineperf.gate` 的甲路径预算闸门。本服务负责采样落库与板上投影，
不再自行维护第二套点灯判定。
"""

from __future__ import annotations

from typing import Any

from cobsquay import db
from cobsquay.berth.service import BerthService
from cobsquay.lineperf.budget_rules import budget_for_lane, stability_label
from cobsquay.lineperf.gate import (
    evaluate_reading,
    gate_state_for_berth,
    gate_states_for_all_berths,
)


class LinePerfService:
    DEFAULT_BUDGET = 128_000.0

    def record_sample(
        self,
        *,
        berth_id: int,
        bps: float,
        budget_bps: float | None = None,
        sample_ref: str | None = None,
    ) -> dict[str, Any]:
        berth = BerthService().get(berth_id)
        lane_budget = budget_for_lane(berth["lane"]) if berth else self.DEFAULT_BUDGET
        budget = budget_bps if budget_bps is not None else lane_budget
        # stable 保留历史口径（原始比较）；齐套灯一律走甲路径唯一裁决。
        stable = 1 if float(bps) <= float(budget) else 0
        verdict, kit_green = evaluate_reading(bps, budget)
        ref = (sample_ref or None)
        with db.transaction() as conn:
            cur = conn.execute(
                """
                INSERT INTO lineperf_samples (berth_id, bps, budget_bps, stable, kit_green, sample_ref)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (berth_id, bps, budget, stable, 1 if kit_green else 0, ref),
            )
            sid = cur.lastrowid
            gate = gate_state_for_berth(berth_id, conn=conn)
        return {
            "id": sid,
            "sample_ref": ref,
            "bps": bps,
            "budget_bps": budget,
            "stable": bool(stable),
            "kit_green": bool(kit_green),
            "verdict": verdict,
            "gate_path": gate["gate_path"],
            "gate": gate,
        }

    def board(self, berth_id: int | None = None) -> dict[str, Any]:
        q = """
        SELECT s.id, s.sample_ref, s.bps, s.budget_bps, s.stable, s.kit_green, s.sampled_at,
               b.code AS berth_code, b.name AS berth_name
        FROM lineperf_samples s
        JOIN berths b ON b.id = s.berth_id
        """
        args: tuple = ()
        if berth_id is not None:
            q += " WHERE s.berth_id = ?"
            args = (berth_id,)
        q += " ORDER BY s.id DESC LIMIT 120"
        with db.transaction() as conn:
            rows = conn.execute(q, args).fetchall()
            agg = conn.execute(
                """
                SELECT AVG(bps) AS avg_bps, MAX(bps) AS peak_bps,
                       SUM(CASE WHEN stable = 0 THEN 1 ELSE 0 END) AS over_count
                FROM lineperf_samples
                """
            ).fetchone()
            kit_lamps = gate_states_for_all_berths(conn)
            kit = gate_state_for_berth(berth_id, conn) if berth_id is not None else None

        samples = [dict(r) for r in rows]
        for s in samples:
            # 行内灯态也由预算线当场重算：存储的 kit_green 只是写入快照，
            # 任何脏数据/旧种子都不能在预算面产生假绿。
            verdict, lamp_on = evaluate_reading(s["bps"], s["budget_bps"])
            s["verdict"] = verdict
            s["lamp_on"] = lamp_on
            s["stable_label"] = stability_label(float(s["bps"]), float(s["budget_bps"]))
            s["kit_label"] = "齐套绿" if lamp_on else "未齐套"
        return {
            "samples": samples,
            "aggregate": dict(agg) if agg else {},
            "kit_lamps": kit_lamps,
            "kit": kit,
            "selected_path": "A",
        }
