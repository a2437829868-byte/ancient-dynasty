import sqlite3
import unittest
from pathlib import Path

from dynasty.authority import Government, score
from dynasty.bureaucracy import build, resolve
from dynasty.offices import handbook
from dynasty.world import World, Appointment

W = "初代西凉王"
E = "天子"


class AuthorityTests(unittest.TestCase):
    def setUp(self):
        self.gov = Government()
        self.addCleanup(self.gov.db.close)
        for actor in ("玩家", "AI"):
            self.gov.register(actor, grade=9)

    def test_rebuild_matches_template_and_book(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        build(db)
        self.assertEqual(list(db.iterdump()), list(self.gov_template()))
        self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])
        self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0], "ok")
        for name,n in {"office":486,"grade":18,"peerage":6,"merit":12}.items():
            self.assertEqual(db.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0], n)
        self.assertEqual(handbook(self.gov.db), Path("docs/systems/offices.md").read_text(encoding="utf8"))

    def gov_template(self):
        from dynasty.bureaucracy import connect
        db = connect()
        self.addCleanup(db.close)
        db.row_factory = None
        return db.iterdump()

    def test_repeated_title(self):
        with self.assertRaises(ValueError):
            resolve(self.gov.db, "校尉")
        self.gov.appoint(E, "玩家", "左羽林卫/校尉")
        self.assertTrue(self.gov.can("玩家", "训练左羽林卫兵卒", "全国"))
        self.assertFalse(self.gov.can("玩家", "训练右羽林卫兵卒", "全国"))

    def test_power_follows_office(self):
        g = self.gov
        for a,b in [("玩家","AI"),("AI","玩家")]:
            t = g.appoint(E, a, "转运使", "雍州")
            self.assertTrue(g.can(a, "调粮", "雍州/1"))
            self.assertFalse(g.can(a, "调粮", "凉州"))
            self.assertFalse(g.can(b, "调粮", "雍州"))
            g.dismiss(E, t)
            self.assertFalse(g.can(a, "调粮", "雍州"))

    def test_local_appointment(self):
        g = self.gov
        t = g.appoint(W, "AI", "县尉", "凉州/1/1")
        self.assertTrue(g.can("AI", "缉捕", "凉州/1/1/1"))
        self.assertFalse(g.can("AI", "缉捕", "凉州/1/10"))
        with self.assertRaises(PermissionError):
            g.dismiss("玩家", t)
        g.dismiss(W, t)
        self.assertFalse(g.can("AI", "缉捕", "凉州/1/1"))
        for title,area in [("县尉","雍州/1/1"),("枢密使","全国"),
                           ("调粮使","凉州"),("皇帝","全国"),("西凉王","凉州")]:
            with self.assertRaises(PermissionError):
                g.appoint(W, "玩家", title, area)

    def test_governor_exception(self):
        g = self.gov
        g.appoint(W, "AI", "上郡太守", "凉州/1")
        g.appoint(E, "玩家", "上郡太守", "豫州/1")
        self.assertFalse(g.can("AI", "治理郡政", "凉州/1"))
        self.assertTrue(g.can("玩家", "治理郡政", "豫州/1"))
        g.appoint(E, "AI", "调粮使", "凉州/1", "兼")
        self.assertTrue(g.can("AI", "调粮", "凉州/1"))
        self.assertFalse(g.can("AI", "调粮", "凉州/2"))

    def test_inheritance_and_order(self):
        g = self.gov
        self.assertTrue(g.can(W, "统领西凉铁骑", "凉州"))
        with self.assertRaises(PermissionError):
            g.restrain(W, "指挥州军")
        g.restrain(E, "指挥州军")
        g.restrain(E, "任免地方官")
        with self.assertRaises(PermissionError):
            g.appoint(W, "玩家", "王府长史", "凉州")
        g.inherit(W, "AI")
        self.assertFalse(g.can(W, "统领西凉铁骑", "凉州"))
        self.assertFalse(g.can("AI", "指挥州军", "凉州"))
        self.assertTrue(g.can("AI", "统领西凉铁骑", "凉州"))
        self.assertEqual(g.pay("AI")["peer_wen"], 6000000)
        self.assertEqual(g.pay("AI")["merit_wen"], 0)
        self.assertEqual(g.pay(W)["peer_wen"], 0)
        g.restrain(E, "指挥州军", False)
        self.assertTrue(g.can("AI", "指挥州军", "凉州"))
        g.inherit("AI", "玩家")
        self.assertEqual(g.pay("玩家")["peer_wen"], 6000000)
        with self.assertRaises(ValueError):
            g.inherit("玩家", "未知")
        self.assertTrue(g.can("玩家", "指挥州军", "凉州"))

    def test_no_phantom_authority(self):
        g = self.gov
        g.appoint(E, "AI", "转运使", "荆州", "遥领")
        self.assertFalse(g.can("AI", "调粮", "荆州"))
        g.appoint(E, "AI", "州牧", "荆州", "督")
        self.assertFalse(g.can("AI", "治理州政", "荆州"))
        with self.assertRaises(ValueError):
            g.appoint(E, "玩家", "转运使", "荆州/1")
        g.appoint(E, "玩家", "枢密使")
        with self.assertRaises(ValueError):
            g.appoint(E, "AI", "知枢密院事")
        with self.assertRaises(ValueError):
            g.appoint(E, "AI", "枢密使")

    def test_pay_once(self):
        g = self.gov
        g.appoint(E, "AI", "州牧", "荆州", "守")
        g.appoint(E, "AI", "知制诰", mode="兼")
        self.assertEqual(g.pay("AI"), dict(base_wen=576000, allowance_wen=172800,
                                           rice_shi=200, peer_wen=0, merit_wen=0))
        self.assertEqual(g.pay("AI", frontier=True)["allowance_wen"], 345600)
        with self.assertRaises(ValueError):
            g.appoint(E, "玩家", "州牧", "幽州", "行")

    def test_annual_compensation(self):
        g = self.gov
        g.db.executemany("INSERT INTO benefit VALUES(?,?,?)",
                         [(W,"实封",400000),(W,"赏赐",100000)])
        package = g.compensation(W, frontier=True, wartime=True)
        self.assertEqual(package["total_wen"], 2880000 + 2304000 + 6000000 + 144000 + 500000)
        self.assertEqual(package["rice_shi"], 1000)

    def test_court_order_blocks_logistics(self):
        g = self.gov
        g.appoint(W, "AI", "转运使", "凉州")
        world = World({"甲":60,"乙":0}, {("甲","乙"):1}, government=g,
                      locations={"甲":"凉州/1", "乙":"凉州/2"})
        g.restrain(E, "调粮")
        for official in (W, "AI"):
            with self.assertRaises(PermissionError):
                world.dispatch(official, "甲", "乙", 50)
        self.assertEqual(world.in_transit, 0)
        g.restrain(E, "调粮", False)
        world.dispatch("AI", "甲", "乙", 50)
        self.assertEqual(world.in_transit, 50)

    def test_review(self):
        values = dict.fromkeys("财政 民生 治安司法 农业产业 灾荒 行政 廉洁".split(), 95)
        self.assertEqual(score(self.gov.db,"太守",values), (95,"上上","申请破格"))
        del values["民生"]
        with self.assertRaises(ValueError):
            score(self.gov.db,"太守",values)

    def test_live_dispatch(self):
        g = self.gov
        g.appoint(E, "玩家", "调粮使", "雍州", "权", until=1)
        world = World({"甲":500, "乙":0}, {("甲","乙"):2}, government=g,
                      locations={"甲":"雍州/1","乙":"凉州"})
        with self.assertRaises(PermissionError):
            world.dispatch("AI","甲","乙",100)
        world.dispatch("玩家","甲","乙",300)
        world.advance()
        with self.assertRaises(PermissionError):
            world.dispatch("玩家","甲","乙",100)
        world.advance()
        self.assertEqual(world.stock, {"甲":200,"乙":300})
        with self.assertRaises(ValueError):
            World({"甲":1}, {}, [Appointment("AI","假印",frozenset({"甲"}))],
                  government=Government(), locations={"甲":"雍州"})
