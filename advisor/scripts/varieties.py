# -*- coding: utf-8 -*-
"""
品种映射表：交易代码 <-> 中文名 <-> 新浪实时接口名 <-> 板块 <-> 合约乘数（参考值）

数据来源：ak.futures_symbol_mark()（新浪期货品种命名表）+ 交易所公开合约规则。
合约乘数仅用于「每手 1×ATR 波动金额」的估算，实际以交易所最新规则为准。
"""

VARIETIES = {
    # ---------------- 上期所 SHFE ----------------
    "CU": {"name": "沪铜", "sina": "沪铜", "sector": "有色", "multiplier": 5, "exchange": "SHFE"},
    "AL": {"name": "沪铝", "sina": "沪铝", "sector": "有色", "multiplier": 5, "exchange": "SHFE"},
    "ZN": {"name": "沪锌", "sina": "沪锌", "sector": "有色", "multiplier": 5, "exchange": "SHFE"},
    "PB": {"name": "沪铅", "sina": "沪铅", "sector": "有色", "multiplier": 5, "exchange": "SHFE"},
    "NI": {"name": "沪镍", "sina": "沪镍", "sector": "有色", "multiplier": 1, "exchange": "SHFE"},
    "SN": {"name": "沪锡", "sina": "沪锡", "sector": "有色", "multiplier": 1, "exchange": "SHFE"},
    "AO": {"name": "氧化铝", "sina": "氧化铝", "sector": "有色", "multiplier": 20, "exchange": "SHFE"},
    "AU": {"name": "沪金", "sina": "黄金", "sector": "贵金属", "multiplier": 1000, "exchange": "SHFE"},
    "AG": {"name": "沪银", "sina": "白银", "sector": "贵金属", "multiplier": 15, "exchange": "SHFE"},
    "RB": {"name": "螺纹钢", "sina": "螺纹钢", "sector": "黑色", "multiplier": 10, "exchange": "SHFE"},
    "HC": {"name": "热卷", "sina": "热轧卷板", "sector": "黑色", "multiplier": 10, "exchange": "SHFE"},
    "SS": {"name": "不锈钢", "sina": "不锈钢", "sector": "黑色", "multiplier": 5, "exchange": "SHFE"},
    "WR": {"name": "线材", "sina": "线材", "sector": "黑色", "multiplier": 10, "exchange": "SHFE"},
    "FU": {"name": "燃油", "sina": "燃油", "sector": "能化", "multiplier": 10, "exchange": "SHFE"},
    "BU": {"name": "沥青", "sina": "沥青", "sector": "能化", "multiplier": 10, "exchange": "SHFE"},
    "RU": {"name": "橡胶", "sina": "橡胶", "sector": "能化", "multiplier": 10, "exchange": "SHFE"},
    "BR": {"name": "丁二烯橡胶", "sina": "丁二烯橡胶", "sector": "能化", "multiplier": 5, "exchange": "SHFE"},
    "SP": {"name": "纸浆", "sina": "纸浆", "sector": "轻工", "multiplier": 10, "exchange": "SHFE"},
    # ---------------- 上期能源 INE ----------------
    "SC": {"name": "原油", "sina": "原油", "sector": "能化", "multiplier": 1000, "exchange": "INE"},
    "LU": {"name": "低硫燃料油", "sina": "低硫燃料油", "sector": "能化", "multiplier": 10, "exchange": "INE"},
    "NR": {"name": "20号胶", "sina": "20号胶", "sector": "能化", "multiplier": 10, "exchange": "INE"},
    "BC": {"name": "国际铜", "sina": "国际铜", "sector": "有色", "multiplier": 5, "exchange": "INE"},
    "EC": {"name": "集运指数", "sina": "集运指数(欧线)期货", "sector": "航运", "multiplier": 50, "exchange": "INE"},
    # ---------------- 大商所 DCE ----------------
    "A": {"name": "豆一", "sina": "豆一", "sector": "农产品", "multiplier": 10, "exchange": "DCE"},
    "B": {"name": "豆二", "sina": "豆二", "sector": "农产品", "multiplier": 10, "exchange": "DCE"},
    "M": {"name": "豆粕", "sina": "豆粕", "sector": "农产品", "multiplier": 10, "exchange": "DCE"},
    "Y": {"name": "豆油", "sina": "豆油", "sector": "农产品", "multiplier": 10, "exchange": "DCE"},
    "P": {"name": "棕榈油", "sina": "棕榈", "sector": "农产品", "multiplier": 10, "exchange": "DCE"},
    "C": {"name": "玉米", "sina": "玉米", "sector": "农产品", "multiplier": 10, "exchange": "DCE"},
    "CS": {"name": "玉米淀粉", "sina": "玉米淀粉", "sector": "农产品", "multiplier": 10, "exchange": "DCE"},
    "JD": {"name": "鸡蛋", "sina": "鸡蛋", "sector": "农产品", "multiplier": 10, "exchange": "DCE"},
    "LH": {"name": "生猪", "sina": "生猪", "sector": "农产品", "multiplier": 16, "exchange": "DCE"},
    "L": {"name": "塑料", "sina": "塑料", "sector": "能化", "multiplier": 5, "exchange": "DCE"},
    "V": {"name": "PVC", "sina": "PVC", "sector": "能化", "multiplier": 5, "exchange": "DCE"},
    "PP": {"name": "聚丙烯", "sina": "PP", "sector": "能化", "multiplier": 5, "exchange": "DCE"},
    "J": {"name": "焦炭", "sina": "焦炭", "sector": "黑色", "multiplier": 100, "exchange": "DCE"},
    "JM": {"name": "焦煤", "sina": "焦煤", "sector": "黑色", "multiplier": 60, "exchange": "DCE"},
    "I": {"name": "铁矿石", "sina": "铁矿石", "sector": "黑色", "multiplier": 100, "exchange": "DCE"},
    "EG": {"name": "乙二醇", "sina": "乙二醇", "sector": "能化", "multiplier": 10, "exchange": "DCE"},
    "EB": {"name": "苯乙烯", "sina": "苯乙烯", "sector": "能化", "multiplier": 5, "exchange": "DCE"},
    "PG": {"name": "液化气", "sina": "液化石油气", "sector": "能化", "multiplier": 20, "exchange": "DCE"},
    "RR": {"name": "粳米", "sina": "粳米", "sector": "农产品", "multiplier": 10, "exchange": "DCE"},
    "LG": {"name": "原木", "sina": "原木", "sector": "轻工", "multiplier": 90, "exchange": "DCE"},
    # ---------------- 郑商所 CZCE ----------------
    "SR": {"name": "白糖", "sina": "白糖", "sector": "农产品", "multiplier": 10, "exchange": "CZCE"},
    "CF": {"name": "棉花", "sina": "棉花", "sector": "农产品", "multiplier": 5, "exchange": "CZCE"},
    "CY": {"name": "棉纱", "sina": "棉纱", "sector": "农产品", "multiplier": 5, "exchange": "CZCE"},
    "AP": {"name": "苹果", "sina": "鲜苹果", "sector": "农产品", "multiplier": 10, "exchange": "CZCE"},
    "CJ": {"name": "红枣", "sina": "红枣", "sector": "农产品", "multiplier": 5, "exchange": "CZCE"},
    "PK": {"name": "花生", "sina": "花生", "sector": "农产品", "multiplier": 5, "exchange": "CZCE"},
    "RM": {"name": "菜粕", "sina": "菜粕", "sector": "农产品", "multiplier": 10, "exchange": "CZCE"},
    "OI": {"name": "菜油", "sina": "菜油", "sector": "农产品", "multiplier": 10, "exchange": "CZCE"},
    "MA": {"name": "甲醇", "sina": "郑醇", "sector": "能化", "multiplier": 10, "exchange": "CZCE"},
    "TA": {"name": "PTA", "sina": "PTA", "sector": "能化", "multiplier": 5, "exchange": "CZCE"},
    "FG": {"name": "玻璃", "sina": "玻璃", "sector": "建材", "multiplier": 20, "exchange": "CZCE"},
    "SA": {"name": "纯碱", "sina": "纯碱", "sector": "建材", "multiplier": 20, "exchange": "CZCE"},
    "SF": {"name": "硅铁", "sina": "硅铁", "sector": "黑色", "multiplier": 5, "exchange": "CZCE"},
    "SM": {"name": "锰硅", "sina": "锰硅", "sector": "黑色", "multiplier": 5, "exchange": "CZCE"},
    "UR": {"name": "尿素", "sina": "尿素", "sector": "能化", "multiplier": 20, "exchange": "CZCE"},
    "PF": {"name": "短纤", "sina": "短纤", "sector": "能化", "multiplier": 5, "exchange": "CZCE"},
    "SH": {"name": "烧碱", "sina": "烧碱", "sector": "能化", "multiplier": 30, "exchange": "CZCE"},
    "PX": {"name": "对二甲苯", "sina": "二甲苯", "sector": "能化", "multiplier": 5, "exchange": "CZCE"},
    "PR": {"name": "瓶片", "sina": "瓶级聚酯切片", "sector": "能化", "multiplier": 15, "exchange": "CZCE"},
    "ZC": {"name": "动力煤", "sina": "动力煤", "sector": "黑色", "multiplier": 100, "exchange": "CZCE"},
    # ---------------- 广期所 GFEX ----------------
    "SI": {"name": "工业硅", "sina": "工业硅", "sector": "新能源", "multiplier": 5, "exchange": "GFEX"},
    "LC": {"name": "碳酸锂", "sina": "碳酸锂", "sector": "新能源", "multiplier": 1, "exchange": "GFEX"},
    "PS": {"name": "多晶硅", "sina": "多晶硅", "sector": "新能源", "multiplier": 3, "exchange": "GFEX"},
    # ---------------- 中金所 CFFEX（仅行情，接口可能不覆盖） ----------------
    "IF": {"name": "沪深300", "sina": "沪深300指数期货", "sector": "金融", "multiplier": 300, "exchange": "CFFEX"},
    "IH": {"name": "上证50", "sina": "上证50指数期货", "sector": "金融", "multiplier": 300, "exchange": "CFFEX"},
    "IC": {"name": "中证500", "sina": "中证500指数期货", "sector": "金融", "multiplier": 200, "exchange": "CFFEX"},
    "IM": {"name": "中证1000", "sina": "中证1000股指期货", "sector": "金融", "multiplier": 200, "exchange": "CFFEX"},
    "T": {"name": "十年国债", "sina": "10年期国债期货", "sector": "金融", "multiplier": 10000, "exchange": "CFFEX"},
    "TF": {"name": "五年国债", "sina": "5年期国债期货", "sector": "金融", "multiplier": 10000, "exchange": "CFFEX"},
    "TS": {"name": "二年国债", "sina": "2年期国债期货", "sector": "金融", "multiplier": 20000, "exchange": "CFFEX"},
    "TL": {"name": "三十年国债", "sina": "", "sector": "金融", "multiplier": 10000, "exchange": "CFFEX"},
}

# 别名 → 代码
ALIASES = {
    "螺纹": "RB", "螺纹钢": "RB", "热卷": "HC", "热轧卷板": "HC", "铁矿": "I", "铁矿石": "I",
    "焦炭": "J", "焦煤": "JM", "沪铜": "CU", "铜": "CU", "沪铝": "AL", "铝": "AL", "沪锌": "ZN", "锌": "ZN",
    "沪铅": "PB", "铅": "PB", "沪镍": "NI", "镍": "NI", "沪锡": "SN", "锡": "SN", "氧化铝": "AO",
    "黄金": "AU", "沪金": "AU", "金": "AU", "白银": "AG", "沪银": "AG", "银": "AG",
    "不锈钢": "SS", "线材": "WR", "燃油": "FU", "沥青": "BU", "橡胶": "RU", "沪胶": "RU", "纸浆": "SP",
    "原油": "SC", "低硫燃料油": "LU", "20号胶": "NR", "国际铜": "BC", "集运指数": "EC", "集运": "EC",
    "豆一": "A", "豆二": "B", "豆粕": "M", "豆油": "Y", "棕榈油": "P", "棕榈": "P", "玉米": "C",
    "玉米淀粉": "CS", "淀粉": "CS", "鸡蛋": "JD", "生猪": "LH", "塑料": "L", "聚乙烯": "L",
    "PVC": "V", "聚丙烯": "PP", "乙二醇": "EG", "苯乙烯": "EB", "液化气": "PG", "液化石油气": "PG",
    "粳米": "RR", "原木": "LG", "白糖": "SR", "棉花": "CF", "棉纱": "CY", "苹果": "AP", "红枣": "CJ",
    "花生": "PK", "菜粕": "RM", "菜油": "OI", "菜籽油": "OI", "甲醇": "MA", "PTA": "TA", "玻璃": "FG",
    "纯碱": "SA", "硅铁": "SF", "锰硅": "SM", "尿素": "UR", "短纤": "PF", "烧碱": "SH",
    "对二甲苯": "PX", "PX": "PX", "瓶片": "PR", "动力煤": "ZC", "工业硅": "SI", "碳酸锂": "LC",
    "多晶硅": "PS", "沪深300": "IF", "上证50": "IH", "中证500": "IC", "中证1000": "IM",
    "十年国债": "T", "五年国债": "TF", "二年国债": "TS", "三十年国债": "TL",
}

# 交易所英文名 → 中文
EXCHANGE_CN = {
    "SHFE": "上期所", "INE": "上期能源", "DCE": "大商所", "CZCE": "郑商所", "GFEX": "广期所", "CFFEX": "中金所",
}


def resolve(query: str):
    """把用户输入（代码/中文名/别名）解析为 (code, meta)。找不到返回 (None, None)。"""
    if not query:
        return None, None
    q = str(query).strip().upper().replace(" ", "")
    # 去掉可能的 "0" / "主连" 后缀，如 RB0 / RBMAIN
    for suf in ("0", "主连", "主力", "MAIN"):
        if q.endswith(suf) and q[:-len(suf)] in VARIETIES:
            q = q[:-len(suf)]
            break
    if q in VARIETIES:
        return q, VARIETIES[q]
    raw = str(query).strip()
    code = ALIASES.get(raw)
    if code is None:
        # 去掉后缀 "连续"/"主力" 再试
        raw2 = raw.replace("连续", "").replace("主力", "").replace("期货", "")
        code = ALIASES.get(raw2)
    if code:
        return code, VARIETIES[code]
    # 最后按中文名包含匹配
    for code, meta in VARIETIES.items():
        if meta["name"] and (meta["name"] in raw or raw in meta["name"]):
            return code, meta
    return None, None


SECTOR_ORDER = ["黑色", "有色", "贵金属", "能化", "建材", "新能源", "农产品", "轻工", "航运", "金融"]


def list_varieties(sector: str = None):
    """列出全部品种（可按板块过滤）"""
    items = []
    for code, meta in VARIETIES.items():
        if sector and meta["sector"] != sector:
            continue
        items.append((code, meta["name"], meta["sector"], meta["exchange"]))
    return items
