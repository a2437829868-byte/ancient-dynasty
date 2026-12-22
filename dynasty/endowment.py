"""从军籍、州郡产出和财政参数重建经济模板。"""

import sqlite3
from contextlib import closing
from pathlib import Path

from .military import Military

DATA = Path(__file__).resolve().parents[1] / "data"
TEMPLATE = DATA / "economy.db"
SHI = 60000  # 克
WAN = 10_000_000  # 文
GRAIN = ("粟", "麦", "稻", "大豆")


def allocate(total, weights):
    """最大余数法，余数相同按输入顺序。"""
    scale = sum(weights)
    parts = [divmod(total * w, scale) for w in weights]
    result = [p[0] for p in parts]
    for i in sorted(range(len(parts)), key=lambda i: -parts[i][1])[: total - sum(result)]:
        result[i] += 1
    return result


def insert(db, table, rows):
    rows = list(rows)
    marks = ",".join("?" for _ in rows[0])
    db.executemany(f"INSERT INTO {table} VALUES({marks})", rows)


def rules(db):
    insert(
        db,
        "currency",
        [
            ("铜钱", "贯", 180000000, 1000),
            ("白银", "两", 120000000, 1500),
            ("黄金", "两", 4000000, 22500),
        ],
    )
    insert(
        db,
        "fertility",
        [
            (a + b, 120 - 12 * i, price * 1000)
            for i, (a, b, price) in enumerate(
                zip("上上上中中中下下下", "上中下" * 3, [12, 10, 8, 6, 5, 4, 3, 2, 1])
            )
        ],
    )
    insert(
        db, "rent", [("分成", 30, 50), ("定额", None, None), ("混合", None, None), ("永佃", None, None)]
    )
    insert(db, "family_case", [("五口之家", 5, 25, "中中", 800, 700, 500, 240)])
    insert(
        db,
        "wage",
        zip(
            ["农业雇工", "城镇工人", "矿工", "普通工匠", "熟练工匠", "高级工匠", "管事", "掌柜", "技术人才"],
            [18, 25, 35, 40, 70, 120, 80, 150, 300],
            [28, 40, 55, 70, 120, 240, 180, 400, 1000],
        ),
    )
    insert(
        db,
        "living",
        zip(
            [0, 3, 6, 10, 15, 20, 25, 30, 35, 40, 45],
            ["濒死", "赤贫", "贫困", "温饱", "小康", "富裕", "豪富", "巨富", "权贵", "顶级权贵", "极奢"],
        ),
    )
    insert(
        db,
        "tax",
        [
            ("田赋", 800, "核定产量", 60, 15, 15, 10),
            ("丁役", None, "每丁500文", 40, 20, 20, 20),
            ("商税", 300, "抵扣后交易额", 40, 20, 20, 20),
            ("盐课", None, "专卖净收入", 90, 5, 5, 0),
            ("矿课", 1000, "矿产值", 70, 15, 10, 5),
            ("关津", 100, "货值，最高300基点", 60, 20, 10, 10),
            ("房产", 100, "评估值", 20, 20, 30, 30),
            ("契税", 300, "契价", None, None, None, None),
            ("奢侈品", 1000, "货值", None, None, None, None),
            ("酒", 500, "货值", None, None, None, None),
            ("茶", 500, "货值", None, None, None, None),
        ],
    )
    insert(db, "exception", [("凉州", t, 80) for t in ("田赋", "商税")])
    insert(
        db,
        "credit",
        zip(
            ["国家", "大商号", "土地抵押", "经营", "农业", "高风险"],
            [500, 800, 1000, 1500, 2000, 3000],
            [1000, 1500, 1800, 2500, 3500, None],
        ),
    )
    insert(
        db,
        "transport",
        zip(
            ["海运", "河运", "车运", "陆运", "山驮", "栈道"],
            [5, 10, 40, 60, 120, 200],
            [300, 150, 80, 60, 40, 30],
            [50000, 20000, 5000, 3000, 1000, 500],
            [80, 30, 40, 50, 100, 150],
        ),
    )
    insert(db, "goods", [("文", "文", 1, 1, "货币"), ("仓粮", "克", SHI, 1000, "官仓")])
    for kind, unit, lot, names, prices in [
        ("粮豆", "克", SHI, GRAIN, [800, 1000, 1200, 900]),
        (
            "原产",
            "克",
            600,
            ["井盐", "海盐", "池盐", "木材", "牧草", "蚕茧", "麻", "漆", "玉石", "铜矿", "铁矿", "鱼"],
            [20, 20, 20, 6, 2, 90, 15, 120, 2000, 25, 8, 30],
        ),
        ("畜牧", "头", 1, ["牛"], [12000]),
        ("畜牧", "只", 1, ["羊", "鸡"], [1500, 100]),
        ("畜牧", "匹", 1, ["马", "骡", "普通战马", "上等战马"], [30000, 8000, 60000, 120000]),
        ("布帛", "匹", 1, ["麻布", "绢", "锦", "棉布", "葛布", "绒毯"], [500, 2000, 8000, 650, 400, 3000]),
        (
            "加工",
            "克",
            600,
            ["猪肉", "羊肉", "油", "酒", "茶", "生铁", "熟铁", "钢", "木炭", "煤", "盐", "面粉", "豆腐", "糖", "纸", "药材", "棉花", "生丝", "染料", "皮革", "铜", "锡", "铅", "银矿", "金矿", "石灰", "黏土", "硝石", "硫磺", "蜡", "香料"],
            [
                45,
                60,
                70,
                50,
                150,
                30,
                60,
                150,
                12,
                8,
                20,
                15,
                12,
                80,
                120,
                90,
                35,
                300,
                100,
                80,
                90,
                80,
                40,
                150,
                300,
                4,
                2,
                60,
                50,
                90,
                500,
            ],
        ),
        (
            "制品",
            "件",
            1,
            ["农具", "陶器", "瓷器", "木器", "漆器", "书籍", "砖", "瓦", "车", "船", "马具", "弓", "弩", "刀", "矛", "甲", "盾", "箭", "织机", "纸伞", "首饰"],
            [
                800,
                60,
                350,
                300,
                600,
                500,
                5,
                6,
                8000,
                200000,
                2000,
                1000,
                2500,
                1800,
                500,
                12000,
                600,
                12,
                3000,
                100,
                3000,
            ],
        ),
    ]:
        insert(db, "goods", [(n, unit, lot, p, kind) for n, p in zip(names, prices, strict=True)])


def geography(db, m):
    rows = list(
        m.db.execute("""SELECT g.*,s.grain_t FROM garrison g JOIN supply s USING(id)
                                ORDER BY g.id""")
    )
    pop = [r["population"] for r in rows]
    grain = [r["grain_t"] for r in rows]
    ration = m.db.execute("SELECT value FROM parameter WHERE name='口粮克'").fetchone()[0]
    # 官库、军费、内库和企业资本先从货币总额划出。
    total = db.execute("SELECT sum(amount*wen) FROM currency").fetchone()[0]
    insert(
        db,
        "opening",
        [
            ("国库", "文", 3500 * WAN),
            ("军需", "文", 800 * WAN),
            ("内库", "文", 3000 * WAN),
            ("恒昌冶铁坊", "文", 15000000),
        ],
    )
    private = total - 9100 * WAN - 15000000
    assigned = 0
    civilian_total = 0
    for r, food, cash, idle, ding, local, stock, money in zip(
        rows,
        allocate(750000000, grain),
        allocate(100000000, pop),
        allocate(50000000, pop),
        allocate(40000000, pop),
        allocate(1800 * WAN, pop),
        allocate(60000000, pop),
        allocate(private, pop),
        strict=True,
    ):
        area, state = r["id"], r["province"]
        insert(
            db,
            "district",
            [
                (
                    *[
                        r[k]
                        for k in (
                            "id",
                            "name",
                            "province",
                            "terrain",
                            "population",
                            "regular",
                            "reserve",
                            "horses",
                            "grain_t",
                        )
                    ],
                    food,
                    cash,
                    idle,
                    ding,
                    ration,
                )
            ],
        )
        for table, names, weights, amount in [
            (
                "cohort",
                "自耕农 佃农 农业雇工 地主 手工业 商业 城镇雇工 士官家庭 军属 宗教服务 流民",
                [35, 28, 10, 2, 9, 3, 5, 2, 3, 2, 1],
                r["population"],
            ),
            (
                "land",
                "自耕 地主 士绅 官田 军屯 皇庄 寺观 勋贵",
                [40, 30, 10, 8, 5, 3, 2, 2],
                food + cash + idle,
            ),
        ]:
            if table == "land":
                before = allocate(assigned, weights)
                assigned += amount
                values = [x - y for x, y in zip(allocate(assigned, weights), before)]
            else:
                # 先纳入驻军，军属总额的剩余部分按人口配给各地。
                military_family = r["regular"] + amount * 24 // 1000
                weights[8] = 0
                before = allocate(civilian_total, weights)
                civilian_total += amount - military_family
                values = [x - y for x, y in zip(allocate(civilian_total, weights), before)]
                values[8] = military_family
            insert(db, table, [(area, n, v) for n, v in zip(names.split(), values)])
        treasury = "王府" if state == "凉州" else "郡库/" + area
        insert(
            db,
            "opening",
            [
                ("民户/" + area, "文", money * 8 // 10),
                ("钱庄/" + area, "文", money // 10),
                ("商号/" + area, "文", money - money * 8 // 10 - money // 10),
                ("官仓/" + area, "仓粮", stock * SHI),
            ],
        )
        db.execute(
            """INSERT INTO opening VALUES(?,'文',?) ON CONFLICT(account,asset)
                      DO UPDATE SET qty=qty+excluded.qty""",
            (treasury, local),
        )
        salt = 0
        for _, product, annual, unit in m.db.execute("SELECT * FROM resource WHERE area=?", (area,)):
            qty = annual * (1000000 if unit == "吨" else 1)
            insert(db, "resource", [(area, product, annual, unit, qty)])
            if product.endswith("盐"):
                salt += annual * 8000
            insert(
                db, "opening", [("民户/" + area, product, qty * 8 // 10 if product in GRAIN else qty)]
            )
        # 毛产 × 85% × 8% × 90%，粮七钱三。60 克折一文。
        gross = r["grain_t"] * 1000000
        rate = db.execute("SELECT rate_bp FROM tax WHERE name='田赋'").fetchone()[0]
        levy = gross * 85 * rate * 90 // 100000000
        insert(
            db,
            "assessment",
            [
                (area, "田赋", levy * 3 // 600, levy * 7 // 10),
                (area, "丁役", ding * 500, 0),
                (area, "盐课", salt, 0),
            ],
        )
    db.execute("""INSERT INTO market(area,product,price,last_day) SELECT id,g.name,price,NULL FROM district CROSS JOIN goods g
                  WHERE kind NOT IN ('官仓','货币')""")
    for name, price in zip(
        ["颍川郡", "魏郡", "京兆郡", "天水郡", "武威郡", "敦煌郡"], [720, 850, 1250, 1550, 1900, 2400]
    ):
        db.execute("UPDATE market SET price=? WHERE area=? AND product='麦'", (price, m.area(name)))
    db.execute("UPDATE market SET reference=price")
    insert(
        db,
        "hub",
        [
            (m.area(n), f)
            for n, f in zip(
                ["京兆郡", "颍川郡", "赵郡", "齐郡", "彭城郡", "南郡", "吴郡", "蜀郡"],
                ["金融消费", "粮", "军铁", "盐丝", "转运", "江运", "纺织", "井盐丝绸"],
            )
        ],
    )
    insert(
        db,
        "route",
        [
            (n, m.area(a), m.area(b), mode, li)
            for n, a, b, mode, li in [
                ("关中东西道", "颍川郡", "京兆郡", "车运", 900),
                ("河西走廊", "武威郡", "敦煌郡", "陆运", 1600),
                ("河北南北道", "赵郡", "魏郡", "车运", 300),
                ("江淮漕运", "颍川郡", "彭城郡", "河运", 1000),
                ("长江航路", "南郡", "吴郡", "河运", 1800),
                ("巴蜀栈道", "蜀郡", "京兆郡", "栈道", 1700),
                ("沿海航路", "齐郡", "吴郡", "海运", 2200),
                ("北方马路", "太原郡", "广阳郡", "山驮", 1000),
                ("陇右道", "京兆郡", "天水郡", "陆运", 800),
                ("入凉道", "天水郡", "武威郡", "陆运", 900),
            ]
        ],
    )


def production(db, m):
    # 配方数量用底层库存单位，每批加工费另列。
    for name, good, qty, cost, tech, materials in [
        ("冶铁坊", "生铁", 60000, 500, "鼓风冶铁", {"铁矿": 120000, "木炭": 30000}),
        ("炭窑", "木炭", 30000, 80, "烧炭", {"木材": 120000}),
        ("炼钢坊", "钢", 30000, 800, "炼钢", {"生铁": 60000, "木炭": 30000}),
        ("制甲坊", "甲", 1, 2500, "锻甲", {"钢": 24000, "皮革": 3000}),
        ("农具坊", "农具", 1, 150, "铸造", {"生铁": 4800, "木材": 1800}),
        ("纺织坊", "麻布", 1, 100, "纺织", {"麻": 6000}),
        ("纸坊", "纸", 6000, 300, "造纸", {"麻": 12000}),
        ("印坊", "书籍", 1, 120, "印刷", {"纸": 1200}),
        ("瓷窑", "瓷器", 1, 80, "烧瓷", {"黏土": 2400, "木炭": 1200}),
        ("船厂", "船", 1, 50000, "造船", {"木材": 6000000, "生铁": 120000}),
        ("盐场", "盐", 60000, 100, "制盐", {"井盐": 60000}),
        ("磨坊", "面粉", 48000, 50, "磨粉", {"麦": 60000}),
    ]:
        insert(db, "industry", [(name, good, qty, cost, tech)])
        insert(db, "ingredient", [(name, p, q) for p, q in materials.items()])
    insert(
        db, "firm", [("恒昌冶铁坊", m.area("赵郡"), "冶铁坊", 100, 180, 12000000, 18000000, 10000000)]
    )
    insert(db, "permit", [("恒昌东家", "恒昌冶铁坊")])
    insert(db, "permit", [("通远掌柜", "商号/" + code) for code in m.sites.values()])
    insert(db, "technology", [("恒昌冶铁坊", "鼓风冶铁")])
    insert(db, "opening", [("民户/" + m.area("赵郡"), "木炭", 30000000)])
    insert(
        db,
        "statement",
        [
            ("恒昌冶铁坊", n, v * 1000)
            for n, v in zip(
                ["销售", "矿石", "燃料", "人工", "制造", "运费", "管理", "折旧", "利息", "商税"],
                [5500, -1200, -1100, -650, -420, -350, -180, -200, -100, -165],
            )
        ],
    )


def budget(db, m):
    db.execute("""INSERT INTO budget SELECT '收入',tax,sum(wen),sum(grain_g)
                  FROM assessment GROUP BY tax""")
    insert(
        db,
        "budget",
        [
            ("收入", n, v * WAN, 0)
            for n, v in zip(["商税", "矿课与特许", "关津", "酒茶", "房契等"], [3000, 800, 600, 500, 900])
        ],
    )
    insert(db, "military_cost", m.db.execute("SELECT * FROM budget"))
    military = m.needs()["budget_wan_guan"]
    for item, amount, rice in [
        ("军费", military, 1200),
        ("文官行政", 2400, 600),
        ("工程", 1500, 0),
        ("地方公务", 1100, 0),
        ("赈济常平", 800, 800),
        ("教育科技", 600, 0),
        ("礼仪", 400, 0),
    ]:
        insert(db, "budget", [("支出", item, (amount - rice) * WAN, rice * 10000 * SHI)])


def build(db):
    db.executescript((DATA / "economy.sql").read_text(encoding="utf8"))
    m = Military()
    with closing(m.db), closing(m.gov.db), db:
        rules(db)
        geography(db, m)
        production(db, m)
        budget(db, m)
        db.execute("INSERT INTO balance SELECT * FROM opening")
        totals = tuple(
            db.execute("""SELECT sum(population),sum(regular),sum(reserve),sum(grain_t),
            sum(grain_mu+cash_mu+idle_mu),sum(liable) FROM district""").fetchone()
        )
        if totals != (150000000, 900000, 1500000, 53642170, 900000000, 40000000):
            raise ValueError(f"开局总数不符 {totals}")
        if db.execute("PRAGMA foreign_key_check").fetchone():
            raise ValueError("经济库引用失效")


if __name__ == "__main__":
    with closing(sqlite3.connect(":memory:")) as src:
        build(src)
        temp = TEMPLATE.with_suffix(".new")
        with closing(sqlite3.connect(temp)) as dest:
            src.backup(dest)
        temp.replace(TEMPLATE)
