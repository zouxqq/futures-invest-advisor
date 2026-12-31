# -*- coding: utf-8 -*-
"""
历史回测：检验六组因子的方向预测力（因子质量体检）。

可历史复现：T 趋势 / O1 量仓价配合（持仓因子的一半）/ R 反转 / V 量能 / S 库存（99期货周度库存）
不可历史复现：C 期限结构 + 基差（免费接口只有当日快照）、O2 前20席位龙虎榜（只有当日/近几日）
→ 因此回测的综合分 = 在可得因子上按原权重重新归一（T30 O15 R20 V5 S10，并按 ADX 做 regime 调整）。

用法：
  python scripts/backtest.py                # 全部 66 品种，2018 年以来
  python scripts/backtest.py --since 2015-01-01
  python scripts/backtest.py --codes RB,CU,MA
"""

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from varieties import VARIETIES                       # noqa: E402
from factor_engine import _atr, _rsi, _adx           # noqa: E402
from fetch_data import get_daily, CACHE_DIR          # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
INV_DIR = CACHE_DIR / "inv99"


# ---------------- 库存（99期货周度，长历史） ----------------

def get_inv99(code: str, meta: dict):
    """返回 (Series index=日期, 值=库存) 或 None；带本地缓存。"""
    INV_DIR.mkdir(parents=True, exist_ok=True)
    fp = INV_DIR / f"{code}.csv"
    if fp.exists():
        try:
            df = pd.read_csv(fp, parse_dates=["日期"])
            if len(df) > 0:
                return df.set_index("日期")["库存"].astype(float)
        except Exception:
            pass
    import akshare as ak
    for nm in [meta.get("name"), meta.get("sina")]:
        if not nm:
            continue
        try:
            df = ak.futures_inventory_99(symbol=nm)
        except Exception:
            continue
        if df is None or df.empty:
            continue
        df = df[["日期", "库存"]].copy()
        df["日期"] = pd.to_datetime(df["日期"])
        df["库存"] = pd.to_numeric(df["库存"], errors="coerce")
        df = df.dropna().sort_values("日期").reset_index(drop=True)
        df.to_csv(fp, index=False, encoding="utf-8-sig")
        return df.set_index("日期")["库存"].astype(float)
    pd.DataFrame({"日期": pd.Series(dtype=str), "库存": pd.Series(dtype=float)}).to_csv(fp, index=False)
    return None


def inventory_score_series(daily: pd.DataFrame, inv: pd.Series):
    """周度库存 → 交易日对齐的 S 因子（20日/约4周 变化率，±10% 截断，库存<=0 视为缺失）"""
    if inv is None or len(inv) < 10:
        return pd.Series(np.nan, index=daily.index)
    s = inv.copy()
    s[s <= 0] = np.nan
    s = s.dropna()
    if len(s) < 10:
        return pd.Series(np.nan, index=daily.index)
    chg = (s / s.shift(4) - 1) * 100.0          # 4 周 ≈ 20 个交易日
    chg = chg.replace([np.inf, -np.inf], np.nan).dropna()
    if chg.empty:
        return pd.Series(np.nan, index=daily.index)
    # 对齐到交易日：取 t 日及之前最近一次已公布的库存变化
    left = pd.DataFrame({"date": pd.to_datetime(daily["date"]).values.astype("datetime64[ns]")}).sort_values("date")
    right = pd.DataFrame({"date": pd.to_datetime(chg.index).values.astype("datetime64[ns]"),
                          "chg": chg.values}).sort_values("date")
    m = pd.merge_asof(left, right, on="date", direction="backward")
    score = (-m["chg"].values / 10.0).clip(-1, 1)
    return pd.Series(score, index=daily.index)


# ---------------- 因子序列 ----------------

def factor_frame(df: pd.DataFrame, inv: pd.Series = None) -> pd.DataFrame:
    d = df.copy().reset_index(drop=True)
    c, h, l, v, oi = d["close"], d["high"], d["low"], d["volume"], d["hold"]

    ma5, ma20, ma60, ma120 = [c.rolling(n).mean() for n in (5, 20, 60, 120)]
    std20 = c.rolling(20).std()
    atr = _atr(d, 14)
    adx, pdi, mdi = _adx(d, 14)
    rsi = _rsi(c, 14)

    # --- T 趋势 ---
    t1 = (np.sign(c - ma5) + np.sign(ma5 - ma20) + np.sign(ma20 - ma60) + np.sign(ma60 - ma120)) / 4.0
    t2 = ((ma20 - ma20.shift(10)) / (2 * atr.replace(0, np.nan))).clip(-1, 1)
    t3 = pd.Series(np.where(adx >= 18, np.sign(pdi - mdi) * np.minimum(1.0, (adx - 15) / 25.0), 0.0), index=d.index)
    t3[adx < 18] = 0.0
    # T4 12-1 动量滚动分位（窗口 500，至少 300 个交易日历史；300~499 之间用扩展窗口）
    mom = (c.shift(21) / c.shift(252) - 1).values
    n = len(mom)
    t4 = np.full(n, np.nan)
    from numpy.lib.stride_tricks import sliding_window_view
    if n > 499:
        win = sliding_window_view(mom, 500)                 # 末尾列 = 当前值
        cur = win[:, -1]
        valid = ~np.isnan(cur)
        rank = np.full(len(win), np.nan)
        ok = valid & (~np.isnan(win).all(axis=1))
        sub = win[ok]
        cmp_ = np.where(np.isnan(sub), np.inf, sub) <= np.nan_to_num(cur[ok], nan=np.inf)[:, None]
        rank[ok] = cmp_.mean(axis=1)
        t4[499:] = (rank - 0.5) * 2
    for t in range(300, min(499, n)):
        w = mom[:t + 1]
        w = w[~np.isnan(w)]
        if len(w) >= 60 and not np.isnan(mom[t]):
            t4[t] = ((w <= mom[t]).mean() - 0.5) * 2
    t4 = pd.Series(t4, index=d.index)

    hi55 = h.rolling(55).max()
    lo55 = l.rolling(55).min()
    pos = ((c - lo55) / (hi55 - lo55).replace(0, np.nan)).fillna(0.5)
    t5 = ((pos - 0.5) * 2).clip(-1, 1)

    # T6 MACD 零轴上方金叉（只做多）：金叉当日=1，逐日衰减，10 个交易日后归零；
    # 须 DIF、DEA 都在零轴上方，且当前仍 DIF>DEA 且 DIF>0。其它情形 = 0（不做空）
    dif = c.ewm(span=12, adjust=False).mean() - c.ewm(span=26, adjust=False).mean()
    dea = dif.ewm(span=9, adjust=False).mean()
    gold = ((dif > dea) & (dif.shift(1) <= dea.shift(1)) & (dif.shift(1) > 0) & (dea.shift(1) > 0)).values
    ar = np.arange(len(d))
    last_g = np.maximum.accumulate(np.where(gold, ar, -1))
    bars = ar - last_g
    alive = ((dif > dea) & (dif > 0)).values & (last_g >= 0)
    M = pd.Series(np.where(alive & (bars <= 10), 1 - bars / 10.0, 0.0), index=d.index)
    M[dif.isna() | dea.isna()] = np.nan

    T = 0.22 * t1 + 0.18 * t2 + 0.18 * t3 + 0.18 * t4.fillna(0) + 0.12 * t5 + 0.12 * M.fillna(0)

    # --- O 持仓（仅 O1 可回测） ---
    dp = c / c.shift(5) - 1
    do = oi / oi.shift(5) - 1
    O = pd.Series(np.select(
        [(dp > 0) & (do > 0), (dp > 0) & (do <= 0), (dp <= 0) & (do > 0)],
        [1.0, 0.4, -1.0], default=-0.3), index=d.index)
    O[(dp.isna()) | (do.isna()) | (oi <= 0)] = np.nan

    # --- R 反转 ---
    atr_pct = atr / c
    r5 = c / c.shift(5) - 1
    r1 = (-r5 / (2 * np.maximum(atr_pct * np.sqrt(5), 1e-6))).clip(-1, 1)
    r2 = (-(rsi - 50) / 25.0).clip(-1, 1)
    z = (c - ma20) / (2 * std20.replace(0, np.nan))
    r3 = (-z).clip(-1, 1)
    R = 0.40 * r1 + 0.30 * r2 + 0.30 * r3

    # --- V 量能 ---
    vr = v.rolling(5).mean() / v.rolling(20).mean().replace(0, np.nan)
    V = (np.sign(r5) * ((vr - 1) * 2).clip(-1, 1)).clip(-1, 1)
    V[vr.isna()] = np.nan

    # --- S 库存 ---
    S = inventory_score_series(d, inv) if inv is not None else pd.Series(np.nan, index=d.index)

    out = pd.DataFrame({
        "date": d["date"], "close": c, "adx": adx, "T": T, "M": M, "O": O, "R": R, "V": V, "S": S,
    })
    # warmup
    mask = (d.index >= 250) & (std20.notna())
    out.loc[~mask, ["T", "R", "V"]] = np.nan

    # --- 综合分（可得因子重新归一 + regime 调整） ---
    adjT = np.where(adx >= 25, 1.25, np.where(adx <= 20, 0.70, 1.0))
    adjR = np.where(adx >= 25, 0.70, np.where(adx <= 20, 1.25, 1.0))
    W = {"T": 30.0, "O": 15.0, "R": 20.0, "V": 5.0, "S": 10.0}
    wsum = np.zeros(len(out))
    num = np.zeros(len(out))
    for k, w in W.items():
        s = out[k]
        ww = w * (adjT if k == "T" else adjR if k == "R" else 1.0)
        ww = np.where(s.isna(), 0.0, ww)
        num += ww * s.fillna(0).values
        wsum += ww
    out["comp"] = np.where(wsum > 0, num / np.maximum(wsum, 1e-9), np.nan)
    out["regime"] = np.where(adx >= 25, "趋势市", np.where(adx <= 20, "震荡市", "过渡市"))
    # 对照：不做 regime 调整的综合分
    num2 = np.zeros(len(out)); wsum2 = np.zeros(len(out))
    for k, w in W.items():
        ww = np.where(out[k].isna(), 0.0, w)
        num2 += ww * out[k].fillna(0).values; wsum2 += ww
    out["comp_raw"] = np.where(wsum2 > 0, num2 / np.maximum(wsum2, 1e-9), np.nan)
    return out


# ---------------- 评估 ----------------

def spearman_ic(x: pd.Series, y: pd.Series):
    m = x.notna() & y.notna()
    if m.sum() < 10:
        return np.nan
    return x[m].rank().corr(y[m].rank())


def ic_stats(panel: pd.DataFrame, col: str, fwd: str):
    g = panel.dropna(subset=[col, fwd]).groupby("date")
    ics = g.apply(lambda x: spearman_ic(x[col], x[fwd]), include_groups=False).dropna()
    if len(ics) < 10:
        return {"ic": np.nan, "icir": np.nan, "t": np.nan, "pos": np.nan, "n": len(ics)}
    m, s = ics.mean(), ics.std()
    return {"ic": round(float(m), 4), "icir": round(float(m / s), 4) if s else np.nan,
            "t": round(float(m / s * np.sqrt(len(ics))), 2) if s else np.nan,
            "pos": round(float((ics > 0).mean()) * 100, 1), "n": int(len(ics))}


BANDS = [("强多", 0.40, 9.9), ("偏多", 0.15, 0.40), ("震荡", -0.15, 0.15), ("偏空", -0.40, -0.15), ("强空", -9.9, -0.40)]


def band_table(panel: pd.DataFrame, col: str, fwd: str, regime: str = None):
    d = panel.dropna(subset=[col, fwd])
    if regime:
        d = d[d["regime"] == regime]
    rows = []
    for nm, lo, hi in BANDS:
        if nm in ("强多", "偏多"):
            s = d[(d[col] >= lo) & (d[col] < hi)]
        elif nm == "震荡":
            s = d[(d[col] > lo) & (d[col] < hi)]
        else:
            s = d[(d[col] <= hi) & (d[col] > lo)]
        if len(s) == 0:
            rows.append({"band": nm, "n": 0}); continue
        f = s[fwd]
        expect_sign = 1 if nm in ("强多", "偏多") else (-1 if nm in ("偏空", "强空") else 0)
        hit = ((f > 0) == (expect_sign > 0)).mean() * 100 if expect_sign != 0 else ((f.abs() < f.abs().mean())).mean() * 100
        rows.append({"band": nm, "n": int(len(s)), "fwd_mean": round(float(f.mean()), 2),
                     "fwd_med": round(float(f.median()), 2), "hit": round(float(hit), 1),
                     "std": round(float(f.std()), 2)})
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--codes", default="", help="逗号分隔代码，缺省=全部商品品种")
    ap.add_argument("--since", default="2018-01-01", help="评估起始日期（默认 2018-01-01；因子仍需更早历史做预热）")
    ap.add_argument("--horizons", nargs="+", type=int, default=[5, 10, 20])
    ap.add_argument("--out", default="")
    ap.add_argument("--no-inv", action="store_true")
    args = ap.parse_args()

    if args.codes:
        codes = [c.strip() for c in args.codes.split(",") if c.strip()]
    else:
        codes = [c for c, m in VARIETIES.items() if m["sector"] != "金融" and m.get("sina")]

    frames = []
    inv_ok = 0
    for i, code in enumerate(codes):
        meta = VARIETIES[code]
        try:
            df = get_daily(code)
        except Exception as e:
            print(f"[skip] {code} daily: {e}")
            continue
        inv = None
        if not args.no_inv:
            try:
                inv = get_inv99(code, meta)
                if inv is not None and len(inv) >= 12:
                    inv_ok += 1
                else:
                    inv = None
            except Exception:
                inv = None
        try:
            f = factor_frame(df, inv)
        except Exception as e:
            print(f"[skip] {code} factor: {e}")
            continue
        f["code"] = code
        f["name"] = meta["name"]
        f["sector"] = meta["sector"]
        for hz in args.horizons:
            f[f"fwd{hz}"] = (f["close"].shift(-hz) / f["close"] - 1) * 100
        frames.append(f)
        if (i + 1) % 10 == 0:
            print(f"  ... {i+1}/{len(codes)}")

    panel = pd.concat(frames, ignore_index=True)
    panel = panel[panel["date"] >= pd.Timestamp(args.since)].copy()
    panel = panel[panel["comp"].notna()].copy()
    panel_out = DATA_DIR / f"backtest_panel_{pd.Timestamp.today().strftime('%Y%m%d')}.csv"
    panel.to_csv(panel_out, index=False, encoding="utf-8-sig")
    print(f"[面板已存] {panel_out}")
    print(f"面板：{panel['code'].nunique()} 品种 × 日期 {panel['date'].min().date()} ~ {panel['date'].max().date()}，"
          f"共 {len(panel):,} 条，库存可得品种 {inv_ok}/{len(codes)}")

    # 1) IC 表
    cols = ["T", "M", "O", "R", "V", "S", "comp", "comp_raw"]
    ic_rows = []
    for col in cols:
        row = {"factor": col}
        for hz in args.horizons:
            st = ic_stats(panel, col, f"fwd{hz}")
            row[f"ic{hz}"] = st["ic"]; row[f"t{hz}"] = st["t"]; row[f"pos{hz}"] = st["pos"]
        ic_rows.append(row)
    ic_df = pd.DataFrame(ic_rows)
    print("\n=== 因子 IC（横截面 Spearman，按日） ===")
    print(ic_df.to_string(index=False))

    # 2) 分层收益（综合分，20日）
    hz = 20 if 20 in args.horizons else args.horizons[-1]
    print(f"\n=== 综合分分层 vs 未来{hz}日收益 ===")
    bt = band_table(panel, "comp", f"fwd{hz}")
    print(pd.DataFrame(bt).to_string(index=False))

    print(f"\n=== 按市场状态：综合分 vs 未来{hz}日 ===")
    for rg in ["趋势市", "过渡市", "震荡市"]:
        print(f"--- {rg} ---")
        print(pd.DataFrame(band_table(panel, "comp", f"fwd{hz}", rg)).to_string(index=False))

    # 3) regime 调整是否有用
    print("\n=== regime 调整前后 IC（20日） ===")
    print("comp(含regime调整):", ic_stats(panel, "comp", f"fwd{hz}"))
    print("comp_raw(无调整)  :", ic_stats(panel, "comp_raw", f"fwd{hz}"))

    # 4) 单因子分层（20日，五分位）
    print(f"\n=== 单因子五分位 vs 未来{hz}日平均收益(%) ===")
    q_rows = []
    for col in ["T", "O", "R", "V", "S"]:
        d = panel.dropna(subset=[col, f"fwd{hz}"])
        if len(d) < 500:
            continue
        d = d.copy()
        d["q"] = pd.qcut(d[col].rank(method="first"), 5, labels=["Q1低", "Q2", "Q3", "Q4", "Q5高"])
        r = d.groupby("q", observed=True)[f"fwd{hz}"].mean().round(3).to_dict()
        q_rows.append({"factor": col, **{str(k): v for k, v in r.items()}, "Q5-Q1": round(r["Q5高"] - r["Q1低"], 3)})
    print(pd.DataFrame(q_rows).to_string(index=False))

    # 5) 信号级：可操作（|comp|>=0.15）的多空价差
    sig = []
    for nm, cond, sign in [("做多信号(comp>=+0.15)", panel["comp"] >= 0.15, 1),
                           ("做空信号(comp<=-0.15)", panel["comp"] <= -0.15, -1),
                           ("强信号(|comp|>=0.40)", panel["comp"].abs() >= 0.40, None)]:
        d = panel[cond].dropna(subset=[f"fwd{hz}"])
        if len(d) == 0:
            continue
        f = d[f"fwd{hz}"]
        if sign is None:
            sgn = np.sign(d["comp"])
            hit = (np.sign(f) == sgn).mean() * 100
            ret = (f * sgn).mean()
        elif sign == 1:
            hit = (f > 0).mean() * 100; ret = f.mean()
        else:
            hit = (f < 0).mean() * 100; ret = (-f).mean()
        sig.append({"信号": nm, "样本数": len(d), f"方向胜率%": round(hit, 1), f"顺向平均收益%({hz}日)": round(ret, 2)})
    print("\n=== 信号级表现 ===")
    print(pd.DataFrame(sig).to_string(index=False))

    out = Path(args.out) if args.out else DATA_DIR / f"backtest_{pd.Timestamp.today().strftime('%Y%m%d')}.json"
    payload = {
        "panel": {"codes": int(panel["code"].nunique()), "start": str(panel["date"].min().date()),
                  "end": str(panel["date"].max().date()), "rows": int(len(panel)), "inv_ok": inv_ok},
        "ic": ic_df.to_dict("records"), "bands": bt, "quintile": q_rows, "signals": sig,
        "regime_ic": {rg: {c: ic_stats(panel[panel["regime"] == rg], c, f"fwd{hz}") for c in ["T", "R", "comp"]}
                      for rg in ["趋势市", "过渡市", "震荡市"]},
    }
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(f"\n[已保存] {out}")


if __name__ == "__main__":
    main()
