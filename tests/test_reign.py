import tempfile
import unittest
from pathlib import Path

from dynasty.alpha import Session
from dynasty.reign import EMPEROR, FINANCE, KING, Reign, first, period


class ThroneTests(unittest.TestCase):
    def start(self, seed=617):
        game = Reign(seed)
        self.addCleanup(game.close)
        return game

    def test_postings_and_rights(self):
        game = self.start()
        self.assertEqual((len(game.provinces), len(game.posts), len(game.people)), (13, 170, 260))
        self.assertEqual(len(game.g._active()), 170)
        self.assertEqual(len(game.troops), 36)
        self.assertEqual(game.army["regular"], 900000)
        self.assertEqual(game.funds["国库"], 35000000)
        self.assertEqual(game.share, 80)
        for p in game.provinces.values():
            for k in [p["seat"], *p["team"]]:
                self.assertEqual(game.posts[k]["area"], p["province"])
        for actor in (KING, EMPEROR):
            with self.assertRaises(PermissionError):
                game.staff(game.people[actor]["post"], None)
        game.act({"kind": "restrain", "right": "统领西凉铁骑", "enabled": True})
        self.assertFalse(game.m.preview(KING, "西凉铁骑", "武威郡")["allowed"])
        game.act({"kind": "restrain", "right": "统领西凉铁骑", "enabled": False})
        self.assertTrue(game.m.preview(KING, "西凉铁骑", "武威郡")["allowed"])

    def test_replace(self):
        a = self.start()
        b = self.start()
        old = a.holder(FINANCE)["id"]
        seat = a.provinces["雍州"]["seat"]
        with self.assertRaises(ValueError):
            a.staff(seat, old)
        self.assertTrue(a.g.can(old, "主持财政预算", "全国"))
        candidate = min(
            (p for p in a.people.values() if not p["post"] and p["kind"] == "文"),
            key=lambda p: p["finance"],
        )
        new = candidate["id"]
        a.staff(FINANCE, new)
        self.assertFalse(a.g.can(old, "主持财政预算", "全国"))
        self.assertTrue(a.g.can(new, "主持财政预算", "全国"))
        before = candidate["pay"]
        a.promote(new)
        self.assertGreater(candidate["pay"], before)
        self.assertEqual(a.g.compensation(new)["total_wen"], candidate["pay"])
        with self.assertRaises(ValueError):
            a.promote(new)
        a.advance("月")
        b.advance("月")
        self.assertLess(a.books[0]["income"], b.books[0]["income"])

    def test_dates(self):
        for m in range(121):
            self.assertEqual(period(first(m)), m)
            self.assertEqual(period(first(m) - 1), m - 1)
        a = self.start()
        b = self.start()
        for _ in range(365):
            a.advance("日")
        for _ in range(36):
            b.advance("旬")
        self.assertEqual(a.g.day, 365)
        self.assertEqual(a.state(), b.state())

    def test_memorial_and_policy(self):
        a = self.start()
        b = self.start()
        a.decide(0, 0)
        with self.assertRaises(ValueError):
            a.decide(0, 0)
        self.assertEqual(a.funds["王府"], 1280000)
        self.assertEqual(a.funds["国库"], 34200000)
        a.act({"kind": "policy", "value": "轻徭"})
        for _ in range(3):
            a.advance("月")
            b.advance("月")
        self.assertLess(a.books[0]["income"], b.books[0]["income"])
        self.assertGreater(a.provinces["豫州"]["mood"], b.provinces["豫州"]["mood"])
        self.assertTrue(all(p["id"] > 2 for p in a.pending))

    def test_economy_10_years(self):
        a = self.start(2)
        a.decide(1, 0)
        a.act({"kind": "transfer"})
        for _ in range(2):
            a.act({"kind": "sell", "area": "豫州"})
        with self.assertRaises(ValueError):
            a.act({"kind": "sell", "area": "豫州"})
        with self.assertRaises(PermissionError):
            a.act({"kind": "sell", "area": "凉州"})
        for m in range(120):
            old = sum(a.funds.values())
            stock = sum(p["stock"] for p in a.provinces.values())
            debt = a.arrears
            a.advance("月")
            book = a.books[0]
            self.assertEqual(sum(a.funds.values()), old + book["income"] - book["paid"])
            self.assertEqual(debt + book["military"] + book["expense"], book["paid"] + book["arrears"])
            self.assertEqual(
                sum(p["stock"] for p in a.provinces.values()), stock + book["rice"] - book["grain"]
            )
            self.assertGreaterEqual(min(a.funds.values()), 0)
            self.assertGreaterEqual(min(p["stock"] for p in a.provinces.values()), 0)
        self.assertEqual(a.g.day, 3650)

    def test_save_and_resume(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).parents[1] / "alpha") as tmp:
            session = Session(Path(tmp))

            def run(**action):
                session.change(
                    {"token": session.token, "revision": len(session.game.actions), "action": action}
                )

            try:
                run(kind="advance", step="月")
                run(kind="decide", id=1, choice=2)
                run(kind="staff", seat=FINANCE, actor=None)
                run(kind="save", slot="1")
                run(kind="advance", step="年")
                expected = session.game.state()
                run(kind="new", seed=22)
                run(kind="load", slot="1")
                run(kind="advance", step="年")
                self.assertEqual(session.game.state(), expected)
                with self.assertRaises(ValueError):
                    session.path("../outside")
            finally:
                session.game.close()
