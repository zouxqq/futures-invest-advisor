# -*- coding: utf-8 -*-
"""
因子引擎：把 fetch_data 的原始数据 -> 六组因子得分 -> 综合评分 + 操作区间。

六组因子（默认权重）：
  T 趋势      30   MA 排列 / MA20 斜率 / ADX 方向强度 / 12-1 动量 / 55 日通道位置
  C 期限结构  20   期限结构斜率 ts_slope（年化）/ 主力基差率（现货-期货）
  O 持仓资金  15   量仓价配合(5日) / 前20席位净持仓(龙虎榜)
  R 反转      20   5日反转 / RSI14 超买超卖 / 20日布林 z
  V 量能       5   5日/20日量比 × 短期方向
  S 库存      10   交易所库存 20 日变化

所有因子只用 t 日及之前的数据；缺失的组自动剔除权重并重新归一。
方向说明见 references/factor_catalog.md。
"""

import math
import numpy as np
import pandas as pd

# ---------------- 基础指标 ----------------

def _ema(s: pd.Series, n: int) -> pd.Series:
    return s.ewm(span=n, adjust=False).mean()


def _rsi(close: pd.Series, n: int = 14) -> pd.Series:
    delta = close.diff()
    gain = delta.clip(lower=0)
    loss = (-delta).clip(lower=0)
    ag = gain.ewm(alpha=1 / n, adjust=False).mean()
    al = loss.ewm(alpha=1 / n, adjust=False).mean()
    rs = ag / al.replace(0, np.nan)
    return (100 - 100 / (1 + rs)).fillna(50)


def _atr(df: pd.DataFrame, n: int = 14) -> pd.Series:
    h, l, c = df["high"], df["low"], df["close"]
    pc = c.shift(1)
    tr = pd.concat([(h - l).abs(), (h - pc).abs(), (l - pc).abs()], axis=1).max(axis=1)
    return tr.ewm(alpha=1 / n, adjust=False).mean()


def _adx(df: pd.DataFrame, n: int = 14):
    h, l, c = df["high"], df["low"], df["close"]
    up = h.diff()
    down = -l.diff()
    plus_dm = pd.Series(np.where((up > down) & (up > 0), up, 0.0), index=df.index)
    minus_dm = pd.Series(np.where((down > up) & (down > 0), down, 0.0), index=df.index)
    tr = pd.concat([(h - l).abs(), (h - c.shift(1)).abs(), (l - c.shift(1)).abs()], axis=1).max(axis=1)
    atr = tr.ewm(alpha=1 / n, adjust=False).mean()
    pdi = 100 * plus_dm.ewm(alpha=1 / n, adjust=False).mean() / atr
    mdi = 100 * minus_dm.ewm(alpha=1 / n, adjust=False).mean() / atr
    dx = 100 * (pdi - mdi).abs() / (pdi + mdi).replace(0, np.nan)
    adx = dx.ewm(alpha=1 / n, adjust=False).mean()
    return adx.fillna(0), pdi.fillna(0), mdi.fillna(0)


def _clip(x, lo=-1.0, hi=1.0):
    if x is None or (isinstance(x, float) and (math.isnan(x) or math.isinf(x))):
        return 0.0
    return float(max(lo, min(hi, x)))


def _sign(x):
    return 1.0 if x > 0 else (-1.0 if x < 0 else 0.0)


# ---------------- 因子组计算 ----------------

def _trend_group(df: pd.DataFrame, ind: dict):
    c = df["close"]
    items = []

    # T1 均线排列
    ma5, ma20, ma60, ma120 = ind["ma5"], ind["ma20"], ind["ma60"], ind["ma120"]
    parts = [c.iloc[-1] - ma5.iloc[-1], ma5.iloc[-1] - ma20.iloc[-1], ma20.iloc[-1] - ma60.iloc[-1], ma60.iloc[-1] - ma120.iloc[-1]]
    t1 = np.mean([_sign(p) for p in parts])
    bull_cnt = sum(1 for p in parts if p > 0)
    items.append({
        "name": "均线排列", "weight": 0.22, "score": _clip(t1),
        "value": f"收 {c.iloc[-1]:.0f} / MA5 {ma5.iloc[-1]:.0f} / MA20 {ma20.iloc[-1]:.0f} / MA60 {ma60.iloc[-1]:.0f} / MA120 {ma120.iloc[-1]:.0f}（多头项 {bull_cnt}/4）",
    })

    # T2 MA20 斜率（10日，以 ATR 标准化）
    slope = (ma20.iloc[-1] - ma20.iloc[-11]) if len(ma20) > 11 else 0.0
    t2 = _clip(slope / (2.0 * ind["atr"].iloc[-1]) if ind["atr"].iloc[-1] else 0.0)
    items.append({
        "name": "MA20 10日斜率", "weight": 0.18, "score": t2,
        "value": f"{slope:+.1f} 点（≈{slope / ind['atr'].iloc[-1]:+.2f} ATR）" if ind["atr"].iloc[-1] else "—",
    })

    # T3 ADX 方向强度
    adx, pdi, mdi = ind["adx"].iloc[-1], ind["pdi"].iloc[-1], ind["mdi"].iloc[-1]
    if adx >= 18:
        t3 = _sign(pdi - mdi) * min(1.0, (adx - 15) / 25.0)
    else:
        t3 = 0.0
    items.append({
        "name": "ADX 趋势强度", "weight": 0.18, "score": _clip(t3),
        "value": f"ADX {adx:.1f}，+DI {pdi:.1f} / -DI {mdi:.1f}",
    })

    # T4 12-1 动量（252-21）滚动分位
    if len(c) > 300:
        mom = c.iloc[-22] / c.iloc[-253] - 1
        hist = (c.shift(21) / c.shift(252) - 1).tail(500)
        rank = float((hist <= mom).mean())
        t4 = (rank - 0.5) * 2
    elif len(c) > 80:
        mom = c.iloc[-22] / c.iloc[0] - 1
        t4 = math.tanh(mom / 0.25)
    else:
        mom, t4 = float("nan"), 0.0
    items.append({
        "name": "12-1 动量", "weight": 0.18, "score": _clip(t4),
        "value": f"{mom * 100:+.1f}%（近3年分位 {rank * 100:.0f}%）" if len(c) > 300 else f"{mom * 100:+.1f}%",
    })

    # T5 55 日通道位置
    n = min(55, len(c) - 1)
    hi, lo = df["high"].tail(n).max(), df["low"].tail(n).min()
    pos = (c.iloc[-1] - lo) / (hi - lo) if hi > lo else 0.5
    t5 = _clip((pos - 0.5) * 2)
    items.append({
        "name": "55日通道位置", "weight": 0.12, "score": t5,
        "value": f"通道 {lo:.0f}~{hi:.0f}，位置 {pos * 100:.0f}%",
    })

    # T6 MACD 零轴上方金叉（只做多）：金叉当日 = 1，之后逐日衰减，10 个交易日后归零；
    # 只取「DIF、DEA 都在零轴上方」的金叉——回测里零轴下方金叉、零轴下方死叉做空都不赚钱。
    dif, dea = ind["dif"], ind["dea"]
    t6, desc6 = 0.0, "无零轴上金叉"
    if len(dif) > 30 and dif.notna().iloc[-1]:
        gold = (dif > dea) & (dif.shift(1) <= dea.shift(1)) & (dif.shift(1) > 0) & (dea.shift(1) > 0)
        idx = np.flatnonzero(gold.values)
        last = int(idx[-1]) if len(idx) else -1
        bars = len(dif) - 1 - last if last >= 0 else None
        alive = bool(dif.iloc[-1] > dea.iloc[-1] and dif.iloc[-1] > 0)
        if bars is None:
            desc6 = f"无零轴上金叉（DIF {dif.iloc[-1]:.2f} / DEA {dea.iloc[-1]:.2f}）"
        elif not alive:
            desc6 = f"零轴上金叉已失效（{bars} 日前死叉），不做空"
        elif bars <= 10:
            t6 = 1.0 - bars / 10.0
            desc6 = f"零轴上方金叉后第 {bars} 日（DIF {dif.iloc[-1]:.2f} / DEA {dea.iloc[-1]:.2f}）"
        else:
            desc6 = f"零轴上金叉在 {bars} 日前，超出 10 日有效期，不计分"
    items.append({"name": "MACD 零轴上金叉", "weight": 0.12, "score": _clip(t6), "value": desc6})

    score = sum(i["weight"] * i["score"] for i in items)
    return {"key": "T", "name": "趋势", "base_weight": 30.0, "score": score, "items": items}


def _carry_group(bundle: dict, carry_mode: str = "china"):
    """期限结构 + 基差。carry_mode: china=中国实证(carry 反转，contango 偏多) / classic=传统(backwardation 偏多)"""
    items = []
    sign = 1.0 if carry_mode == "china" else -1.0

    # C1 期限结构斜率：以「主力合约」为近端锚点，对最远月合约计算年化斜率（避免近月交割逼仓扭曲）
    rt = bundle.get("realtime")
    slope_ann, near_c, far_c, near_p, far_p, months = None, None, None, None, None, None
    if rt is not None and not rt.empty:
        df = rt.copy()
        code = bundle["code"]
        df["symbol"] = df["symbol"].astype(str)
        df = df[df["symbol"].str.upper().str.startswith(code.upper()) & (df["symbol"] != f"{code}0")]
        df = df[df["symbol"].str.len() >= len(code) + 3]
        legs = []
        for _, r in df.iterrows():
            tail = r["symbol"][len(code):]
            if tail.isdigit() and len(tail) == 4:
                yy, mm = int(tail[:2]), int(tail[2:])
                pos = float(r["position"]) if pd.notna(r.get("position")) else 0.0
                px = float(r["trade"]) if pd.notna(r["trade"]) and float(r["trade"]) > 0 else None
                if px:
                    legs.append({"ym": yy * 12 + mm, "code": r["symbol"], "px": px, "oi": pos})
        legs.sort(key=lambda x: x["ym"])
        if len(legs) >= 2:
            dom = bundle.get("dominant_code")
            anchor = next((x for x in legs if dom and x["code"].upper() == str(dom).upper()), None)
            if anchor is None:
                anchor = max(legs, key=lambda x: x["oi"])
            far_legs = [x for x in legs if x["ym"] > anchor["ym"]]
            far = far_legs[-1] if far_legs else None
            if far is not None:
                near_c, near_p = anchor["code"], anchor["px"]
                far_c, far_p = far["code"], far["px"]
                months = far["ym"] - anchor["ym"]
                slope_ann = (far_p - near_p) / near_p * 12.0 / months
    if slope_ann is not None:
        c1 = _clip(sign * slope_ann / 0.12)
        structure = "远月升水(contango)" if slope_ann > 0 else "远月贴水(backwardation)"
        items.append({
            "name": "期限结构斜率(年化)", "weight": 0.70, "score": c1,
            "value": f"主力 {near_c} {near_p:.0f} → 远月 {far_c} {far_p:.0f}，{months}个月，年化 {slope_ann * 100:+.1f}%（{structure}）",
        })
    else:
        items.append({"name": "期限结构斜率(年化)", "weight": 0.70, "score": 0.0, "value": "—（全合约行情缺失）", "missing": True})

    # C2 基差率（统一按行业口径：基差 = 现货 - 期货，基差率 = 基差 / 现货）
    # 注意：akshare 的 dom_basis_rate = (期货 - 现货)/现货，符号相反，这里先取反。
    b = bundle.get("basis")
    if b and b.get("dom_basis_rate") is not None and pd.notna(b.get("dom_basis_rate")):
        dom_br = float(b["dom_basis_rate"])          # akshare 口径：期货相对现货的升贴水
        br = -dom_br                                  # 行业口径基差率
        c2 = _clip(-br / 0.08) if carry_mode == "china" else _clip(br / 0.08)
        kind = "期货贴水/现货升水" if br > 0 else "期货升水/现货贴水"
        items.append({
            "name": "主力基差率", "weight": 0.30, "score": c2,
            "value": f"现货 {float(b.get('spot_price', float('nan'))):.0f} vs 主力 {float(b.get('dominant_contract_price', float('nan'))):.0f}，基差率 {br * 100:+.2f}%（{kind}）",
        })
    else:
        items.append({"name": "主力基差率", "weight": 0.30, "score": 0.0, "value": "—（基差数据缺失）", "missing": True})

    avail = [i for i in items if not i.get("missing")]
    if not avail:
        return {"key": "C", "name": "期限结构", "base_weight": 20.0, "score": 0.0, "items": items, "missing": True}
    # 缺失项权重按比例归一
    wsum = sum(i["weight"] for i in avail)
    score = sum(i["weight"] * i["score"] for i in avail) / wsum
    return {"key": "C", "name": "期限结构", "base_weight": 20.0, "score": score, "items": items}


def _oi_group(df: pd.DataFrame, bundle: dict):
    items = []
    c, h = df["close"], df["hold"]
    if len(c) > 6 and h.iloc[-1] and h.iloc[-6]:
        dp = c.iloc[-1] / c.iloc[-6] - 1
        do = h.iloc[-1] / h.iloc[-6] - 1
        if dp > 0 and do > 0:
            o1, tag = 1.0, "价涨仓增（多头增仓）"
        elif dp > 0 and do <= 0:
            o1, tag = 0.4, "价涨仓减（空头回补）"
        elif dp <= 0 and do > 0:
            o1, tag = -1.0, "价跌仓增（空头增仓）"
        else:
            o1, tag = -0.3, "价跌仓减（多头离场）"
        items.append({
            "name": "量仓价配合(5日)", "weight": 0.45, "score": o1,
            "value": f"5日涨跌 {dp * 100:+.2f}%，持仓 {do * 100:+.2f}%（{tag}）",
        })
    else:
        items.append({"name": "量仓价配合(5日)", "weight": 0.45, "score": 0.0, "value": "—", "missing": True})

    t = bundle.get("top20")
    if t and t.get("long_top20") and t.get("short_top20"):
        total = t["long_top20"] + t["short_top20"]
        net_ratio = t["net"] / total
        chg_ratio = t["net_chg"] / total
        o2 = _clip(net_ratio * 6, -1, 1) * 0.7 + _clip(chg_ratio * 30, -1, 1) * 0.3
        items.append({
            "name": "前20席位净持仓", "weight": 0.55, "score": _clip(o2),
            "value": f"净持仓 {t['net']:+,.0f} 手（占前20总持仓 {net_ratio * 100:+.1f}%），当日净变化 {t['net_chg']:+,.0f} 手",
        })
    else:
        items.append({"name": "前20席位净持仓", "weight": 0.55, "score": 0.0, "value": "—（龙虎榜缺失）", "missing": True})

    avail = [i for i in items if not i.get("missing")]
    if not avail:
        return {"key": "O", "name": "持仓资金", "base_weight": 15.0, "score": 0.0, "items": items, "missing": True}
    wsum = sum(i["weight"] for i in avail)
    score = sum(i["weight"] * i["score"] for i in avail) / wsum
    return {"key": "O", "name": "持仓资金", "base_weight": 15.0, "score": score, "items": items}


def _reversal_group(df: pd.DataFrame, ind: dict):
    c = df["close"]
    items = []
    atr_pct = ind["atr"].iloc[-1] / c.iloc[-1]

    # R1 5日反转
    r5 = c.iloc[-1] / c.iloc[-6] - 1 if len(c) > 6 else 0.0
    denom = max(atr_pct * math.sqrt(5), 1e-6)
    r1 = _clip(-r5 / (2 * denom))
    items.append({"name": "5日反转", "weight": 0.40, "score": r1,
                  "value": f"5日涨跌 {r5 * 100:+.2f}%（{r5 / atr_pct:+.1f}×ATR%）"})

    # R2 RSI14
    rsi = ind["rsi"].iloc[-1]
    r2 = _clip(-(rsi - 50) / 25.0)
    items.append({"name": "RSI14 超买超卖", "weight": 0.30, "score": r2, "value": f"RSI {rsi:.1f}"})

    # R3 布林带 z
    z = (c.iloc[-1] - ind["ma20"].iloc[-1]) / (2 * ind["std20"].iloc[-1]) if ind["std20"].iloc[-1] else 0.0
    r3 = _clip(-z)
    items.append({"name": "布林带 z（20日）", "weight": 0.30, "score": r3, "value": f"z = {z:+.2f}"})

    score = sum(i["weight"] * i["score"] for i in items)
    return {"key": "R", "name": "反转", "base_weight": 20.0, "score": score, "items": items}


def _volume_group(df: pd.DataFrame):
    v = df["volume"]
    c = df["close"]
    if len(v) < 21:
        return {"key": "V", "name": "量能", "base_weight": 5.0, "score": 0.0, "items": [], "missing": True}
    vr = v.tail(5).mean() / max(v.tail(20).mean(), 1)
    r5 = c.iloc[-1] / c.iloc[-6] - 1
    s = _sign(r5) * _clip((vr - 1) * 2)
    items = [{"name": "量能配合(5日/20日)", "weight": 1.0, "score": _clip(s),
              "value": f"量比 {vr:.2f}，5日涨跌 {r5 * 100:+.2f}%"}]
    return {"key": "V", "name": "量能", "base_weight": 5.0, "score": _clip(s), "items": items}


def _inventory_group(bundle: dict):
    inv = bundle.get("inventory")
    if not inv or inv.get("glitch") or inv.get("chg_20d_pct") is None:
        return {"key": "S", "name": "库存", "base_weight": 10.0, "score": 0.0,
                "items": [{"name": "库存20日变化", "weight": 1.0, "score": 0.0, "value": "—（数据缺失或异常）", "missing": True}],
                "missing": True}
    chg = inv["chg_20d_pct"]
    s = _clip(-chg / 10.0)   # 单因子按 ±10% 截断，避免极端值一家独大
    val = f"库存 {inv['inventory']:,.0f}（{inv['date']}），20日 {chg:+.1f}%"
    if inv.get("outlier"):
        val += "（幅度较大，建议核实是否仓单集中注册/注销）"
    if inv.get("pctile_250") is not None:
        val += f"，250日分位 {inv['pctile_250']:.0f}%"
    items = [{"name": "库存20日变化", "weight": 1.0, "score": s, "value": val}]
    return {"key": "S", "name": "库存", "base_weight": 10.0, "score": s, "items": items}


# ---------------- 综合 ----------------

DIRECTION_BANDS = [
    (0.40, "强多", "趋势与因子共振向上，可顺势做多（回踩入场，不追高）"),
    (0.15, "偏多", "多头因子占优，轻仓试多或等待回踩确认"),
    (-0.15, "震荡", "多空因子相互抵消，观望为主，等区间突破"),
    (-0.40, "偏空", "空头因子占优，轻仓试空或等待反弹确认"),
    (-9.99, "强空", "趋势与因子共振向下，可顺势做空（反弹入场，不追空）"),
]


def compute(bundle: dict, carry_mode: str = "china", capital: float = 100000.0, risk_pct: float = 1.0):
    df = bundle["daily"].copy().reset_index(drop=True)
    c = df["close"]

    ind = {
        "ma5": c.rolling(5).mean(), "ma20": c.rolling(20).mean(),
        "ma60": c.rolling(60).mean(), "ma120": c.rolling(120).mean(),
        "std20": c.rolling(20).std(),
        "atr": _atr(df, 14), "rsi": _rsi(c, 14),
    }
    adx, pdi, mdi = _adx(df, 14)
    dif = _ema(c, 12) - _ema(c, 26)
    dea = _ema(dif, 9)
    ind.update({"adx": adx, "pdi": pdi, "mdi": mdi, "dif": dif, "dea": dea})

    atr14 = float(ind["atr"].iloc[-1])
    close = float(c.iloc[-1])
    atr_pct = atr14 / close

    groups = [
        _trend_group(df, ind),
        _carry_group(bundle, carry_mode=carry_mode),
        _oi_group(df, bundle),
        _reversal_group(df, ind),
        _volume_group(df),
        _inventory_group(bundle),
    ]

    # --- 市场状态（regime）自适应：趋势市加重趋势、震荡市加重反转 ---
    adx_v = float(adx.iloc[-1])
    if adx_v >= 25:
        regime, adj = "趋势市", {"T": 1.25, "R": 0.70}
    elif adx_v <= 20:
        regime, adj = "震荡市", {"T": 0.70, "R": 1.25}
    else:
        regime, adj = "过渡市", {}

    for g in groups:
        w = g["base_weight"] * adj.get(g["key"], 1.0)
        g["weight"] = 0.0 if g.get("missing") else w

    w_total = sum(g["weight"] for g in groups)
    composite = sum(g["weight"] * g["score"] for g in groups) / w_total if w_total else 0.0

    # 一致度 / 覆盖度 / 置信度
    abs_sum = sum(g["weight"] * abs(g["score"]) for g in groups)
    consistency = abs(composite * w_total) / abs_sum if abs_sum > 0 else 0.0
    coverage = min(1.0, w_total / sum(g["base_weight"] for g in groups))
    conf_score = 0.45 * abs(composite) + 0.35 * consistency + 0.20 * coverage
    confidence = "高" if conf_score >= 0.55 else ("中" if conf_score >= 0.38 else "低")

    direction, advice = "震荡", DIRECTION_BANDS[-3][2]
    for thr, name, adv in DIRECTION_BANDS:
        if composite >= thr:
            direction, advice = name, adv
            break

    # --- 关键价位 ---
    hi20, lo20 = float(df["high"].tail(20).max()), float(df["low"].tail(20).min())
    hi60, lo60 = float(df["high"].tail(60).max()), float(df["low"].tail(60).min())
    ma20, ma60 = float(ind["ma20"].iloc[-1]), float(ind["ma60"].iloc[-1])

    levels = {
        "close": round(close, 2), "atr14": round(atr14, 2), "atr_pct": round(atr_pct * 100, 2),
        "ma5": round(float(ind["ma5"].iloc[-1]), 2), "ma20": round(ma20, 2), "ma60": round(ma60, 2),
        "ma120": round(float(ind["ma120"].iloc[-1]), 2),
        "hi20": round(hi20, 2), "lo20": round(lo20, 2), "hi60": round(hi60, 2), "lo60": round(lo60, 2),
    }

    mult = float(bundle["meta"].get("multiplier") or 1)
    plan = None
    if direction in ("强多", "偏多"):
        entry_lo, entry_hi = close - 1.0 * atr14, close - 0.3 * atr14
        stop = close - 1.8 * atr14
        t1, t2 = close + 1.5 * atr14, close + 2.5 * atr14
        plan = {"side": "做多", "entry_zone": [round(entry_lo, 1), round(entry_hi, 1)], "stop": round(stop, 1),
                "target1": round(t1, 1), "target2": round(t2, 1),
                "rr": round((t1 - entry_hi) / max(entry_hi - stop, 1e-6), 2),
                "note": "回踩区间挂单，不追高；若直接放量突破20日高点可改用突破入场并上移止损"}
    elif direction in ("强空", "偏空"):
        entry_lo, entry_hi = close + 0.3 * atr14, close + 1.0 * atr14
        stop = close + 1.8 * atr14
        t1, t2 = close - 1.5 * atr14, close - 2.5 * atr14
        plan = {"side": "做空", "entry_zone": [round(entry_lo, 1), round(entry_hi, 1)], "stop": round(stop, 1),
                "target1": round(t1, 1), "target2": round(t2, 1),
                "rr": round((entry_lo - t1) / max(stop - entry_lo, 1e-6), 2),
                "note": "反弹区间挂单，不追空；若直接放量跌破20日低点可改用突破入场并下移止损"}
    else:
        plan = {"side": "观望", "up_trigger": round(hi20, 1), "down_trigger": round(lo20, 1),
                "note": f"区间 {lo20:.0f}~{hi20:.0f} 内不参与；收盘站上 {hi20:.0f} 转偏多，跌破 {lo20:.0f} 转偏空"}

    # 仓位测算（仅供估算）
    sizing = None
    if plan and plan.get("side") in ("做多", "做空"):
        risk_per_lot = abs(plan["entry_zone"][1] - plan["stop"]) * mult if plan["side"] == "做多" else abs(plan["stop"] - plan["entry_zone"][0]) * mult
        max_loss = capital * risk_pct / 100.0
        lots = int(max_loss // risk_per_lot) if risk_per_lot > 0 else 0
        notional = lots * close * mult
        one_lot_risk_pct = round(risk_per_lot / capital * 100, 2) if capital else None
        note = "按保证金率约 12% 估算，实际以期货公司标准为准"
        if lots == 0:
            note = (f"按 {risk_pct}% 风险预算不足 1 手：1 手止损约 {risk_per_lot:,.0f} 元 = 账户的 {one_lot_risk_pct}%。"
                    f"可提高风险预算、放宽账户规模，或改做波动更小的品种；不建议为凑 1 手而缩窄止损。")
        sizing = {
            "capital": capital, "risk_pct": risk_pct, "max_loss": round(max_loss, 0),
            "risk_per_lot": round(risk_per_lot, 0), "lots": lots,
            "one_lot_risk_pct": one_lot_risk_pct,
            "notional": round(notional, 0),
            "margin_est": round(notional * 0.12, 0),
            "note": note,
        }

    # 近 20 日涨跌等摘要
    ret1 = (close / float(c.iloc[-2]) - 1) * 100 if len(c) > 1 else 0.0
    ret20 = (close / float(c.iloc[-21]) - 1) * 100 if len(c) > 21 else 0.0
    ret60 = (close / float(c.iloc[-61]) - 1) * 100 if len(c) > 61 else 0.0

    out = {
        "code": bundle["code"], "name": bundle["meta"]["name"], "sector": bundle["meta"]["sector"],
        "exchange": bundle["meta"].get("exchange"), "as_of": bundle["trade_date"],
        "close": round(close, 2), "ret1": round(ret1, 2), "ret20": round(ret20, 2), "ret60": round(ret60, 2),
        "dominant_code": bundle.get("dominant_code"),
        "adx": round(adx_v, 1), "regime": regime,
        "groups": groups, "composite": round(composite * 100, 1),
        "direction": direction, "advice": advice, "confidence": confidence,
        "conf_score": round(conf_score, 2), "consistency": round(consistency, 2), "coverage": round(coverage, 2),
        "levels": levels, "plan": plan, "sizing": sizing,
        "gaps": bundle.get("gaps", []),
        "basis": bundle.get("basis"), "inventory": {k: v for k, v in (bundle.get("inventory") or {}).items() if k != "history"},
        "top20": {k: v for k, v in (bundle.get("top20") or {}).items() if k not in ("top_long", "top_short")},
        "carry_mode": carry_mode,
    }
    return out
