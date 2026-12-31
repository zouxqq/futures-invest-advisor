# -*- coding: utf-8 -*-
"""
自检门禁（selfcheck）：「证据门控」——输出前逐项校验，防止把残缺或自相矛盾的结果交给用户。

errors   → 硬错误：结果不可用，禁止输出操作建议（agent.py 会以退出码 3 结束）
warnings → 软提示：可以用，但必须在回复里披露
"""

import datetime as dt
import math

REQUIRED = ("code", "name", "as_of", "close", "composite", "direction",
            "confidence", "levels", "plan", "groups")

# 注意：result["composite"] 是 ×100 后的分值（-100 ~ +100），与 factor_engine.DIRECTION_BANDS 同尺度
BANDS = [(40, "强多"), (15, "偏多"), (-15, "震荡"), (-40, "偏空")]


def _is_bad_number(x) -> bool:
    try:
        return x is None or (isinstance(x, float) and (math.isnan(x) or math.isinf(x)))
    except Exception:
        return True


def _expected_direction(composite: float) -> str:
    for thr, name in BANDS:
        if composite >= thr:
            return name
    return "强空"


def validate(result: dict, extras: dict = None, committee: dict = None,
             markdown: str = None, as_of_today: dt.date = None) -> dict:
    extras = extras or {}
    committee = committee or {}
    errors, warnings = [], []

    # 1) 必需字段
    for k in REQUIRED:
        if k not in result or result[k] in (None, "", {}):
            errors.append(f"缺少必需字段：{k}")

    # 2) 数值合法性
    if not errors:
        for k in ("close", "composite"):
            if _is_bad_number(result.get(k)):
                errors.append(f"{k} 非有效数值")
        L = result.get("levels") or {}
        for k in ("close", "atr14", "ma20", "ma60", "hi20", "lo20"):
            if _is_bad_number(L.get(k)):
                errors.append(f"levels.{k} 缺失或无效")
        p = result.get("plan") or {}
        if p.get("side") in ("做多", "做空"):
            for k in ("entry_zone", "stop", "target1", "target2"):
                if p.get(k) in (None, "", []):
                    errors.append(f"plan.{k} 缺失")

    # 3) 方向与评分区间自洽
    if not errors:
        exp = _expected_direction(float(result["composite"]))
        if exp != result["direction"]:
            errors.append(f"方向与评分不一致：composite={result['composite']} 应为 {exp}，实际 {result['direction']}")

    # 4) 免责声明
    if markdown is not None and ("免责声明" not in markdown or "投资建议" not in markdown):
        errors.append("输出缺少免责声明")

    # 5) 软提示 —— 必须在回复中披露
    gaps = result.get("gaps") or []
    if gaps:
        warnings.append(f"数据缺口 {len(gaps)} 项：" + "；".join(str(g) for g in gaps))
    if result.get("confidence") == "低":
        warnings.append("置信度为「低」，方向信号弱，只宜观望或轻仓")
    if result.get("coverage") is not None and float(result["coverage"]) < 0.6:
        warnings.append(f"数据覆盖度仅 {float(result['coverage']) * 100:.0f}%")
    if result.get("carry_mode") == "classic":
        warnings.append("期限结构使用 classic（传统）口径：backwardation 偏多，与国内商品实证相反")

    # 6) 数据时效
    try:
        d0 = dt.date.fromisoformat(str(result.get("as_of")))
        today = as_of_today or dt.date.today()
        lag = (today - d0).days
        if lag > 4:
            warnings.append(f"数据截至 {result['as_of']}，距今天 {lag} 天，可能未更新到最新交易日")
    except Exception:
        pass

    # 7) 波动过热
    vol = extras.get("vol") or {}
    if vol.get("pctile_250") is not None and vol["pctile_250"] >= 90:
        warnings.append(f"波动处于近250日 {vol['pctile_250']:.0f}% 分位，止损距离与仓位需更保守")

    # 8) 投委会与综合结论方向冲突
    if committee.get("conflict"):
        warnings.append("投委会票向与综合评分方向不一致，建议降级为观望/轻仓并等待确认")

    return {"passed": len(errors) == 0, "errors": errors, "warnings": warnings}
