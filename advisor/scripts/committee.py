# -*- coding: utf-8 -*-
"""
投委会投票层（committee）：把六组因子得分转成「多视角投票」，用于交叉验证综合结论。

四个方向角色（趋势派 / 结构派 / 资金派 / 反转派）各投 多 / 空 / 弃权：
  组得分 >= +0.20 → 多； <= -0.20 → 空； 其余 → 弃权（中性）
另设「风控派」不投方向票，只给风险提示（波动分位、置信度、数据缺口）。

所有票数均由 factor_engine 的产出机械推导，不含主观判断。
"""

VOTE_THRESHOLD = 0.20

ROLE_MAP = [
    ("趋势派", "T", "趋势"),
    ("结构派", "C", "期限结构"),
    ("资金派", "O", "持仓资金"),
    ("反转派", "R", "反转"),
]


def _top_item(group: dict) -> str:
    items = [i for i in group.get("items", []) if not i.get("missing")] or group.get("items", [])
    if not items:
        return "无明细"
    it = max(items, key=lambda x: abs(x.get("score", 0) or 0))
    return f"{it['name']}：{it['value']}"


def _vote_of(score: float) -> str:
    if score >= VOTE_THRESHOLD:
        return "多"
    if score <= -VOTE_THRESHOLD:
        return "空"
    return "弃权"


def vote_committee(result: dict, extras: dict = None) -> dict:
    extras = extras or {}
    groups = {g["key"]: g for g in result.get("groups", [])}
    votes = []

    for role, key, label in ROLE_MAP:
        g = groups.get(key)
        if g is None or g.get("missing") or g.get("weight", 0) == 0:
            votes.append({"role": role, "group": label, "score": 0.0, "vote": "弃权",
                          "reason": "该组数据缺失，未参与打分"})
            continue
        sc = float(g.get("score", 0.0))
        votes.append({
            "role": role, "group": label, "score": round(sc, 2), "vote": _vote_of(sc),
            "reason": _top_item(g),
        })

    n_long = sum(1 for v in votes if v["vote"] == "多")
    n_short = sum(1 for v in votes if v["vote"] == "空")
    n_abstain = sum(1 for v in votes if v["vote"] == "弃权")

    if n_long > n_short:
        lean = "多"
    elif n_short > n_long:
        lean = "空"
    else:
        lean = "分歧"

    if n_long + n_short == 0:
        stance = "无方向票（观望）"
    elif lean == "分歧":
        stance = "多空打平（观望）"
    elif n_long == 0 or n_short == 0:
        stance = f"一致{'偏多' if lean == '多' else '偏空'}"
    else:
        stance = f"倾向{'偏多' if lean == '多' else '偏空'}"

    # 风控派：只提示，不投票
    risk_notes = []
    vol = extras.get("vol") or {}
    pct = vol.get("pctile_250")
    if pct is not None and pct >= 85:
        risk_notes.append(f"ATR 波动处于近 250 日 {pct:.0f}% 高分位，追单易被扫损，建议等回调或减半仓")
    elif pct is not None and pct <= 15:
        risk_notes.append(f"ATR 波动处于近 250 日 {pct:.0f}% 低分位，突破可能伴随波动放大，留意假突破")
    if result.get("confidence") == "低":
        risk_notes.append("模型置信度为「低」，方向票只作参考，仓位减半或不参与")
    gaps = result.get("gaps") or []
    if gaps:
        risk_notes.append(f"有 {len(gaps)} 项数据缺口，相关因子未计分（见「数据来源与缺口」）")
    if not risk_notes:
        risk_notes.append("波动分位、置信度与数据完整度均在常规区间")

    # 与综合评分方向是否一致
    d = result.get("direction", "震荡")
    composite_side = "空" if "空" in d else ("多" if "多" in d else "观望")
    if composite_side == "观望":
        conflict = False  # 综合结论为震荡时不做方向冲突判定
    else:
        conflict = (lean != composite_side) and (n_long + n_short > 0)

    return {
        "votes": votes,
        "n_long": n_long,
        "n_short": n_short,
        "n_abstain": n_abstain,
        "lean": lean,
        "stance": stance,
        "risk_notes": risk_notes,
        "conflict": bool(conflict),
    }
