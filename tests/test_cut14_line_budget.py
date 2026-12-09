"""刀14 / cobsquay-14 · QY-BPS-OVER-14 主链路契约测试。

选定路径：甲路径「线速预算越阈禁标齐套绿」，单选不混用。
覆盖三个假绿面同源一致：线速预算面（board）、齐套绿灯面（/api/lineperf/kit
与前端灯组）、交割旁路面（/api/hoist/formal + 拒帧廊留痕）。
"""

from fastapi.testclient import TestClient

from cobsquay.app import create_app
from cobsquay.lineperf.budget_rules import kit_green_allowed
from cobsquay.lineperf.gate import (
    SELECTED_PATH,
    VERDICT_OVER,
    VERDICT_WITHIN,
    evaluate_reading,
)

BERTH_A2 = 2  # B-A2 甲二泊位 · 北岸干线 · 预算 128000
BUDGET = 128_000.0
OVER_BPS = 156_800.0
WITHIN_BPS = 118_400.0
SAMPLE_REF = "QY-BPS-OVER-14"
HOIST_LABEL = "HOIST-QY14-OVER"


def _headers(client: TestClient) -> dict[str, str]:
    res = client.post("/api/auth/login", json={"username": "quay01", "password": "quay01"})
    assert res.status_code == 200
    return {"Authorization": f"Bearer {res.json()['token']}"}


def _post_over_sample(client: TestClient, h: dict[str, str], *, bps: float = OVER_BPS,
                      ref: str | None = SAMPLE_REF) -> dict:
    res = client.post(
        "/api/lineperf/sample",
        headers=h,
        json={"berth_id": BERTH_A2, "bps": bps, "budget_bps": BUDGET, "sample_ref": ref},
    )
    assert res.status_code == 200, res.text
    return res.json()


def _make_feed(client: TestClient, h: dict[str, str], *, label: str = HOIST_LABEL,
               payload: str = "QY-BPS-OVER-14|甲二泊位|吊具报文洪峰|序列014") -> int:
    res = client.post(
        "/api/hoist/feed",
        headers=h,
        json={"berth_id": BERTH_A2, "hoist_label": label, "payload": payload},
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["ok"] is True
    return body["feed_id"]


def test_pure_gate_is_single_path_a_rule():
    # 预算线边界（<=）算线内；严格越线才灭灯
    assert evaluate_reading(BUDGET, BUDGET) == (VERDICT_WITHIN, True)
    assert evaluate_reading(BUDGET + 1, BUDGET) == (VERDICT_OVER, False)
    assert evaluate_reading(OVER_BPS, BUDGET) == (VERDICT_OVER, False)
    assert evaluate_reading(WITHIN_BPS, BUDGET) == (VERDICT_WITHIN, True)
    # 兼容旧签名的 stable 入参不能旁路点亮
    assert kit_green_allowed(OVER_BPS, BUDGET, stable=True) is False
    assert kit_green_allowed(WITHIN_BPS, BUDGET, stable=False) is True
    assert SELECTED_PATH == "A"


def test_over_sample_extinguishes_lamp_on_budget_and_kit_surfaces():
    client = TestClient(create_app())
    h = _headers(client)

    body = _post_over_sample(client, h)
    assert body["kit_green"] is False
    assert body["verdict"] == VERDICT_OVER
    assert body["gate_path"] == "A"
    assert body["gate"]["kit_green"] is False
    assert body["gate"]["sample_ref"] == SAMPLE_REF

    kit = client.get("/api/lineperf/kit", headers=h, params={"berth_id": BERTH_A2}).json()["kit"]
    assert kit["kit_green"] is False
    assert kit["verdict"] == VERDICT_OVER
    assert kit["bps"] == OVER_BPS
    assert kit["budget_bps"] == BUDGET
    assert kit["over_percent"] is not None and kit["over_percent"] > 0
    assert kit["sample_ref"] == SAMPLE_REF

    board = client.get("/api/lineperf/board", headers=h, params={"berth_id": BERTH_A2}).json()
    latest = board["samples"][0]
    assert latest["sample_ref"] == SAMPLE_REF
    assert latest["lamp_on"] is False
    assert latest["kit_label"] == "未齐套"
    assert board["kit"]["kit_green"] is False
    lamp_map = {l["berth_id"]: l for l in board["kit_lamps"]}
    assert lamp_map[BERTH_A2]["kit_green"] is False
    assert lamp_map[BERTH_A2]["verdict"] == VERDICT_OVER

    # 三面必须指向同一条采样、同一个裁决
    assert kit["sample_id"] == latest["id"] == body["id"]
    assert board["kit"]["sample_id"] == kit["sample_id"]


def test_formal_commit_refused_while_over_and_log_and_refuse_consistent():
    client = TestClient(create_app())
    h = _headers(client)
    sample = _post_over_sample(client, h)
    fid = _make_feed(client, h)

    formal = client.post("/api/hoist/formal", headers=h, json={"feed_id": fid, "frame_version_id": 1})
    assert formal.status_code == 200, formal.text
    res = formal.json()
    assert res["ok"] is False
    assert res["refused"] is True
    assert res["error"] == "line_budget_over"
    assert res["reason_code"] == "line_budget_over"
    assert res["kit"]["verdict"] == VERDICT_OVER
    assert res["kit"]["sample_id"] == sample["id"]
    assert SAMPLE_REF in res["reason_text"]

    # 正式吊次册不得出现这一班
    formal_rows = client.get("/api/hoist/formal", headers=h, params={"berth_id": BERTH_A2}).json()["items"]
    assert all(row["hoist_label"] != HOIST_LABEL for row in formal_rows)

    # 拒帧廊必须留下同源预算拒帧
    refuse = client.get("/api/refuse/list", headers=h).json()
    budget_rows = [r for r in refuse["items"] if r["reason_code"] == "line_budget_over"]
    assert len(budget_rows) == 1
    row = budget_rows[0]
    assert row["source"] == f"feed:{fid}"
    assert row["display_status"] == "线速越阈·禁交割"
    assert SAMPLE_REF in row["reason_text"]


def test_over_scenario_repeats_and_each_attempt_is_refused():
    client = TestClient(create_app())
    h = _headers(client)
    fid = _make_feed(client, h, label="HOIST-QY14-REPEAT")

    over_readings = [142_000.0, 156_800.0, 160_000.0, 149_500.0, 172_300.0]
    for i, bps in enumerate(over_readings, start=1):
        _post_over_sample(client, h, bps=bps, ref=f"QY-BPS-OVER-14-R{i}")
        res = client.post(
            "/api/hoist/formal", headers=h, json={"feed_id": fid, "frame_version_id": 1}
        ).json()
        assert res["ok"] is False, f"round {i} should be refused"
        assert res["error"] == "line_budget_over"
        assert res["kit"]["bps"] == bps

    refuse = client.get("/api/refuse/list", headers=h).json()
    ours = [r for r in refuse["items"]
            if r["reason_code"] == "line_budget_over" and r["source"] == f"feed:{fid}"]
    assert len(ours) == len(over_readings)

    formal_rows = client.get("/api/hoist/formal", headers=h, params={"berth_id": BERTH_A2}).json()["items"]
    assert all(r["hoist_label"] != "HOIST-QY14-REPEAT" for r in formal_rows)

    board = client.get("/api/lineperf/board", headers=h).json()
    assert board["aggregate"]["over_count"] >= len(over_readings)


def test_recovery_within_budget_relights_and_allows_delivery():
    client = TestClient(create_app())
    h = _headers(client)
    _post_over_sample(client, h)
    fid = _make_feed(client, h, label="HOIST-QY14-RECOVER")

    blocked = client.post("/api/hoist/formal", headers=h,
                          json={"feed_id": fid, "frame_version_id": 1}).json()
    assert blocked["ok"] is False and blocked["error"] == "line_budget_over"

    recovered = _post_over_sample(client, h, bps=WITHIN_BPS, ref="QY-BPS-RECOVER-14")
    assert recovered["kit_green"] is True
    assert recovered["verdict"] == VERDICT_WITHIN

    kit = client.get("/api/lineperf/kit", headers=h, params={"berth_id": BERTH_A2}).json()["kit"]
    assert kit["kit_green"] is True and kit["verdict"] == VERDICT_WITHIN

    ok = client.post("/api/hoist/formal", headers=h,
                     json={"feed_id": fid, "frame_version_id": 1}).json()
    assert ok["ok"] is True, ok
    assert ok["sequence_no"] >= 1
    assert ok["kit"]["verdict"] == VERDICT_WITHIN

    formal_rows = client.get("/api/hoist/formal", headers=h, params={"berth_id": BERTH_A2}).json()["items"]
    assert any(r["hoist_label"] == "HOIST-QY14-RECOVER" for r in formal_rows)

    # 越线期间的拒帧留痕不得被恢复动作抹掉
    refuse = client.get("/api/refuse/list", headers=h).json()
    assert any(r["reason_code"] == "line_budget_over" and r["source"] == f"feed:{fid}"
               for r in refuse["items"])


def test_formal_list_projection_carries_same_source_lamps():
    client = TestClient(create_app())
    h = _headers(client)
    _post_over_sample(client, h)
    res = client.get("/api/hoist/formal", headers=h).json()
    assert "items" in res and "kit_lamps" in res
    assert res["selected_path"] == "A"
    lamps = {l["berth_id"]: l for l in res["kit_lamps"]}
    assert lamps[BERTH_A2]["kit_green"] is False
    assert lamps[BERTH_A2]["verdict"] == VERDICT_OVER


def test_kit_endpoint_requires_login():
    client = TestClient(create_app())
    assert client.get("/api/lineperf/kit", params={"berth_id": BERTH_A2}).status_code == 401


def test_contending_writers_cannot_light_over_budget_lamp():
    """争用失败现象回归：越线期间多路同时尝试交割/点灯，任何一路都不得点亮假绿。"""
    from concurrent.futures import ThreadPoolExecutor

    client = TestClient(create_app())
    h = _headers(client)
    _post_over_sample(client, h)
    fid = _make_feed(client, h, label="HOIST-QY14-CONTEND")

    def attempt(_: int) -> dict:
        # 每个线程独立 TestClient，模拟两路以上并发去点这盏越线灯/走交割旁路
        c = TestClient(create_app())
        hh = _headers(c)
        kit = c.get("/api/lineperf/kit", headers=hh, params={"berth_id": BERTH_A2}).json()["kit"]
        formal = c.post("/api/hoist/formal", headers=hh,
                        json={"feed_id": fid, "frame_version_id": 1}).json()
        return {"kit_green": kit["kit_green"], "verdict": kit["verdict"],
                "formal_ok": formal.get("ok"), "error": formal.get("error")}

    with ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(attempt, range(8)))

    assert all(r["kit_green"] is False and r["verdict"] == VERDICT_OVER for r in results)
    assert all(r["formal_ok"] is False and r["error"] == "line_budget_over" for r in results)

    formal_rows = client.get("/api/hoist/formal", headers=h, params={"berth_id": BERTH_A2}).json()["items"]
    assert all(r["hoist_label"] != "HOIST-QY14-CONTEND" for r in formal_rows)
    refuse = client.get("/api/refuse/list", headers=h).json()["items"]
    assert len([r for r in refuse if r["reason_code"] == "line_budget_over" and r["source"] == f"feed:{fid}"]) == 8


def test_frontend_pages_ship_lamp_hooks_and_local_vue():
    client = TestClient(create_app())
    index = client.get("/").text
    assert "/assets/vendor/vue.global.prod.js" in index
    views = client.get("/assets/js/views.js").text
    assert "kit-lamp-" in views
    assert "QY-BPS-OVER-14" in views
    assert "line_budget_over" in views
    css = client.get("/assets/css/main.css").text
    assert ".lamp-on" in css and ".kit-strip" in css
