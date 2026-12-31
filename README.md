# 期货投顾 Agent · futures-invest-advisor

> 输入一个期货品种 → 自动取数 → 六组因子打分 → 投委会交叉验证 → 自检门禁 → 输出一份可追溯的操作参考。
> 也可以反过来：全品种扫描，直接看今天哪些品种出现了符合规则的信号。

**仅用于量化研究与自我复盘，不构成投资建议。**

[![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)](#)
[![Data](https://img.shields.io/badge/Data-akshare-2E8B57)](#)
[![Mode](https://img.shields.io/badge/Mode-Research%20Only-orange)](#)

---

## ✨ 这是什么

面向国内商品期货的量化研究工具箱，能当成一个「会自己取数、自己打分、自己回测」的研究助理，由两块组成：

| 模块 | 位置 | 做什么 |
| --- | --- | --- |
| **投顾 Agent** | `advisor/` | 给品种出研报、多品种扫描、因子体检、策略回测 |
| **数据与看板** | `src/` `scripts/` `webapp.py` | 盘后抓数 → 重建主力连续 → 全品种打分 → HTML 报告 + 本地网页看板 |

数据全部来自 akshare 免费接口（主力连续日线、全合约期限结构、基差、库存、前 20 席位），零账号即可运行。

---

## 🔍 能做什么

- **单品种研报**：`python advisor/scripts/agent.py 螺纹钢 --brief`，输出方向、置信度、关键价位、入场 / 止损 / 目标 / 盈亏比、仓位手数、失效条件与数据缺口。
- **全品种扫描**：`python advisor/scripts/agent.py --scan --all --actionable`，只列出有方向、有点位的品种。
- **P4 主组合每日扫描**：`python advisor/scripts/p3_scan.py`，输出次日开盘买卖信号、当前应持仓、W 底观察与轮动持仓（组合 = S1 35% + S6 35% + K1 30%）。
- **因子体检与回测**：`python advisor/scripts/backtest.py --since 2018-01-01`，看因子 IC、分层收益与分年度稳定性；另有 MACD / 均线 / 布林带 / W 底等规则化策略回测脚本。
- **网页看板**：`python webapp.py 8765`，任意历史交易日切换、多空候选、板块强弱条形图、近 60 日迷你走势图，以及每 5 分钟刷新的盘中监控。
- **每日自动更新**：盘后增量抓取 → 重建主力连续 → 给未打分交易日补分 → 产出 HTML / CSV。

---

## 🧠 两套打分体系

**1）横截面强弱分（全品种排名）**

综合分 = 期限结构 60% + 趋势 30% + 持仓 10%，每个因子先做横截面稳健标准化（中位数 + MAD），再加权映射到 0–100。

| 因子 | 口径 | 20 日 IC |
| --- | --- | --- |
| 期限结构 carry | (近月−次近月)/次近月 × 365/间隔天数 | **0.078** |
| 趋势 trend | 20 日收益 + 60 日收益 + 相对 MA60 偏离 | 0.004 |
| 持仓 position | 持仓量 5 日变化 × 5 日涨跌方向 + 量比 | −0.006 |

权重不是拍脑袋：2022-12 至 2026-12 共 950 个交易日、60 个品种的 IC 检验显示期限结构是唯一强因子（t=11.3），所以权重从初始 45/25/30 调成 30/60/10，调整后综合分 20 日 IC 从 0.033 升到 0.066。

**2）单品种六组因子（投顾 Agent）**

趋势 / 期限结构 / 持仓资金 / 反转 / 量能 / 库存 → 综合评分与方向 → 四角色「投委会」（趋势、结构、资金、反转）投票 + 风控提示 → `selfcheck` 硬校验（字段、方向一致性、免责声明）通过后才允许输出建议。缺失的组会自动剔除权重并重新归一，不会硬塞 0 分。

---

## 📁 目录结构

```text
futures-invest-advisor/
├─ advisor/                    投顾 Agent
│  ├─ AGENT.md                 角色定义、装配清单、扩展点
│  ├─ references/              因子口径手册、报告模板
│  └─ scripts/
│     ├─ agent.py              单入口：单品种研报 / 批量扫描（核心）
│     ├─ factor_engine.py      六组因子计算与综合打分
│     ├─ fetch_data.py         五路数据抓取（akshare）+ 缺口记录
│     ├─ committee.py          投委会四角色投票
│     ├─ selfcheck.py          输出前自检门禁
│     ├─ analyze.py backtest.py 价位测算与因子历史体检
│     ├─ p3_scan.py            ★ P4 主组合每日扫描
│     └─ ...                   其余为策略研究与回测脚本
├─ src/
│  ├─ data/                    抓取标准化、主力连续（收益率拼接）、DuckDB 存取
│  ├─ factors/core.py          因子计算与稳健标准化
│  ├─ model/pipeline.py        打分流水线
│  └─ output/report.py         HTML / CSV 报告
├─ scripts/
│  ├─ 00_check_env.py          数据接口自检
│  ├─ 02_backfill.py           首次全量回补
│  ├─ 03_daily_update.py       每日更新
│  ├─ 04_quickcheck.py         因子 IC 检验
│  └─ run_daily.ps1            盘后自动更新（任务计划程序调用）
├─ webapp.py                   本地网页看板（Flask）
├─ config.yaml                 权重、阈值、品种映射等全部参数
└─ requirements.txt
```

> 仓库只包含代码。`data/`（DuckDB 数据库、行情缓存）、`logs/`、`reports/` 等运行产物不入库，首次运行会自动重新抓取。

---

## 🚀 快速开始

```powershell
git clone https://github.com/zouxqq/futures-invest-advisor.git
cd futures-invest-advisor
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

**跑一份品种研报：**

```powershell
python advisor\scripts\agent.py RB --brief
```

**跑一次全品种扫描：**

```powershell
python advisor\scripts\agent.py --scan --all --actionable
python advisor\scripts\p3_scan.py
```

**建库并打开看板：**

```powershell
python scripts\02_backfill.py --start 2021-12-01 --end 2026-12-10
python scripts\03_daily_update.py --no-fetch
python webapp.py 8765        # 浏览器打开 http://127.0.0.1:8765
```

---

## ⚠️ 已知边界

- 权重与阈值是在同一段历史样本上选定的，存在样本内偏差；回测数字不代表未来收益。
- 主力换月用**收益率拼接**而非价格拼接，改这段务必重跑质检。
- 大商所官网对程序访问返回 412，DCE 品种走新浪逐合约接口，暂无期限结构因子（权重自动重新归一）。
- 免费接口可能改版或失效；升级 akshare 后如报错，先跑 `scripts\00_check_env.py`。
- 本项目不代下单、不自动交易、不承诺收益，输出仅供研究参考。
