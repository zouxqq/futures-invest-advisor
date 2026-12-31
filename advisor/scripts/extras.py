# -*- coding: utf-8 -*-
"""
扩展信息层（extras）：季节性 / 波动分位 / 持仓分位 / 相关资讯。

定位：给研报补充「背景与风险刻度」，**不参与综合评分**，也不会改变方向结论。
全部为尽力而为（best-effort）：任一项失败只返回 None，不抛异常、不影响主流程。
"""

import numpy as np
import pandas as pd


# ---------------- 季节性 ----------------

def seasonality(df: pd.DataFrame):
    """按自然月统计历史涨跌（月度收盘价环比）：当前月份的平均收益与胜率。"""
    d = df.copy()
    d["date"] = pd.to_datetime(d["date"])
    d = d.set_index("date").sort_index()
    monthly = d["close"].resample("ME").last().dropna()
    rets = monthly.pct_change().dropna()
    if len(rets) < 24:
        return None
    cur_month = int(d.index[-1].month)
    grp = rets.groupby(rets.index.month)
    stats = pd.DataFrame({
        "mean": grp.mean(),
        "win": grp.apply(lambda s: float((s > 0).mean())),
        "n": grp.count(),
    })
    if cur_month not in stats.index:
        return None
    row = stats.loc[cur_month]
    # 该月历史收益序列（用于看一致性）
    hist = [round(float(x) * 100, 2) for x in rets[rets.index.month == cur_month].tail(10)]
    return {
        "month": cur_month,
        "n_years": int(row["n"]),
        "avg_ret_pct": round(float(row["mean"]) * 100, 2),
        "win_rate": round(float(row["win"]) * 100, 1),
        "recent_same_month_pct": hist,
    }


# ---------------- 波动 / 持仓分位 ----------------

def _atr_series(df: pd.DataFrame, n: int = 14) -> pd.Series:
    h, l, c = df["high"], df["low"], df["close"]
    pc = c.shift(1)
    tr = pd.concat([(h - l).abs(), (h - pc).abs(), (l - pc).abs()], axis=1).max(axis=1)
    return tr.ewm(alpha=1 / n, adjust=False).mean()


def vol_percentile(df: pd.DataFrame):
    """ATR% 当前值在近 250 日中的分位（越高越波动）。"""
    c = df["close"]
    atr_pct = _atr_series(df) / c
    s = atr_pct.tail(250).dropna()
    if len(s) < 30:
        return None
    cur = float(atr_pct.iloc[-1])
    return {
        "atr_pct": round(cur * 100, 2),
        "pctile_250": round(float((s <= cur).mean()) * 100, 1),
        "n": int(len(s)),
    }


def oi_percentile(df: pd.DataFrame):
    """持仓量当前值在近 250 日中的分位 + 20 日变化。"""
    if "hold" not in df.columns:
        return None
    h = pd.to_numeric(df["hold"], errors="coerce").dropna()
    if len(h) < 30:
        return None
    cur = float(h.iloc[-1])
    s = h.tail(250)
    out = {
        "oi": cur,
        "pctile_250": round(float((s <= cur).mean()) * 100, 1),
        "chg_20d_pct": None,
    }
    if len(h) > 21 and h.iloc[-21]:
        out["chg_20d_pct"] = round((cur / float(h.iloc[-21]) - 1) * 100, 2)
    return out


# ---------------- 相关资讯 ----------------

def _news_keys(meta: dict):
    """从品种名/别名生成匹配关键词（>=2 字，避免「银」命中「银行」之类误匹配）。"""
    from varieties import ALIASES, VARIETIES

    code = None
    for k, v in VARIETIES.items():
        if v is meta or (v.get("name") == meta.get("name") and v.get("sina") == meta.get("sina")):
            code = k
            break
    keys = set()
    for k in (meta.get("name"), meta.get("sina")):
        if k and len(str(k)) >= 2:
            keys.add(str(k))
    for alias, c in ALIASES.items():
        if c == code and len(alias) >= 2:
            keys.add(alias)
    # 去掉互为子串造成的冗余词（如「螺纹钢」包含「螺纹」→ 保留短的即可，两者都能匹配）
    return sorted(keys)


def _news_title(content: str) -> str:
    s = str(content).strip()
    if s.startswith("【") and "】" in s:
        return s[1:s.index("】")][:90]
    return s[:90]


def news_headlines(meta: dict, limit: int = 5):
    """从新浪 SHMET 最新快讯里按品种关键词过滤标题（只做背景提示，不参与打分）。"""
    try:
        import akshare as ak

        df = ak.futures_news_shmet(symbol="全部")
    except Exception:
        return None
    if df is None or df.empty or "内容" not in df.columns:
        return None
    keys = _news_keys(meta)
    if not keys:
        return None
    try:
        hit = df[df["内容"].astype(str).apply(lambda s: any(k in s for k in keys))]
    except Exception:
        return None
    if hit.empty:
        return None
    out = []
    for _, r in hit.tail(limit).iterrows():
        out.append({
            "time": str(r.get("发布时间", ""))[:16],
            "title": _news_title(r.get("内容", "")),
        })
    return out or None


# ---------------- 汇总 ----------------

def enrich(bundle: dict, result: dict, with_news: bool = True) -> dict:
    """汇总扩展信息；任一项异常只记 note，不抛出。"""
    df = bundle["daily"]
    ex = {"seasonality": None, "vol": None, "oi": None, "news": None, "notes": []}
    try:
        ex["seasonality"] = seasonality(df)
    except Exception as e:  # pragma: no cover
        ex["notes"].append(f"季节性计算失败：{type(e).__name__}")
    try:
        ex["vol"] = vol_percentile(df)
    except Exception as e:  # pragma: no cover
        ex["notes"].append(f"波动分位计算失败：{type(e).__name__}")
    try:
        ex["oi"] = oi_percentile(df)
    except Exception as e:  # pragma: no cover
        ex["notes"].append(f"持仓分位计算失败：{type(e).__name__}")
    if with_news:
        try:
            ex["news"] = news_headlines(bundle["meta"])
        except Exception as e:  # pragma: no cover
            ex["notes"].append(f"资讯获取失败：{type(e).__name__}")
    return ex
