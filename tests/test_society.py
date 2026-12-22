import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from dynasty.alpha import V2, Session
from dynasty.reign import FINANCE, Reign
from dynasty.social import AXES, C, K

F = "P0002"
B = "P0233"


class SocialTests(unittest.TestCase):
    def setUp(self):
        self.g = Reign()
        self.addCleanup(self.g.close)
        self.s = self.g.social

    def command(self, op, a=F, n=1000, **extra):
        self.g.act(dict(kind="social", actor=a, op=op, amount=n, **extra))

    def days(self, n):
        for _ in range(n):
            self.g.advance("日")

    def test_schema(self):
        self.assertEqual(len(AXES), 12)
        self.assertEqual(
            self.s.sql("select count(*) from sqlite_master where type='table'").fetchone()[0], 24
        )
        self.assertEqual(self.s.sql("pragma foreign_key_check").fetchall(), [])
        self.assertGreaterEqual(len(self.s.half), 60)
        self.assertEqual(len(self.s.debug(K)["loyalties"]), 6)
        self.assertEqual(self.s.evaluate(K, "调骑")["context"]["在册铁骑"], 8000)
        self.assertEqual(self.s.evaluate(K, "削藩")["context"]["削藩警惕"], 75)

    def test_direction_origin_and_witnesses(self):
        before = self.s.get(F, B)
        self.assertTrue(self.s.record_event("举荐入仕", F, B, "举状", witnesses=[C], delay=0))
        self.assertFalse(self.s.record_event("举荐入仕", F, B, "举状", delay=0))
        self.assertGreater(self.s.get(B, F)["感恩"], 0)
        self.assertEqual(self.s.get(F, B), before)
        self.assertTrue(self.s.visible(C, B)["events"])
        self.assertEqual(self.s.visible(K, B)["events"], [])
        self.assertIn("举主", [r[1] for r in self.s.visible(C, F)["roles"]])
        self.s.record_event("救命之恩", F, C, "战报", delay=0)
        self.assertGreater(self.s.get(C, F)["感恩"], 0)
        self.s.record_event("争夺官位", B, F, "政敌", delay=0)
        self.assertGreater(self.s.get(F, B)["嫉妒"], 0)

    def test_gifts(self):
        opening = self.g.funds["内库"]
        self.command("赏赐财物")
        first = self.s.get(F, C)["感恩"]
        self.command("赏赐财物")
        self.assertLess(self.s.get(F, C)["感恩"], first * 2)
        self.assertEqual(self.g.funds["内库"] + self.s.wallet[F], opening)
        with self.assertRaises(ValueError):
            self.command("赏赐财物", n=opening)
        self.assertEqual(self.g.characters.rows[C]["spent"], 2)

    def test_just_and_unjust(self):
        self.s.record_event("依法问罪", F, B, "证据", delay=0)
        lawful = self.s.get(B, F)["怨恨"]
        self.s.record_event("无故罢官", C, B, "任免", delay=0)
        self.assertGreater(self.s.get(B, C)["怨恨"], lawful)
        self.s.record_event("杀父", F, B, "案卷", delay=0)
        self.assertEqual(
            self.s.sql("select half_life from memory where owner=? and event='案卷'", B).fetchone()[0],
            0,
        )

    def test_notice_and_order(self):
        before = self.s.get(K, C)
        self.g.decide(0, 0)
        self.days(7)
        self.assertEqual(self.s.get(K, C), before)
        self.days(1)
        self.assertGreater(self.s.get(K, C)["信任"], before["信任"])
        score = self.s.evaluate(K, "调骑")["score"]
        self.g.debt[0] = 50000
        self.assertLess(self.s.evaluate(K, "调骑")["score"], score)
        self.g.act({"kind": "restrain", "right": "统领西凉铁骑", "enabled": True})
        self.assertEqual(self.s.evaluate(K, "调骑")["choice"], "不可执行")
        self.assertIn("主将", [r[1] for r in self.s.visible(C, K)["roles"]])

    def test_appointment(self):
        self.command("许官", B)
        self.g.act({"kind": "staff", "seat": FINANCE, "actor": B})
        self.assertFalse(self.s.pending(B))
        self.assertTrue(self.g.g.can(B, "主持财政预算", "全国"))
        self.assertFalse(self.g.g.can(F, "主持财政预算", "全国"))
        self.assertIn("继任", [r[1] for r in self.s.visible(C, B)["roles"]])
        self.assertEqual(self.s.sql("select count(*) from settlement").fetchone()[0], 1)

    def test_breach(self):
        self.command("许官", B)
        self.days(30)
        self.assertEqual(self.s.pending(B)[0][4], "待履行")
        self.days(12)
        self.assertEqual(self.s.pending(B)[0][4], "逾期")
        self.assertLess(self.s.get(B, C)["信任"], 25)

    def test_debt_and_death(self):
        self.command("借款")
        self.assertFalse(any(r[1] == "债务人" for r in self.s.visible(K, F)["roles"]))
        self.g.characters.rows[F]["health"] = 0
        self.g.characters.status(F)
        self.g.g.advance_to(7300)
        self.s.tick()
        self.assertEqual(self.s.pending(C)[0][4], "逾期")
        self.s.settle(self.s.pending(C)[0][0], "依法处置", "结案文书")
        self.assertFalse(self.s.pending(C))
        self.assertTrue(self.s.visible(C, F)["events"])

    def test_loan_repaid(self):
        before = self.s.balance(C)
        self.command("借款")
        self.days(31)
        self.assertFalse(self.s.pending(C))
        self.assertEqual(self.s.balance(C), before)
        self.assertEqual(self.s.balance(F), 0)

    def test_investigation(self):
        self.command("派遣御史")
        self.assertFalse(self.s.reports(C))
        self.days(8)
        self.assertEqual(len(self.s.reports(C)), 1)
        with self.assertRaises(ValueError):
            self.command("交叉验证")
        self.command("问政")
        self.days(1)
        self.command("交叉验证")
        self.days(2)
        self.assertEqual(self.s.reports(C)[0][2], "交叉验证")
        self.assertFalse(self.s.reports(K))

    def test_migration_and_replay(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).parents[1] / "alpha") as d:
            base = Path(d)
            old = {"version": V2, "seed": 617, "day": 1, "actions": [{"kind": "advance", "step": "日"}]}
            (base / "auto.json").write_text(json.dumps(old), "utf8")
            s = Session(base / "new", previous=base)
            self.addCleanup(s.game.close)
            self.assertEqual(s.game.social_start, 1)
            self.assertNotIn("debug", s.profile(K, None))
            self.assertEqual(s.state()["people"][K]["loyal"], "未探明")
            self.assertTrue(s.profile(K, None, True)["debug"])
            for op in ["赏金", "派遣御史"]:
                s.game.act({"kind": "social", "actor": K, "op": op, "amount": 345})
            s.game.act({"kind": "advance", "step": "月"})
            s.save("1")
            t = s.read("1")
            self.addCleanup(t.close)
            self.assertEqual(list(t.social.db.iterdump()), list(s.game.social.db.iterdump()))
            self.assertEqual(t.state(), s.game.state())
            self.assertEqual(t.social.wallet, s.game.social.wallet)
            self.assertEqual(json.loads((base / "auto.json").read_text("utf8")), old)

    def test_snapshot(self):
        from contextlib import closing

        self.command("当众训斥")
        self.days(3)
        self.assertLess(self.s.query(F, C)[0]["strength"], 1)
        with closing(sqlite3.connect(":memory:")) as db:
            self.g.characters.export(db)
            self.s.export(db)
            self.assertEqual(db.execute("pragma foreign_key_check").fetchall(), [])
            self.assertEqual(db.execute("select count(*) from memory").fetchone()[0], 2)
            self.assertEqual(db.execute("select count(*) from character").fetchone()[0], 260)

    def test_investigator_must_hold_power(self):
        for key in ("御史台/御史大夫", "御史台/御史中丞"):
            self.g.staff(key, None)
        before = self.s.balance(C)
        with self.assertRaises(ValueError):
            self.command("派遣御史")
        self.assertEqual(self.s.balance(C), before)

    def test_arrival_and_no_double_payment(self):
        self.command("赏金")
        key = self.s.pending(C)[0][0]
        self.command("履行", contract=key)
        with self.assertRaises(ValueError):
            self.command("履行", contract=key)
        self.assertEqual(self.s.balance(F), 1000)
        self.command("赏赐财物", K)
        self.assertEqual(self.s.wallet[K], 0)
        self.g.characters.rows[K]["health"] = 0
        self.g.characters.status(K)
        self.days(8)
        self.assertEqual(self.s.balance(C) + self.s.balance(F), 30000000)

    def test_decay_aggregation(self):
        for _ in range(12):
            self.command("赏赐财物")
            self.days(6)
        self.days(260)
        memories = self.s.query(F, C)
        self.assertEqual(len(memories), 12)
        self.assertEqual(len(self.s.decay_groups[F, C]), 1)
        expected = sum(
            m["effects"]["感恩"] * 2 ** (-(self.s.day - m["received"]) / m["half"]) for m in memories
        )
        self.assertEqual(self.s.get(F, C)["感恩"], round(expected))
