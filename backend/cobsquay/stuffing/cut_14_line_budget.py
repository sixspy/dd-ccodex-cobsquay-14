"""刀14 · 线速预算越阈禁标齐套绿。

``/api/cuts/14/probe`` 按十五刀约定始终返回 pending、不写正式吊次册；
刀14 的真实强制链路落在主流程：

* ``cobsquay.lineperf.gate`` 甲路径唯一闸门（越线即灭灯）；
* ``POST /api/lineperf/sample`` 与 ``GET /api/lineperf/kit`` 同源投影；
* ``POST /api/hoist/formal`` 越线拒收并登记 ``line_budget_over`` 拒帧；
* 线速稳定板 / 吊次投喂页 / 正式吊次册的齐套灯均消费同一投影。
"""

from cobsquay.stuffing.cut_base import pending_response

CUT_ID = 14
TITLE = "线速预算越阈齐套绿"


def handle(payload: dict | None = None) -> dict:
    return pending_response(
        CUT_ID,
        TITLE,
        "甲路径已在主链路强制：线速越预算线则齐套绿灯熄灭、正式吊次册拒收并登拒帧廊",
    )
