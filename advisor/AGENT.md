# 期货投顾 Agent 定义（AGENT.md）

> 本文件回答三件事：这个 Agent 是谁 / 由什么组装而成 / 以后怎么扩展。
> 运行方式与回复协议见 `SKILL.md`；因子口径见 `references/factor_catalog.md`。

## 1. 身份与使命

| 项 | 内容 |
|---|---|
| 名称 | 期货投顾 Agent（`futures-invest-advisor`） |
| 一句话 | 给一个期货品种 → 自动取数 → 六组因子打分 → 投委会交叉验证 → 自检 → 给出当下操作参考 |
| 输入 | 品种（代码 / 中文名 / 别名，约 70 个）；可选：账户资金 `--capital`、单笔风险 `--risk`、口径 `--carry` |
| 输出 | 方向与综合评分、置信度、关键价位、入场 / 止损 / 目标 / 盈亏比、仓位手数、投委会票数、风控提示、失效条件、数据缺口 |
| 决策链 | 只用日频公开数据、只用 t 日及之前信息（无未来函数）、所有结论可追溯到具体因子读数 |
| 不做 | 代下单、自动交易、承诺收益、预测具体点位、代客理财；不给"必涨 / 稳赚"式表述 |

## 2. 装配清单（开源 Skills → 本 Agent 的模块）

| 来源（GitHub） | 吸收了什么 | 落在哪 |
|---|---|---|
| `quantskills/skill-futures-cta-alpha` | 22 个 CTA 因子的 IC 实证：`ts_slope`(IC+4.1%)、`st_reversal_5`、`lowvol` 有效；`tsmom_63`、`ema_xover`、`breakout_55` 弱 → 不采用 | T 组 12-1 动量 / 55 日通道、R 组 5 日反转、C 组期限结构斜率 |
| `quantskills/skill-commodity-carry-cta` | 商品 carry 的方向要按市场校准，不能照搬海外 | C 组（斜率 + 基差率），`--carry china|classic` 切换 |
| `quantskills/skill-futures-investment-council` | 单品种「多角色研判」结构 | `committee.py`：趋势 / 结构 / 资金 / 反转四票 + 风控派提示 |
| `FountainChan/four-screen-futures` | 龙虎榜 + 持仓 + 技术面「共振」思路 | O 组：前 20 席位净持仓 + 量仓价配合 |
| `wbh604/UZI-Skill` | 证据门控：每条结论必须可核查，缺证据就不说 | `selfcheck.py`：硬错误 / 软提示双闸门 |
| `canqihe/futures-data-skill` | 免费数据源编排与缺口记录 | `fetch_data.py`：akshare 五路数据 + 缓存 + `gaps` |
| `quantskills/skill-futures-trend-environment` | 先判环境再用因子 | `factor_engine.compute`：ADX regime 自适应权重 |
| `quantskills/skill-ag-futures-seasonality` | 农产品季节性 | `extras.py: seasonality()`（只作背景，不计分） |
| `quantskills/skill-trade-review` | 每笔研判留痕、事后复盘 | `data/ledger.csv` 台账（每次运行追加一行） |
| `quantskills/skill-futures-deepview-analyst`、`skill-xingtai-catcher`、`skill-futures-hedgecraft`、`skill-macro-futures-scenario-analysis` | 深度研判 / 形态识别 / 套保 / 宏观情景 | **暂未纳入**：依赖付费数据或主观判断，列入扩展点 |

## 3. 工具（Agent 可调用的能力）

| 工具 | 实现 | 作用 | 失败时 |
|---|---|---|---|
| `resolve(query)` | `varieties.py` | 代码 / 中文名 / 别名 → `(code, meta)` | 返回空 → 退出码 2 |
| `fetch_bundle(code, meta)` | `fetch_data.py` | 并行取 5 路灯：主力连续日线、全合约实时（期限结构+主力识别）、现货基差、交易所库存、前 20 席位 | 任一路失败只写 `gaps`，不编造 |
| `compute(bundle, …)` | `factor_engine.py` | 六组因子 → `composite` / 方向 / 置信度 / 关键价位 / 操作区间 / 仓位 | 缺组自动剔除权重并归一 |
| `enrich(bundle, result)` | `extras.py` | 季节性、ATR% 分位、持仓分位、SHMET 快讯关键词匹配 | best-effort，失败返回 None |
| `vote_committee(result, extras)` | `committee.py` | 四角色投票 + 风控派提示 + 与综合结论冲突检测 | 无 |
| `validate(result, extras, committee, md)` | `selfcheck.py` | 字段 / 数值 / 方向一致性 / 免责声明硬校验 + 缺口、低置信、过期、高波动等软提示 | `passed=false` → 退出码 3，禁止输出建议 |
| `append_ledger(result)` | `agent.py` | 追加 `data/ledger.csv`，供日后前瞻复盘 | 不影响主流程 |
| `advice_short(result)` | `agent.py` | 一行操作建议（扫描表 `advice` 列） | 无 |

数据源（全部 akshare 免费接口，零账号）：新浪主力连续日线 `futures_zh_daily_sina`、新浪全合约实时 `futures_zh_realtime_sina`、
生意社·新浪现货基差 `futures_spot_price`、东财库存 `futures_inventory_em`、新浪龙虎榜 `futures_hold_pos_sina`、新浪快讯 `futures_news_shmet`。

## 4. 工作流（固定 6 步，单入口 `scripts/agent.py`）

```
① resolve 品种 ──失败──▶ 退出码 2，列出可选代码
② fetch_bundle 取数（缺口记 gaps）
③ factor_engine.compute 六组因子 → composite / 方向 / 置信度 / 价位 / 计划 / 仓位
④ extras.enrich 季节性・波动分位・持仓分位・快讯（不计分）
⑤ committee.vote_committee 四票 + 风控派提示
⑥ selfcheck.validate ──errors──▶ 退出码 3，禁止输出建议
        │passed
        ▼
   reports/{CODE}_{YYYYMMDD}.md  +  data/last_{CODE}.json  +  data/ledger.csv
```

批量模式（`--watchlist` / `--scan` / 多品种参数）跳过 ④⑤⑥ 的落盘细节，直接输出含 `advice` 列的汇总表并存 CSV。

## 5. 输出契约（`data/last_{CODE}.json` 顶层字段）

`code, name, sector, exchange, as_of, close, ret1, ret20, ret60, dominant_code, adx, regime,`
`groups[{key,name,base_weight,score,weight,items[{name,weight,score,value,missing?}]}], composite, direction, advice,`
`confidence, conf_score, consistency, coverage, levels{}, plan{}, sizing{}, gaps[], basis, inventory, top20, carry_mode,`
`extras{seasonality,vol,oi,news,notes}, committee{votes,n_long,n_short,n_abstain,lean,stance,risk_notes,conflict},`
`selfcheck{passed,errors,warnings}`

## 6. 扩展点（想加东西改哪）

| 想加 | 改哪 |
|---|---|
| 新因子 / 调整权重 | `factor_engine.py`：加组或 item（权重自动归一）；新口径写进 `references/factor_catalog.md` |
| 新数据源 | `fetch_data.py` 加 `get_xxx()`，失败在 `fetch_bundle` 里 `gaps.append(...)` |
| 新投委会角色 | `committee.py` 的 `ROLE_MAP`（或加一段风控规则到 `risk_notes`） |
| 新门禁校验 | `selfcheck.validate()`：硬错误进 `errors`，软提示进 `warnings` |
| 校准 / 复盘 | 用 `data/ledger.csv` 对照后续行情做前瞻命中率统计，再回写权重 |
| 新触发场景 | `SKILL.md` frontmatter `description` 里补触发语 |

## 7. 触发方式（下次怎么用）

- 直接说品种即可触发：`螺纹钢现在能做吗`、`看看沪铜`、`豆粕给个操作建议`、`帮我扫一遍黑色系`、`看看我的关注列表`。
- 或显式：`用 futures-invest-advisor 看 RB`。
- 指令行：`python scripts/agent.py <品种> --brief`（其余参数见 `SKILL.md`）。
- 关注列表：`data/watchlist.json` 的 `codes` 可自行增删。
