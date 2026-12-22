import sqlite3
import unittest
from contextlib import closing

from dynasty.economy import Economy
from dynasty.endowment import SHI, build

KING = "初代西凉王"
CROWN = "天子"
TRADER = "通远掌柜"
FIRM = "恒昌冶铁坊"


class EconomicTests(unittest.TestCase):
    def setUp(self):
        self.e = e = Economy()
        self.g = e.gov
        self.db = e.db
        for db in (e.gov.db, e.m.db, e.db):
            self.addCleanup(db.close)

    def tearDown(self):
        self.assertEqual(self.e.audit(), [])
        self.assertFalse(self.db.execute("PRAGMA foreign_key_check").fetchall())
        self.assertFalse(
            self.db.execute("SELECT cmd FROM entries GROUP BY cmd,asset HAVING sum(delta)").fetchall()
        )

    def value(self, sql):
        return self.db.execute(sql).fetchone()[0]

    def test_rebuild(self):
        with closing(sqlite3.connect(":memory:")) as src:
            build(src)
            self.assertEqual(list(src.iterdump()), list(self.db.iterdump()))
        with self.assertRaises(ValueError):
            Economy(self.e.m)

    def test_population_resources(self):
        self.assertEqual(self.value("SELECT count(*) FROM market"), 143 * 81)
        self.assertEqual(self.value("SELECT sum(mu) FROM land"), 900000000)
        self.assertEqual(self.value("SELECT sum(mu) FROM land WHERE owner='自耕'"), 360000000)
        self.assertEqual(self.value("SELECT sum(qty) FROM opening WHERE asset='文'"), 450000000000)
        self.assertEqual(self.value("SELECT sum(qty) FROM opening WHERE asset='仓粮'"), 60000000 * SHI)
        self.assertEqual(self.value("SELECT count(*) FROM resource"), 429)
        self.assertEqual(self.value("SELECT sum(people) FROM cohort WHERE kind='军属'"), 4500000)
        self.assertEqual(
            self.value(
                "SELECT count(*) FROM cohort JOIN district ON id=area WHERE kind='军属' AND people<regular"
            ),
            0,
        )
        for row in self.db.execute("SELECT * FROM district"):
            area = row["id"]
            self.assertEqual(
                self.db.execute("SELECT sum(people) FROM cohort WHERE area=?", (area,)).fetchone()[0],
                row["population"],
            )
            self.assertEqual(
                self.db.execute("SELECT sum(mu) FROM land WHERE area=?", (area,)).fetchone()[0],
                row["grain_mu"] + row["cash_mu"] + row["idle_mu"],
            )
        self.assertEqual(
            [
                tuple(r)
                for r in self.db.execute(
                    "SELECT area,product,annual,unit FROM resource ORDER BY area,product"
                )
            ],
            [tuple(r) for r in self.e.m.db.execute("SELECT * FROM resource ORDER BY area,product")],
        )

    def test_reserve_supply(self):
        e = self.e
        self.assertEqual(e.readiness("武威郡"), 0)
        e.release("给粮", KING, "武威郡", 5640, "军粮")
        limit = e.readiness("武威郡")
        self.assertEqual(limit, 400)
        e.m.mobilize(KING, "武威郡", 300, ready=limit)
        with self.assertRaises(ValueError):
            e.m.mobilize(KING, "武威郡", 101, ready=e.readiness("武威郡"))

    def test_stress(self):
        self.assertEqual(self.e.stress(), self.e.report()["surplus"])
        self.assertEqual(self.e.stress(army_pct=120)["equivalent_wen"], -10438586600)
        self.assertEqual(self.e.stress(harvest_pct=90)["equivalent_wen"], -1448087940)
        with self.assertRaises(ValueError):
            self.e.stress(war_wen=-1)

    def test_fiscal(self):
        r = self.e.report()
        self.assertEqual(r["after_feed_kg"], 6626036000)
        self.assertEqual(
            r["surplus"], {"wen": -8277095980, "grain_g": 738030562800, "equivalent_wen": 4023413400}
        )
        self.assertEqual(r["military"]["budget_wan_guan"], 7231)
        self.assertEqual(
            self.e.report("凉州")["regular"],
            self.e.m.db.execute(
                "SELECT regular FROM province_summary WHERE province='凉州'"
            ).fetchone()[0],
        )

    def test_two_seasons(self):
        for area, tax in self.db.execute("SELECT area,tax FROM assessment"):
            for season in ("夏", "秋"):
                self.e.collect(area + tax + season, CROWN, area, tax, season)
        self.assertEqual(
            self.value("SELECT sum(qty) FROM movement WHERE asset='文'"),
            self.value("SELECT sum(wen) FROM assessment"),
        )
        self.assertEqual(
            self.value("SELECT sum(qty) FROM movement WHERE asset='仓粮'"),
            self.value("SELECT sum(grain_g) FROM assessment"),
        )
        self.assertEqual(
            self.value("SELECT sum(qty) FROM movement WHERE dest LIKE '折粮/%'"),
            self.value("SELECT sum(grain_g) FROM assessment"),
        )
        with self.assertRaises(ValueError):
            self.e.collect("重征", CROWN, "京兆郡", "田赋", "夏")

    def test_royal_tax(self):
        e = self.e
        self.assertEqual(e.split("武威郡", "商税", 100), {"国库": 20, "王府": 80})
        self.assertEqual(
            e.split("京兆郡", "田赋", 100),
            {"国库": 60, "州库/直隶": 15, "郡库/直隶/1": 15, "县乡/直隶/1": 10},
        )
        self.g.register("太守")
        self.g.appoint(KING, "太守", "上郡太守", "凉州/1")
        with self.assertRaises(PermissionError):
            e.collect("税", "太守", "武威郡", "田赋", "夏")
        with self.assertRaises(PermissionError):
            e.collect("税", KING, "京兆郡", "田赋", "夏")
        old = e.balance("王府")
        e.collect("税", KING, "武威郡", "田赋", "夏")
        self.assertEqual(e.balance("王府") - old, 38130048)
        self.assertEqual(e.balance("私产/" + KING), 0)
        self.g.restrain(CROWN, "治理州政")
        with self.assertRaises(PermissionError):
            e.collect("秋", KING, "武威郡", "田赋", "秋")
        self.g.restrain(CROWN, "治理州政", False)
        self.g.register("嗣王")
        self.g.inherit(KING, "嗣王")
        with self.assertRaises(PermissionError):
            e.collect("秋", KING, "武威郡", "田赋", "秋")
        e.collect("秋", "嗣王", "武威郡", "田赋", "秋")
        e.allocate("拨", "嗣王", "武威郡", shi=1, source="王府")
        with self.assertRaises(PermissionError):
            e.allocate("越权", "嗣王", "京兆郡", wen=100, source="王府")

    def test_command_and_tenure(self):
        self.g.register("甲")
        self.g.appoint(CROWN, "甲", "转运使", "豫州", until=2)
        e = self.e
        init = e.balance("官仓/豫州/1", "仓粮") // SHI
        e.release("预支", "甲", "颍川郡", init - 700)
        for _ in range(2):
            e.release("赈", "甲", "颍川郡", 500)
        for cmd, n in [("赈", 1), ("错", True), ("错", -1), ("超", 300)]:
            with self.assertRaises(ValueError):
                e.release(cmd, "甲", "颍川郡", n)
        self.assertEqual(e.balance("官仓/豫州/1", "仓粮"), 200 * SHI)
        self.g.advance_to(2)
        with self.assertRaises(PermissionError):
            e.release("离任", "甲", "颍川郡", 1)

    def test_salary_atomic(self):
        e = self.e
        self.g.register("户官", grade=5)
        self.g.appoint(CROWN, "户官", "户部尚书")
        with self.assertRaises(ValueError):
            e.stipend("俸", CROWN, "户官")
        self.assertEqual(e.balance("私产/户官"), 0)
        e.collect("先征", "户官", "京兆郡", "田赋", "夏")
        e.stipend("俸", CROWN, "户官")
        self.assertEqual(e.balance("私产/户官"), self.g.compensation("户官")["total_wen"] // 12)
        with self.assertRaises(ValueError):
            e.stipend("重领", CROWN, "户官")

    def test_muster(self):
        e = self.e
        before = e.district("武威郡")
        n = e.m.mobilize(KING, "武威郡", 300, ready=400)
        self.assertEqual(e.district("武威郡")["non_serving"], before["non_serving"] - 300)
        self.assertEqual(e.report()["after_feed_kg"], 6626036000 - 300 * 198)
        e.m.demobilize(KING, n)
        self.assertEqual(e.report()["after_feed_kg"], 6626036000)
        self.g.restrain(CROWN, "统领西凉铁骑")
        with self.assertRaises(PermissionError):
            e.payroll("饷", KING, "玄甲营")
        self.g.restrain(CROWN, "统领西凉铁骑", False)
        e.supply("粮", KING, "西凉铁骑")
        self.assertEqual(self.value("SELECT sum(qty) FROM movement WHERE cmd='粮'"), 8000 * 1200 * 30)
        e.payroll("饷", KING, "西凉铁骑")
        self.assertEqual(self.value("SELECT count(*) FROM issued"), 32)
        for fn in (e.payroll, e.supply):
            with self.assertRaises(ValueError):
                fn("再领", CROWN, "河西军")
        self.assertEqual(self.value("SELECT count(*) FROM issued"), 32)

    def test_industry(self):
        e = self.e
        self.assertEqual(self.value("SELECT profit_wen FROM net_profit"), 1135000)
        e.trade("矿", "恒昌东家", "赵郡", "铁矿", 200, firm=FIRM)
        with self.assertRaises(ValueError):
            e.produce("炉", "恒昌东家", FIRM, 1)
        self.assertEqual(e.balance(FIRM, "铁矿"), 120000)
        e.trade("炭", "恒昌东家", "赵郡", "木炭", 50, firm=FIRM)
        e.produce("炉", "恒昌东家", FIRM, 1)
        self.assertEqual(e.balance(FIRM, "生铁"), 60000)
        e.trade("卖", "恒昌东家", "赵郡", "生铁", 100, firm=FIRM, sell=True)
        self.assertEqual(e.balance(FIRM, "生铁"), 0)

    def test_route(self):
        e = self.e
        self.assertEqual(e.freight("江淮漕运", 10000)["cost_wen"], 1000000)
        self.assertEqual(e.freight("北方马路", 10000)["cost_wen"], 12000000)
        with self.assertRaises(PermissionError):
            e.trade("买", KING, "颍川郡", "麦", 100)
        e.trade("买", TRADER, "颍川郡", "麦", 100)
        e.ship("运", TRADER, "江淮漕运", "麦", 100)
        with self.assertRaises(ValueError):
            e.deliver("交", TRADER, "运")
        self.g.advance_to(7)
        e.deliver("交", TRADER, "运")
        self.assertEqual(e.balance("商号/徐州/1", "麦"), 5982000)
        with self.assertRaises(ValueError):
            e.deliver("再交", TRADER, "运")
        e.trade("售", TRADER, "彭城郡", "麦", 99, sell=True)

    def test_credit(self):
        e = self.e
        old = e.balance("钱庄/凉州/1")
        e.borrow("借", TRADER, "武威郡", 10000, 1800, 365)
        self.assertEqual(self.value("SELECT interest FROM loan"), 1800)
        e.repay("还", TRADER, "借")
        self.assertEqual(e.balance("钱庄/凉州/1"), old + 1800)
        with self.assertRaises(ValueError):
            e.repay("重还", TRADER, "借")

    def test_farm_and_budget(self):
        self.assertEqual(self.e.household()["net_g"], 96000)
        self.assertEqual(self.e.household(rent_pct=30)["net_g"], -444000)
        with self.assertRaises(PermissionError):
            self.e.fund_army("拨", KING, 100)
        self.e.fund_army("拨", CROWN, 100)
        self.assertEqual(self.e.balance("军需"), 8000000100)
        self.assertEqual(self.e.balance("国库"), 34999999900)

    def test_orders(self):
        e = self.e
        e.trade("购矿", TRADER, "赵郡", "铁矿", 100)
        for order, price in [("甲", 10), ("乙", 9), ("丙", 9)]:
            e.order(order, TRADER, "赵郡", "铁矿", "卖", 30, price)
        old = e.balance(FIRM)
        e.order("买", "恒昌东家", "赵郡", "铁矿", "买", 40, 12, firm=FIRM)
        self.assertEqual(e.balance(FIRM), old - 360)
        self.assertEqual(e.balance(FIRM, "铁矿"), 24000)
        self.assertEqual(e.balance("预留/买"), 0)
        self.assertEqual(
            [tuple(r) for r in self.db.execute("SELECT ask,lots FROM fill ORDER BY id")],
            [("乙", 30), ("丙", 10)],
        )
        with self.assertRaises(PermissionError):
            e.cancel("撤", "恒昌东家", "甲")
        e.cancel("撤", TRADER, "甲")
        self.assertEqual(e.balance("商号/冀州/8", "铁矿"), 24000)
        e.order("低买", "恒昌东家", "赵郡", "铁矿", "买", 10, 8, firm=FIRM)
        self.assertEqual(e.balance("预留/低买"), 80)
        e.cancel("撤买", "恒昌东家", "低买")
        self.assertEqual(e.balance("预留/低买"), 0)

    def test_royal_commerce(self):
        e = self.e
        before = e.balance("王府")
        e.trade("购麦", TRADER, "武威郡", "麦", 100)
        self.assertEqual(e.balance("王府") - before, 4560)
        self.g.restrain(CROWN, "调粮")
        with self.assertRaises(PermissionError):
            e.supply("粮", KING, "西凉铁骑")
        self.assertEqual(self.value("SELECT count(*) FROM issued"), 0)

    def test_all_troops_monthly_pay(self):
        e = self.e
        for banner in e.m.units:
            e.payroll("饷/" + banner, CROWN, banner)
        self.assertEqual(self.value("SELECT count(*) FROM issued"), 1800)
        self.assertGreater(e.balance("军需"), 0)
        self.assertGreater(e.balance("王府"), 0)
