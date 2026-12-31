# -*- coding: utf-8 -*-
"""
期货投顾 Agent —— 单入口编排器

一条命令完成：解析品种 → 自动取数 → 六组因子打分 → 投委会投票 → 自检门禁 → 报告 / JSON / 台账。

用法（在 skill 根目录执行）：
    python scripts/agent.py 螺纹钢                    # 完整研报（Markdown 打印 + 落盘）
    python scripts/agent.py RB --brief                # 精简结论卡片（适合直接贴给用户）
    python scripts/agent.py RB --capital 500000 --risk 1.5
    python scripts/agent.py RB --carry classic        # 期限结构改用传统方向
    python scripts/agent.py RB --no-cache             # 强制重新取数
    python scripts/agent.py RB --json                 # 只输出结构化 JSON
    python scripts/agent.py RB CU AU                  # 多品种 → 汇总表
    python scripts/agent.py --watchlist               # 关注列表（data/watchlist.json）→ 汇总表
    python scripts/agent.py --scan --sector 黑色 有色
    python scripts/agent.py --scan --codes RB,CU,AU
    python scripts/agent.py --scan --all --actionable   # 全品种扫描，只列有方向/点位的品种

输出：
    reports/{CODE}_{YYYYMMDD}.md     完整研报（单品种）
    data/last_{CODE}.json            结构化结果（含 extras / committee / selfcheck）
    data/ledger.csv                  研判台账（每跑一次追加一行，供日后复盘校准）
    data/scan_{YYYYMMDD}.csv         扫描结果（含 advice 列）
退出码：0 正常；2 品种无法识别；3 自检未通过（禁止输出操作建议）
"""

import argparse
import csv
import datetime as dt
import json
import sys
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

ROOT = HERE.parent
DATA_DIR = ROOT / "data"
REPORTS = ROOT / "reports"

from varieties import resolve  # noqa: E402
import fetch_data  # noqa: E402
import factor_engine  # noqa: E402
import analyze  # noqa: E402
import extras as extras_mod  # noqa: E402
import committee as committee_mod  # noqa: E402
import selfcheck  # noqa: E402

DEFAULT_POOL = [
    "RB", "I", "JM", "J", "HC", "FG", "SA",
    "CU", "AL", "ZN", "NI", "AO",
    "AU", "AG",
    "SC", "TA", "MA", "PP", "RU", "BU",
    "M", "Y", "P", "C", "SR", "CF", "JD", "LH",
    "LC", "SI", "PS",
]

LEDGER_COLS = ["run_at", "as_of", "code", "name", "close", "score", "direction", "confidence",
               "conf_score", "regime", "side", "entry_lo", "entry_hi", "stop", "target1",
               "target2", "rr", "lots", "carry", "gaps_n"]


# ---------------- 渲染 ----------------

def _extra_sections(r: dict, ex: dict, cm: dict) -> str:
    out = []
    out.append("## 六、投委会投票（多视角交叉验证）")
    out.append("")
    out.append("| 角色 | 组得分 | 票向 | 主要依据 |")
    out.append("|---|---:|---|---|")
    for v in cm["votes"]:
        out.append(f"| {v['role']} | {v['score']:+.2f} | {v['vote']} | {v['reason']} |")
    out.append("")
    out.append(f"票数：多 {cm['n_long']} / 空 {cm['n_short']} / 弃权 {cm['n_abstain']} → **{cm['stance']}**")
    if cm.get("conflict"):
        out.append("")
        out.append("> ⚠️ 投委会票向与综合评分方向不一致，结论降级为轻仓 / 观望。")
    out.append("")
    out.append("**风控派提示**")
    out.append("")
    for n in cm.get("risk_notes", []):
        out.append(f"- {n}")
    out.append("")

    out.append("## 七、季节性与波动位置（背景信息，不计分）")
    out.append("")
    s = ex.get("seasonality")
    if s:
        out.append(f"- 季节性：{s['month']} 月，近 {s['n_years']} 年样本，平均 {s['avg_ret_pct']:+.2f}%，上涨概率 {s['win_rate']:.1f}%")
    else:
        out.append("- 季节性：样本不足或计算失败")
    v = ex.get("vol")
    if v:
        out.append(f"- 波动位置：ATR% {v['atr_pct']:.2f}%，近 {v['n']} 日分位 {v['pctile_250']:.0f}%")
    o = ex.get("oi")
    if o:
        chg = f"，20日 {o['chg_20d_pct']:+.1f}%" if o.get("chg_20d_pct") is not None else ""
        out.append(f"- 持仓位置：{o['oi']:,.0f} 手，近 250 日分位 {o['pctile_250']:.0f}%{chg}")
    if ex.get("notes"):
        out.append(f"- 备注：{'；'.join(ex['notes'])}")
    out.append("")

    out.append("## 八、相关资讯（新浪 SHMET 最新快讯关键词匹配，仅作背景，不参与打分）")
    out.append("")
    news = ex.get("news")
    if news:
        for n in news:
            out.append(f"- {n['time']} {n['title']}")
    else:
        out.append("- 最近快讯中未匹配到该品种相关标题（或接口不可用）")
    out.append("")
    return "\n".join(out)


def render_full(r: dict, ex: dict, cm: dict) -> str:
    base = analyze.render_markdown(r)
    extra = _extra_sections(r, ex, cm)
    if "## 六、数据来源与缺口" in base:
        return base.replace("## 六、数据来源与缺口", extra + "\n## 九、数据来源与缺口", 1)
    return base + "\n" + extra


def brief_text(r: dict) -> str:
    L = r["levels"]
    p = r["plan"]
    c = r["committee"]
    s = r["selfcheck"]
    ex = r.get("extras") or {}
    lines = [
        f"【{r['name']}（{r['code']}）】数据截至 {r['as_of']}｜主力 {r.get('dominant_code') or '—'}",
        f"结论：{r['direction']}（评分 {r['composite']:+.1f}/100，置信度 {r['confidence']}，{r['regime']}，ADX {r['adx']}）",
        f"最新价 {r['close']}（当日 {r['ret1']:+.2f}%｜20日 {r['ret20']:+.2f}%｜60日 {r['ret60']:+.2f}%）",
    ]
    if p["side"] in ("做多", "做空"):
        sz = r.get("sizing") or {}
        lines.append(f"操作：{p['side']}｜入场 {p['entry_zone'][0]}~{p['entry_zone'][1]}｜止损 {p['stop']}"
                     f"｜目标 {p['target1']} / {p['target2']}｜盈亏比 {p['rr']}:1")
        if sz:
            lines.append(f"仓位：{sz.get('capital', 0):,.0f} 元 × {sz.get('risk_pct')}% → {sz.get('lots')} 手"
                         f"（每手止损约 {sz.get('risk_per_lot', 0):,.0f} 元）")
    else:
        lines.append(f"操作：观望｜上破 {p['up_trigger']} 转偏多，下破 {p['down_trigger']} 转偏空｜区间内不参与")
    gtxt = "｜".join(f"{g['key']} {0.0 if g.get('missing') else g['score']:+.2f}" for g in r["groups"])
    lines.append("因子：" + gtxt)
    lines.append(f"投委会：多 {c['n_long']} / 空 {c['n_short']} / 弃 {c['n_abstain']} → {c['stance']}")
    lines.append(f"关键位：MA20 {L['ma20']}｜MA60 {L['ma60']}｜20日高 {L['hi20']} / 低 {L['lo20']}"
                 f"｜ATR {L['atr14']}（{L['atr_pct']}%）")
    se = ex.get("seasonality")
    if se:
        lines.append(f"季节性：{se['month']} 月近 {se['n_years']} 年平均 {se['avg_ret_pct']:+.2f}%，胜率 {se['win_rate']:.1f}%")
    if s.get("warnings"):
        lines.append("提示：" + "；".join(s["warnings"]))
    lines.append("⚠️ 规则化因子模型研究输出，不构成投资建议；期货杠杆高，请独立决策、严格止损。")
    return "\n".join(lines)


def advice_short(r: dict) -> str:
    p = r["plan"]
    if p["side"] in ("做多", "做空"):
        return (f"{p['side']} {p['entry_zone'][0]:.0f}~{p['entry_zone'][1]:.0f} 损{p['stop']:.0f} "
                f"目标{p['target1']:.0f}/{p['target2']:.0f}")
    return f"观望 {p['down_trigger']:.0f}~{p['up_trigger']:.0f}"


# ---------------- 台账 ----------------

def append_ledger(r: dict, path: Path = None):
    path = path or (DATA_DIR / "ledger.csv")
    path.parent.mkdir(parents=True, exist_ok=True)
    p = r["plan"]
    sz = r.get("sizing") or {}
    row = {
        "run_at": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "as_of": r["as_of"], "code": r["code"], "name": r["name"], "close": r["close"],
        "score": r["composite"], "direction": r["direction"], "confidence": r["confidence"],
        "conf_score": r.get("conf_score"), "regime": r["regime"], "side": p.get("side"),
        "entry_lo": (p.get("entry_zone") or [None])[0] if p.get("entry_zone") else None,
        "entry_hi": (p.get("entry_zone") or [None, None])[1] if p.get("entry_zone") else None,
        "stop": p.get("stop"), "target1": p.get("target1"), "target2": p.get("target2"),
        "rr": p.get("rr"), "lots": sz.get("lots"), "carry": r.get("carry_mode"),
        "gaps_n": len(r.get("gaps") or []),
    }
    new_file = not path.exists()
    with path.open("a", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=LEDGER_COLS)
        if new_file:
            w.writeheader()
        w.writerow(row)


# ---------------- 单品种 ----------------

def process(query: str, args, save: bool = True):
    """返回 (final_dict, md, md_path)；无法识别品种时返回 (None, 错误信息, None)。"""
    code, meta = resolve(query)
    if not code:
        return None, f"无法识别的品种：{query}", None

    if args.no_cache:
        fp = fetch_data.CACHE_DIR / f"{code}_daily.csv"
        if fp.exists():
            fp.unlink()

    bundle = fetch_data.fetch_bundle(code, meta)
    result = factor_engine.compute(bundle, carry_mode=args.carry, capital=args.capital, risk_pct=args.risk)
    ex = extras_mod.enrich(bundle, result, with_news=not args.no_news)
    cm = committee_mod.vote_committee(result, ex)
    md = render_full(result, ex, cm)
    check = selfcheck.validate(result, ex, cm, md)

    final = dict(result)
    final["extras"] = ex
    final["committee"] = cm
    final["selfcheck"] = check

    md_path = None
    if save and check["passed"]:
        REPORTS.mkdir(parents=True, exist_ok=True)
        md_path = Path(args.out) if (args.out and len(getattr(args, "varieties", []) or []) == 1) else \
            REPORTS / f"{code}_{result['as_of'].replace('-', '')}.md"
        md_path.parent.mkdir(parents=True, exist_ok=True)
        md_path.write_text(md, encoding="utf-8")
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        (DATA_DIR / f"last_{code}.json").write_text(
            json.dumps(final, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
        if not args.no_ledger:
            append_ledger(final)
    return final, md, md_path


# ---------------- 批量（扫描 / 关注列表） ----------------

def run_scan(codes, args, out_path: Path = None):
    rows = []
    for q in codes:
        code, meta = resolve(q)
        if not code:
            print(f"  !! {q} 无法识别，跳过")
            continue
        try:
            bundle = fetch_data.fetch_bundle(code, meta)
            r = factor_engine.compute(bundle, carry_mode=args.carry, capital=args.capital, risk_pct=args.risk)
            g = {x["key"]: (0.0 if x.get("missing") else x["score"]) for x in r["groups"]}
            rows.append({
                "code": code, "name": r["name"], "sector": r["sector"], "date": r["as_of"],
                "close": r["close"], "ret20": r["ret20"], "score": r["composite"],
                "direction": r["direction"], "confidence": r["confidence"], "regime": r["regime"],
                "T": round(g.get("T", 0), 2), "C": round(g.get("C", 0), 2), "O": round(g.get("O", 0), 2),
                "R": round(g.get("R", 0), 2), "V": round(g.get("V", 0), 2), "S": round(g.get("S", 0), 2),
                "gaps": len(r["gaps"]), "advice": advice_short(r),
            })
            print(f"  ok {code} {r['name']} {r['composite']:+.1f} {r['direction']} | {advice_short(r)}")
        except Exception as e:
            print(f"  !! {code} 失败: {type(e).__name__}: {str(e)[:100]}")

    if not rows:
        print("无结果")
        return 1

    import pandas as pd
    df = pd.DataFrame(rows).sort_values("score", ascending=False).reset_index(drop=True)
    cols = ["code", "name", "sector", "close", "ret20", "score", "direction", "confidence",
            "regime", "T", "C", "O", "R", "V", "S", "gaps", "advice"]
    print("\n" + df[cols].to_string(index=False))

    if args.out:
        out = Path(args.out)
    else:
        out = DATA_DIR / f"scan_{df['date'].iloc[0].replace('-', '')}.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(out, index=False, encoding="utf-8-sig")
    print(f"\n[已保存] {out}")

    if getattr(args, "actionable", False):
        act = df[df["advice"].str.match(r"^(做多|做空)", na=False)].reset_index(drop=True)
        act_path = out.parent / f"actionable_{df['date'].iloc[0].replace('-', '')}.csv"
        act.to_csv(act_path, index=False, encoding="utf-8-sig")
        print(f"\n===== 可操作（有方向/点位）品种：{len(act)} 个 =====")
        if not act.empty:
            print(act[["code", "name", "sector", "close", "score", "direction", "confidence",
                       "regime", "gaps", "advice"]].to_string(index=False))
        print(f"[已保存] {act_path}")
    return 0


def load_watchlist():
    p = DATA_DIR / "watchlist.json"
    if not p.exists():
        return DEFAULT_POOL[:10]
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            data = data.get("codes") or data.get("default") or []
        return [str(x) for x in data]
    except Exception:
        return DEFAULT_POOL[:10]


# ---------------- CLI ----------------

def build_parser():
    ap = argparse.ArgumentParser(description="期货投顾 Agent：给一个品种 → 数据+因子+投委会+自检 → 操作参考")
    ap.add_argument("varieties", nargs="*", help="品种代码或中文名，可多个：RB / 螺纹钢 / 沪金")
    ap.add_argument("--watchlist", action="store_true", help="运行 data/watchlist.json 关注列表")
    ap.add_argument("--scan", action="store_true", help="扫描模式（配 --codes / --sector / --all，缺省用默认池）")
    ap.add_argument("--all", action="store_true", help="扫描全部有行情接口的商品品种（约 66 个，较慢）")
    ap.add_argument("--actionable", action="store_true", help="扫描后只输出有方向/操作点位的品种（非震荡）并另存 CSV")
    ap.add_argument("--codes", default=None, help="逗号分隔品种代码（scan 模式）")
    ap.add_argument("--sector", nargs="*", default=None, help="按板块筛选，如：黑色 有色")
    ap.add_argument("--capital", type=float, default=100000.0, help="账户资金（元），用于仓位测算")
    ap.add_argument("--risk", type=float, default=1.0, help="单笔最大亏损占比（%%）")
    ap.add_argument("--carry", choices=["china", "classic"], default="china", help="期限结构方向模式")
    ap.add_argument("--no-cache", action="store_true", help="忽略日线缓存强制重取")
    ap.add_argument("--no-news", action="store_true", help="跳过资讯抓取")
    ap.add_argument("--no-ledger", action="store_true", help="不写台账")
    ap.add_argument("--json", action="store_true", help="只输出结构化 JSON")
    ap.add_argument("--brief", action="store_true", help="输出精简结论卡片")
    ap.add_argument("--out", default=None, help="报告输出路径（单品种）或扫描 CSV 路径（批量）")
    return ap


def main(argv=None):
    args = build_parser().parse_args(argv)

    if args.watchlist:
        return run_scan(load_watchlist(), args)
    if args.scan:
        from varieties import VARIETIES
        if args.codes:
            codes = [c.strip() for c in args.codes.split(",") if c.strip()]
        elif args.sector:
            codes = [c for c, m in VARIETIES.items() if m["sector"] in args.sector and m.get("sina")]
        elif args.all:
            codes = [c for c, m in VARIETIES.items() if m["sector"] != "金融" and m.get("sina")]
        else:
            codes = DEFAULT_POOL
        return run_scan(codes, args)

    if not args.varieties:
        build_parser().print_help()
        return 2
    if len(args.varieties) > 1:
        return run_scan(args.varieties, args)

    final, md, md_path = process(args.varieties[0], args)
    if final is None:
        print(md)
        return 2
    if not final["selfcheck"]["passed"]:
        print("[自检未通过] 不输出操作建议：")
        for e in final["selfcheck"]["errors"]:
            print(f"  - {e}")
        print(json.dumps({k: v for k, v in final.items() if k != "markdown"}, ensure_ascii=False, indent=2, default=str))
        return 3

    if args.json:
        print(json.dumps(final, ensure_ascii=False, indent=2, default=str))
    elif args.brief:
        print(brief_text(final))
        if md_path:
            print(f"\n[完整研报] {md_path}")
    else:
        print(md)
        if md_path:
            print(f"\n[已保存] {md_path}")
            print(f"[已保存] {DATA_DIR / ('last_' + final['code'] + '.json')}")
    return 0


if __name__ == "__main__":
    sys.exit(main() or 0)
