# 期货投顾 Agent · futures-invest-advisor

> 输入一个期货品种 → 自动取数 → 六组因子打分 → 投委会交叉验证 → 自检门禁 → 输出一份可追溯的操作参考。
> 也可以反过来：全品种扫描，直接看今天哪些品种出现了方向信号。

**仅用于量化研究与自我复盘，不构成投资建议。**

[![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)](#)
[![Data](https://img.shields.io/badge/Data-akshare-2E8B57)](#)
[![Mode](https://img.shields.io/badge/Mode-Research%20Only-orange)](#)

---

## ✨ 这是什么

一个面向国内商品期货的规则化研究助手：全部用 akshare 免费接口（零账号），只用日频公开数据、只用 t 日及之前的信息，所有结论都能追溯到具体因子读数。

**核心流水线（固定 6 步，单入口 `agent.py`）**

```
① 解析品种（代码 / 中文名 / 别名）
② 取数：主力连续日线 / 全合约实时（期限结构+主力识别）/ 现货基差 / 交易所库存 / 前 20 席位
③ 六组因子打分 → 综合评分、方向、置信度、关键价位、操作区间、仓位手数
④ 投委会：趋势派 / 结构派 / 资金派 / 反转派 四票 + 风控派提示（交叉验证）
⑤ 季节性、波动分位、持仓分位、相关快讯（只做背景，不计分）
⑥ 自检门禁：字段、数值、方向一致性、免责声明硬校验，不通过则禁止输出建议
```

缺失的数据只记入 `gaps`、不编造；缺失的因子组自动剔除权重并重新归一。

---

## 🔍 能做什么

| 能力 | 命令 |
| --- | --- |
| 单品种精简结论 | `python scripts\agent.py RB --brief` |
| 单品种完整研报 | `python scripts\agent.py RB`（同时写入 `reports/`、`data/last_RB.json`、`data/ledger.csv`） |
| 多品种对比 | `python scripts\agent.py RB CU AU` |
| 按板块扫描 | `python scripts\agent.py --scan --sector 黑色 有色` |
| 全品种扫描 | `python scripts\agent.py --scan --all --actionable`（只列有方向/点位的品种） |
| 自定义仓位 | `python scripts\agent.py RB --capital 500000 --risk 1.5` |
| 因子体检 | `python scripts\backtest.py --since 2018-01-01`（IC / 分层 / 分年度稳定性） |

单品种输出包含：方向与综合评分、置信度、关键价位、入场 / 止损 / 目标 / 盈亏比、仓位手数、投委会票数、风控提示、失效条件、数据来源与缺口。

---

## 🧠 六组因子

| 组 | 默认权重 | 包含因子（示例） |
| --- | ---: | --- |
| T 趋势 | 30 | 均线排列、MA20 斜率、ADX 方向强度、12-1 动量、55 日通道位置、MACD 零轴上金叉 |
| C 期限结构 | 20 | 主力→最远月年化斜率、主力基差率（按国内商品实证校准方向） |
| O 持仓资金 | 15 | 量仓价配合（5 日）、前 20 席位净持仓 |
| R 反转 | 20 | 5 日反转、RSI14、布林带 z |
| V 量能 | 5 | 5 日 / 20 日量比 × 短期方向 |
| S 库存 | 10 | 交易所库存 20 日变化（±10% 截断、异常值守卫） |

- **市场状态自适应**：ADX ≥ 25 视为趋势市，趋势组 ×1.25、反转组 ×0.7；ADX ≤ 20 则相反。
- **方向分档**：综合分（-100 ~ +100）分强多 / 偏多 / 震荡 / 偏空 / 强空，并给出对应的入场区间、1.8×ATR 止损、1.5×ATR / 2.5×ATR 目标与仓位测算。
- **历史回测只覆盖可复现的因子**（T / O1 / R / V / S），期限结构、基差与龙虎榜免费接口只有当日快照，因此不参与历史回测。

---

## 📁 目录结构

```text
futures-invest-advisor/
├─ config.yaml                 权重、阈值、品种映射等参数
├─ requirements.txt
└─ advisor/
   ├─ AGENT.md                 角色定义、装配清单（吸收了哪些开源做法）、扩展点
   └─ scripts/
      ├─ agent.py               ★ 单入口：单品种研报 / 批量扫描 / 台账
      ├─ varieties.py           品种映射（约 70 个：代码 ↔ 中文名 ↔ 新浪接口名 ↔ 合约乘数）
      ├─ fetch_data.py          五路数据抓取 + 缓存 + 缺口记录
      ├─ factor_engine.py       六组因子计算、regime 自适应、综合评分与操作区间
      ├─ committee.py           投委会四角色投票 + 风控派提示
      ├─ extras.py              季节性 / 波动分位 / 持仓分位 / 快讯（不计分）
      ├─ selfcheck.py           输出前自检门禁（硬错误 / 软提示）
      ├─ analyze.py             Markdown 研报渲染
      └─ backtest.py            因子历史体检（IC / 分层 / 五分位 / 信号级）
```

> 仓库只包含代码。`data/`（行情缓存、当日快照、台账）、`reports/` 等运行产物不入库，首次运行会自动抓取。

---

## 🚀 快速开始

```powershell
git clone https://github.com/zouxqq/futures-invest-advisor.git
cd futures-invest-advisor
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

```powershell
cd advisor

# 一份螺纹钢的精简结论卡片
python scripts\agent.py RB --brief

# 一份完整研报（Markdown 打印并落盘）
python scripts\agent.py 螺纹钢

# 扫描黑色系，只看有方向/点位的品种
python scripts\agent.py --scan --sector 黑色 --actionable

# 因子历史体检
python scripts\backtest.py --since 2018-01-01
```

---

## ⚠️ 已知边界与风险

- 因子权重与阈值是在历史样本上选定的，存在样本内偏差；回测数字不代表未来收益。
- 期限结构、基差、龙虎榜为当日快照，换一天重跑读数会变；数据缺失会明确写进 `gaps`。
- 免费接口可能改版或失效，脚本以 `gaps`、自检与退出码（2 = 品种无法识别，3 = 自检未通过）暴露问题。
- 本项目不代下单、不自动交易、不承诺收益，所有输出仅供研究参考。

---

## 🗺️ 后续计划

- [ ] 数据流水线：盘后抓取 → 主力连续拼接（收益率复权）→ DuckDB → 全品种横截面强弱打分
- [ ] 本地网页看板（历史任意交易日回看、多空候选、板块强弱）
- [ ] P4 主组合每日扫描与更多规则化策略回测脚本整理入库
