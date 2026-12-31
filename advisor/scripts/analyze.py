# -*- coding: utf-8 -*-
"""
期货品种量化研判主入口。

用法：
    python analyze.py RB                      # 螺纹钢，输出 Markdown 到 examples/
    python analyze.py 螺纹钢 --capital 500000 --risk 1.5
    python analyze.py AU --json               # 只打印 JSON
    python analyze.py RB --no-cache           # 强制重新取数
    python analyze.py RB --carry classic      # 期限结构改用传统方向

输出：
    examples/{CODE}_{YYYYMMDD}.md   研报
    data/last_{CODE}.json           结构化结果（供其他程序复用）
"""

import argparse
import datetime as dt
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

ROOT = HERE.parent
EXAMPLES = ROOT / "examples"
DATA_DIR = ROOT / "data"

from varieties import resolve, EXCHANGE_CN  # noqa: E402
import fetch_data  # noqa: E402
import factor_engine  # noqa: E402


def _v(x, fmt="{:.2f}", dash="—"):
    if x is None:
        return dash
    try:
        return fmt.format(x)
    except Exception:
        return str(x)


def render_markdown(r: dict) -> str:
    L = r["levels"]
    name_cn = f"{r['name']}（{r['code']}）"
    now = dt.datetime.now().strftime("%Y-%m-%d %H:%M")
    dom = r.get("dominant_code") or "—"
    ex = EXCHANGE_CN.get(r.get("exchange"), r.get("exchange") or "")

    lines = []
    lines.append(f"# {name_cn} 期货量化研判报告")
    lines.append("")
    lines.append(f"> 数据截至 **{r['as_of']}** 收盘 ｜ 主力合约 **{dom}** ｜ 板块：{r['sector']}（{ex}） ｜ 生成时间 {now}")
    lines.append("")
    lines.append("## 一、结论摘要")
    lines.append("")
    lines.append("| 项目 | 结论 |")
    lines.append("|---|---|")
    lines.append(f"| 综合评分 | **{r['composite']:+.1f}** / 100（范围 -100 ~ +100） |")
    lines.append(f"| 方向判断 | **{r['direction']}** |")
    lines.append(f"| 置信度 | **{r['confidence']}**（一致度 {r['consistency']:.2f}，数据覆盖 {r['coverage'] * 100:.0f}%） |")
    lines.append(f"| 市场状态 | {r['regime']}（ADX 14 = {r['adx']}） |")
    lines.append(f"| 最新价 | {r['close']}（当日 {r['ret1']:+.2f}%，20日 {r['ret20']:+.2f}%，60日 {r['ret60']:+.2f}%） |")
    lines.append(f"| 核心判断 | {r['advice']} |")
    lines.append("")

    lines.append("## 二、六组因子打分明细")
    lines.append("")
    lines.append("> 组得分范围 -1 ~ +1（正=偏多，负=偏空）；权重为经市场状态调整后的实际权重（已对缺失组重新归一）。")
    lines.append("")
    lines.append("| 因子组 | 权重 | 组得分 | 信号 |")
    lines.append("|---|---:|---:|---|")
    for g in r["groups"]:
        if g.get("missing") and g["weight"] == 0:
            sig = "数据缺失，不参与"
        elif g["score"] >= 0.25:
            sig = "偏多"
        elif g["score"] <= -0.25:
            sig = "偏空"
        else:
            sig = "中性"
        lines.append(f"| {g['name']} | {g['weight']:.0f}% | {g['score']:+.2f} | {sig} |")
    lines.append("")

    for g in r["groups"]:
        lines.append(f"### {g['name']}（{g['score']:+.2f}，权重 {g['weight']:.0f}%）")
        lines.append("")
        lines.append("| 因子 | 当前读数 | 得分 |")
        lines.append("|---|---|---:|")
        for it in g["items"]:
            sc = "—" if it.get("missing") else f"{it['score']:+.2f}"
            lines.append(f"| {it['name']} | {it['value']} | {sc} |")
        lines.append("")

    lines.append("## 三、关键价位")
    lines.append("")
    lines.append("| 指标 | 数值 |")
    lines.append("|---|---:|")
    lines.append(f"| 最新收盘 | {L['close']} |")
    lines.append(f"| MA5 / MA20 / MA60 / MA120 | {L['ma5']} / {L['ma20']} / {L['ma60']} / {L['ma120']} |")
    lines.append(f"| 20日高 / 低 | {L['hi20']} / {L['lo20']} |")
    lines.append(f"| 60日高 / 低 | {L['hi60']} / {L['lo60']} |")
    lines.append(f"| ATR14（日均波幅） | {L['atr14']}（占价格 {L['atr_pct']}%） |")
    lines.append("")

    p = r["plan"]
    lines.append("## 四、操作参考（研究情景，非下单指令）")
    lines.append("")
    if p["side"] in ("做多", "做空"):
        lines.append(f"- **方向**：{p['side']}（对应结论：{r['direction']}）")
        lines.append(f"- **参考入场区间**：{p['entry_zone'][0]} ~ {p['entry_zone'][1]}")
        lines.append(f"- **止损**：{p['stop']}（距现价约 {abs(p['stop'] - L['close']) / L['close'] * 100:.1f}%，约 1.8×ATR）")
        lines.append(f"- **目标一 / 目标二**：{p['target1']} / {p['target2']}")
        lines.append(f"- **盈亏比（目标一）**：约 {p['rr']}:1")
        lines.append(f"- **执行提示**：{p['note']}")
        lines.append("")
        lines.append("**仓位测算（按账户资金与单笔风险上限估算）**")
        lines.append("")
        s = r["sizing"]
        lines.append(f"- 账户资金 {s['capital']:,.0f} 元，单笔最大亏损 {s['risk_pct']}% = {s['max_loss']:,.0f} 元")
        lines.append(f"- 每手止损金额 ≈ {s['risk_per_lot']:,.0f} 元（止损距离 × 合约乘数）")
        lines.append(f"- 建议手数：**{s['lots']} 手**，名义价值约 {s['notional']:,.0f} 元，保证金估算约 {s['margin_est']:,.0f} 元")
        lines.append(f"- 说明：{s['note']}")
    else:
        lines.append(f"- **当前不做方向性参与**（{r['direction']}）")
        lines.append(f"- **向上触发**：收盘站上 {p['up_trigger']}（20日高点）→ 重新评估偏多")
        lines.append(f"- **向下触发**：收盘跌破 {p['down_trigger']}（20日低点）→ 重新评估偏空")
        lines.append(f"- **说明**：{p['note']}")
    lines.append("")

    lines.append("## 五、失效条件（出现任一即下调结论）")
    lines.append("")
    lines.append(f"- 收盘价反向突破 MA20（{L['ma20']}）且伴随持仓增加 → 当前方向判断失效")
    lines.append(f"- ADX 跌破 20 且价格回到 20 日区间（{L['lo20']} ~ {L['hi20']}）内部 → 转为震荡，按观望处理")
    lines.append(f"- 单日波动超过 1.5×ATR（≈{L['atr14'] * 1.5:.0f} 点）且与信号方向相反 → 先离场观察")
    lines.append("- 龙虎榜/库存/基差等数据出现明显反转（如前20席位净持仓由多转空）→ 重新计算")
    lines.append("")

    lines.append("## 六、数据来源与缺口")
    lines.append("")
    lines.append(f"- 行情：新浪财经「{r['code']}0」主力连续日线（akshare `futures_zh_daily_sina`），截至 {r['as_of']}，共取近 {len(fetch_data.get_daily(r['code']))} 根K线")
    lines.append(f"- 期限结构/主力合约：新浪全合约实时行情（`futures_zh_realtime_sina`），主力 {dom}")
    lines.append("- 现货价/基差：生意社·新浪（`futures_spot_price`）")
    lines.append("- 交易所库存：东方财富（`futures_inventory_em`）")
    lines.append("- 前20席位持仓：新浪龙虎榜（`futures_hold_pos_sina`）")
    lines.append("")
    if r["gaps"]:
        lines.append("**数据缺口：**")
        for gp in r["gaps"]:
            lines.append(f"- {gp}")
    else:
        lines.append("**数据缺口：** 无")
    lines.append("")
    lines.append(f"> 期限结构方向模式：`{r['carry_mode']}`（china = 按中国商品实证「contango 偏多」；classic = 传统「backwardation 偏多」）")
    lines.append("")
    lines.append("---")
    lines.append("")
    lines.append("**免责声明**：本报告由规则化因子模型基于公开数据自动生成，仅用于量化研究与学习，不构成任何投资建议或收益承诺。期货为保证金交易，杠杆风险高，请结合自身风险承受能力独立决策。")
    lines.append("")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser(description="期货品种量化研判")
    ap.add_argument("variety", help="品种代码或中文名，如 RB / 螺纹钢 / 沪金 / AU")
    ap.add_argument("--capital", type=float, default=100000.0, help="账户资金（元），用于仓位测算")
    ap.add_argument("--risk", type=float, default=1.0, help="单笔最大亏损占比（%%）")
    ap.add_argument("--carry", choices=["china", "classic"], default="china", help="期限结构方向模式")
    ap.add_argument("--no-cache", action="store_true", help="忽略本地日线缓存，强制重新取数")
    ap.add_argument("--json", action="store_true", help="只输出 JSON")
    ap.add_argument("--out", default=None, help="报告输出路径（默认 examples/CODE_YYYYMMDD.md）")
    args = ap.parse_args()

    code, meta = resolve(args.variety)
    if not code:
        print(f"无法识别的品种：{args.variety}。请输入代码（如 RB）或中文名（如 螺纹钢）。")
        sys.exit(2)

    if args.no_cache:
        # 删除缓存以强制刷新
        fp = fetch_data.CACHE_DIR / f"{code}_daily.csv"
        if fp.exists():
            fp.unlink()

    bundle = fetch_data.fetch_bundle(code, meta)
    result = factor_engine.compute(bundle, carry_mode=args.carry, capital=args.capital, risk_pct=args.risk)

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2, default=str))
    else:
        md = render_markdown(result)
        EXAMPLES.mkdir(parents=True, exist_ok=True)
        out = Path(args.out) if args.out else EXAMPLES / f"{code}_{result['as_of'].replace('-', '')}.md"
        out.write_text(md, encoding="utf-8")
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        (DATA_DIR / f"last_{code}.json").write_text(json.dumps(result, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
        print(md)
        print(f"\n[已保存] {out}")
        print(f"[已保存] {DATA_DIR / f'last_{code}.json'}")


if __name__ == "__main__":
    main()
