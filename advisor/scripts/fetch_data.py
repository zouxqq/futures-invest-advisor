# -*- coding: utf-8 -*-
"""
数据获取层：全部基于 AKShare 免费公开接口，任一数据源失败只记录 gap，不编造。

接口清单
  1) 主力连续日线   ak.futures_zh_daily_sina(symbol="RB0")            新浪
  2) 全合约实时行情 ak.futures_zh_realtime_sina(symbol="螺纹钢")       新浪（用于期限结构 + 识别主力合约）
  3) 现货价与基差   ak.futures_spot_price(date="YYYYMMDD")             生意社/新浪（全市场一次返回）
  4) 交易所库存     ak.futures_inventory_em(symbol="螺纹钢")           东方财富
  5) 前20席位持仓   ak.futures_hold_pos_sina(symbol="多单持仓", contract="RB2705", date="YYYYMMDD")  新浪龙虎榜
"""

import os
import time
import datetime as dt
from pathlib import Path

import pandas as pd

try:
    import akshare as ak
except Exception as exc:  # pragma: no cover
    ak = None
    _AK_ERROR = repr(exc)

ROOT = Path(__file__).resolve().parent.parent
CACHE_DIR = ROOT / "data" / "cache"


def _cached_daily(code: str, max_age_hours: float = 8.0):
    """主力连续日线本地缓存（当天数据落地后避免重复请求）"""
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    fp = CACHE_DIR / f"{code}_daily.csv"
    if fp.exists():
        age = (time.time() - fp.stat().st_mtime) / 3600.0
        if age <= max_age_hours:
            try:
                df = pd.read_csv(fp, parse_dates=["date"])
                if len(df) > 200:
                    return df, True
            except Exception:
                pass
    return None, False


def _save_daily(code: str, df: pd.DataFrame):
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    fp = CACHE_DIR / f"{code}_daily.csv"
    df.to_csv(fp, index=False, encoding="utf-8-sig")


def get_daily(code: str, use_cache: bool = True):
    """主力连续日线: date, open, high, low, close, volume, hold, settle"""
    if use_cache:
        df, hit = _cached_daily(code)
        if hit:
            return df
    df = ak.futures_zh_daily_sina(symbol=f"{code}0")
    df = df.copy()
    df["date"] = pd.to_datetime(df["date"])
    for c in ["open", "high", "low", "close", "volume", "hold", "settle"]:
        if c in df.columns:
            df[c] = pd.to_numeric(df[c], errors="coerce")
    df = df.dropna(subset=["close"]).sort_values("date").reset_index(drop=True)
    _save_daily(code, df)
    return df


def get_realtime(meta: dict):
    """全合约实时行情（期限结构 + 主力合约识别）"""
    name = meta.get("sina") or meta.get("name")
    if not name:
        return None
    return ak.futures_zh_realtime_sina(symbol=name)


def pick_dominant(realtime: pd.DataFrame, code: str):
    """在实时行情表里挑出主力合约（持仓量最大的单个合约）。"""
    if realtime is None or realtime.empty:
        return None, None
    df = realtime.copy()
    df["symbol"] = df["symbol"].astype(str)
    df = df[df["symbol"] != f"{code}0"]
    df = df[df["symbol"].str.startswith(code)]
    # 只要形如 RB2705 的合约
    df = df[df["symbol"].str.len() >= len(code) + 3]
    if df.empty:
        return None, None
    df["position"] = pd.to_numeric(df["position"], errors="coerce")
    df = df.sort_values("position", ascending=False)
    row = df.iloc[0]
    return str(row["symbol"]), row


def get_spot_price(trade_date: str, code: str, lookback_days: int = 7):
    """取某交易日全市场现货价/基差表，返回该品种的一行 dict。"""
    d = dt.datetime.strptime(trade_date, "%Y%m%d")
    for i in range(lookback_days):
        ds = (d - dt.timedelta(days=i)).strftime("%Y%m%d")
        try:
            df = ak.futures_spot_price(date=ds)
        except Exception:
            continue
        if df is None or df.empty:
            continue
        hit = df[df["symbol"].astype(str).str.upper() == code.upper()]
        if not hit.empty:
            row = hit.iloc[0].to_dict()
            row["_date"] = ds
            return row
    return None


def get_inventory(meta: dict):
    """交易所库存（东财）：返回最新库存、日增减、20日变化率等"""
    for nm in [meta.get("name"), meta.get("sina")]:
        if not nm:
            continue
        try:
            df = ak.futures_inventory_em(symbol=nm)
        except Exception:
            continue
        if df is None or df.empty:
            continue
        df = df.copy()
        df["日期"] = pd.to_datetime(df["日期"])
        df = df.sort_values("日期").reset_index(drop=True)
        df["库存"] = pd.to_numeric(df["库存"], errors="coerce")
        # 数据质量守卫：最新值为 0（常见于仓单清零/换月/接口缺数）不能当作「库存大降→偏多」
        df_valid = df[df["库存"] > 0]
        if df_valid.empty:
            continue
        last = df_valid.iloc[-1]
        if df.iloc[-1]["库存"] <= 0:
            # 最新为 0：记为缺口，避免把接口异常当成基本面信号
            return {"glitch": True, "date": df.iloc[-1]["日期"].strftime("%Y-%m-%d"), "inventory": 0.0}
        out = {
            "source": "东方财富",
            "date": last["日期"].strftime("%Y-%m-%d"),
            "inventory": float(last["库存"]),
            "chg_1d": float(last["增减"]) if pd.notna(last.get("增减")) else None,
        }
        if len(df_valid) > 21:
            base = float(df_valid["库存"].iloc[-21])
            if base:
                chg = round((out["inventory"] / base - 1) * 100, 2)
                out["chg_20d_pct"] = chg
                if abs(chg) > 60:
                    out["outlier"] = True
        if len(df_valid) >= 120:
            s = df_valid["库存"].tail(250)
            out["pctile_250"] = round(float((s <= out["inventory"]).mean()) * 100, 1)
        out["history"] = df_valid.tail(60)[["日期", "库存"]].assign(日期=lambda x: x["日期"].dt.strftime("%Y-%m-%d")).to_dict("records")
        return out
    return None


def get_top20(code: str, contract: str, trade_date: str, lookback_days: int = 4):
    """前20席位多空持仓（龙虎榜）"""
    if not contract:
        return None
    d = dt.datetime.strptime(trade_date, "%Y%m%d")
    for i in range(lookback_days):
        ds = (d - dt.timedelta(days=i)).strftime("%Y%m%d")
        try:
            long_df = ak.futures_hold_pos_sina(symbol="多单持仓", contract=contract, date=ds)
            short_df = ak.futures_hold_pos_sina(symbol="空单持仓", contract=contract, date=ds)
        except Exception:
            continue
        if long_df is None or short_df is None or long_df.empty or short_df.empty:
            continue
        try:
            long_sum = float(pd.to_numeric(long_df["多单持仓"], errors="coerce").sum())
            short_sum = float(pd.to_numeric(short_df["空单持仓"], errors="coerce").sum())
            long_chg = float(pd.to_numeric(long_df["比上交易增减"], errors="coerce").sum())
            short_chg = float(pd.to_numeric(short_df["比上交易增减"], errors="coerce").sum())
        except Exception:
            continue
        return {
            "date": ds,
            "contract": contract,
            "long_top20": long_sum,
            "short_top20": short_sum,
            "net": long_sum - short_sum,
            "net_chg": long_chg - short_chg,
            "long_chg": long_chg,
            "short_chg": short_chg,
            "top_long": long_df.head(5)[["会员简称", "多单持仓", "比上交易增减"]].to_dict("records"),
            "top_short": short_df.head(5)[["会员简称", "空单持仓", "比上交易增减"]].to_dict("records"),
        }
    return None


def fetch_bundle(code: str, meta: dict, trade_date: str = None):
    """一次性取齐某品种所需数据；返回 dict（含 gaps 列表）"""
    gaps = []
    bundle = {"code": code, "meta": meta, "gaps": gaps}

    if ak is None:
        raise RuntimeError(f"akshare 未安装或导入失败: {_AK_ERROR}")

    # 1) 日线
    daily = get_daily(code)
    bundle["daily"] = daily
    last_date = daily["date"].iloc[-1]
    bundle["trade_date"] = last_date.strftime("%Y-%m-%d")
    td_str = trade_date or last_date.strftime("%Y%m%d")

    # 2) 实时全合约
    realtime, dominant_code, dominant_row = None, None, None
    try:
        realtime = get_realtime(meta)
        dominant_code, dominant_row = pick_dominant(realtime, code)
    except Exception as e:
        gaps.append(f"全合约实时行情获取失败：{type(e).__name__}: {str(e)[:80]}")
    bundle["realtime"] = realtime
    bundle["dominant_code"] = dominant_code
    bundle["dominant_row"] = None if dominant_row is None else dominant_row.to_dict()

    # 3) 基差
    try:
        basis = get_spot_price(td_str, code)
    except Exception as e:
        basis = None
        gaps.append(f"基差数据获取失败：{type(e).__name__}")
    if basis is None:
        gaps.append("基差数据缺失（futures_spot_price 无该品种或当日未更新）")
    bundle["basis"] = basis

    # 4) 库存
    try:
        inv = get_inventory(meta)
    except Exception as e:
        inv = None
        gaps.append(f"库存数据获取失败：{type(e).__name__}")
    if inv is None:
        gaps.append("交易所库存数据缺失（futures_inventory_em 无该品种）")
    elif inv.get("glitch"):
        gaps.append(f"交易所库存最新值为 0（{inv.get('date')}，疑似仓单清零/接口缺数），库存因子不参与打分")
    elif inv.get("outlier"):
        gaps.append(f"库存20日变化 {inv.get('chg_20d_pct')}% 幅度较大（可能是仓单集中注册/注销），已按 ±10% 截断打分，建议人工核实")
    bundle["inventory"] = inv

    # 5) 龙虎榜
    top20 = None
    contract_for_rank = dominant_code or (basis or {}).get("dominant_contract")
    if contract_for_rank:
        try:
            top20 = get_top20(code, str(contract_for_rank).upper(), td_str)
        except Exception as e:
            gaps.append(f"龙虎榜获取失败：{type(e).__name__}")
    if top20 is None:
        gaps.append("前20席位持仓（龙虎榜）缺失")
    bundle["top20"] = top20

    return bundle


if __name__ == "__main__":
    import sys, json
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from varieties import resolve

    q = sys.argv[1] if len(sys.argv) > 1 else "RB"
    code, meta = resolve(q)
    b = fetch_bundle(code, meta)
    print("code:", code, meta["name"], "trade_date:", b["trade_date"])
    print("daily:", b["daily"].shape, b["daily"].tail(2).to_string())
    print("dominant:", b["dominant_code"])
    print("basis:", {k: b["basis"].get(k) for k in ["_date", "spot_price", "dominant_contract", "dom_basis_rate", "near_basis_rate"]} if b["basis"] else None)
    print("inventory:", {k: v for k, v in (b["inventory"] or {}).items() if k != "history"})
    print("top20:", {k: v for k, v in (b["top20"] or {}).items() if k not in ("top_long", "top_short")})
    print("gaps:", b["gaps"])
