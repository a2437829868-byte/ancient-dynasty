import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from dynasty.alpha import Session, fingerprint
from dynasty.character_data import FILE, build
from dynasty.reign import EMPEROR, FINANCE, KING, Reign


class CharacterTests(unittest.TestCase):
    def game(self, seed=617):
        game = Reign(seed)
        self.addCleanup(game.close)
        return game

    def test_template(self):
        with (
            closing(sqlite3.connect(":memory:")) as rebuilt,
            closing(sqlite3.connect(FILE.as_uri() + "?mode=ro", uri=True)) as db,
        ):
            build(rebuilt)
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])
            for (table,) in db.execute("SELECT name FROM sqlite_master WHERE type='table'"):
                sql = f'SELECT * FROM "{table}" ORDER BY rowid'
                self.assertEqual(db.execute(sql).fetchall(), rebuilt.execute(sql).fetchall(), table)
            for table, n in [
                ("character", 260),
                ("character_skill", 14560),
                ("character_personality", 6240),
                ("character_aptitude", 2600),
            ]:
                self.assertEqual(db.execute(f"SELECT count(*) FROM {table}").fetchone()[0], n)
            self.assertFalse(
                db.execute(
                    "SELECT task FROM task_skill_weight GROUP BY task HAVING sum(weight)<>100"
                ).fetchall()
            )

    def test_identity_and_access(self):
        g = self.game()
        self.assertEqual(len({s["actor"] for s in g.posts.values()}), 170)
        self.assertEqual(len(g.people), 260)
        for key, p in g.people.items():
            self.assertNotEqual(key, p["name"])
            r = g.characters.rows[key]
            self.assertEqual((len(r["skills"]), len(r["apt"]), len(r["personality"])), (56, 10, 24))
        g.people[KING]["name"] = g.people[EMPEROR]["name"]
        self.assertTrue(g.g.can(KING, "统领西凉铁骑", "凉州"))
        self.assertFalse(g.g.can(KING, "裁定国政", "全国"))
        self.assertEqual(g.characters.rows[KING]["location"], "凉州")

    def test_calendar_and_replay(self):
        a, b = self.game(), self.game()
        for _ in range(365):
            a.advance("日")
        b.advance("年")
        for actor in a.people:
            self.assertEqual(a.characters.detail(actor), b.characters.detail(actor))
        self.assertEqual(a.state(), b.state())
        self.assertEqual(a.people[EMPEROR]["age"], 35)

    def test_experience_and_decay(self):
        g = self.game()
        c = g.characters
        p = c.rows[EMPEROR]
        p["schedule"]["subject"] = "数学"
        g.advance("年")
        self.assertGreater(p["skills"]["数学"]["experience"], 0)
        self.assertLess(p["skills"]["造船"]["proficiency"], 100)
        self.assertGreater(p["skills"]["数学"]["proficiency"], p["skills"]["造船"]["proficiency"])
        self.assertGreater(c.effective(EMPEROR, "数学"), 0)
        for _, days, w, s, t, rest in p["activity"]:
            self.assertEqual(days * 24, w + s + t + rest)
        with closing(sqlite3.connect(":memory:")) as db:
            c.export(db)
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])
            self.assertGreater(db.execute("SELECT count(*) FROM experience_log").fetchone()[0], 0)

    def test_overwork_and_hours(self):
        g = self.game()
        c = g.characters
        r = c.rows[EMPEROR]
        for key, value in [("work", -1), ("sleep", 9), ("study", True), ("drill", "财政")]:
            with self.assertRaises(ValueError):
                c.schedule(EMPEROR, {**r["schedule"], key: value})
        g.act({"kind": "policy", "value": "常赋"})
        with self.assertRaises(ValueError):
            c.schedule(EMPEROR, {**r["schedule"], "work": 0, "private": 13})
        c.schedule(EMPEROR, {**r["schedule"], "work": 17, "sleep": 2, "private": 2})
        prev = c.evaluate(EMPEROR, "考察百官")["score"]
        g.advance("旬")
        self.assertGreater(r["fatigue"], 60)
        self.assertLess(c.evaluate(EMPEROR, "考察百官")["score"], prev)
        c.schedule(EMPEROR, {**r["schedule"], "sleep": 10, "work": 3, "private": 8})
        g.advance("旬")
        self.assertLess(r["fatigue"], 60)

    def test_zero_work_and_transfer(self):
        g = self.game()
        c = g.characters
        a = g.holder(FINANCE)["id"]
        r = c.rows[a]
        c.schedule(a, {**r["schedule"], "work": 0, "private": 13, "subject": "文学"})
        g.advance("月")
        self.assertEqual(r["skills"]["财政"]["experience"], 0)
        c.schedule(a, {**r["schedule"], "work": 8, "private": 5})
        g.advance("旬")
        g.staff(FINANCE, None)
        xp = r["skills"]["财政"]["experience"]
        self.assertGreater(xp, 0)
        g.advance("月")
        self.assertEqual(r["skills"]["财政"]["experience"], xp)
        self.assertFalse(g.g.can(a, "主持财政预算", "全国"))

    def test_health_removes_power_and_restores(self):
        g = self.game()
        c = g.characters
        c.condition(KING, "重病")
        self.assertFalse(g.g.can(KING, "指挥州军", "凉州"))
        self.assertFalse(c.evaluate(KING, "治理州政")["available"])
        for _ in range(36):
            g.advance("日")
        self.assertTrue(g.g.can(KING, "指挥州军", "凉州"))
        self.assertIn("病后初愈", c.rows[KING]["traits"])
        for _ in range(15):
            g.advance("日")
        self.assertNotIn("病后初愈", c.rows[KING]["traits"])
        n = c.effective(KING, "弓射")
        c.condition(KING, "肩伤")
        self.assertLess(c.effective(KING, "弓射"), n)

    def test_death(self):
        g = self.game()
        c = g.characters
        actor = g.holder(FINANCE)["id"]
        c.rows[actor]["health"] = 0
        c.status(actor)
        self.assertIsNone(g.holder(FINANCE))
        self.assertFalse(g.g.can(actor, "主持财政预算", "全国"))
        with self.assertRaises(ValueError):
            g.staff(FINANCE, actor)
        c.rows[EMPEROR]["health"] = 0
        c.status(EMPEROR)
        self.assertTrue(g.state()["ended"])
        self.assertFalse(g.g.can(EMPEROR, "裁定国政", "全国"))
        with self.assertRaises(ValueError):
            g.act({"kind": "advance", "step": "日"})

    def test_task_trace_and_preference(self):
        g = self.game()
        c = g.characters
        actor = g.holder(FINANCE)["id"]
        trace = c.evaluate(actor, "财政改革", resistance=5, team=2, information=1, roll=-1)
        self.assertEqual(trace["parts"]["财政"]["weight"], 30)
        self.assertAlmostEqual(trace["margin"], trace["score"] - 80)
        self.assertEqual(len(c.rows[actor]["personality"]), 24)
        old = c.preferences(actor)["效忠倾向"]
        g.people[actor]["loyal"] -= 10
        self.assertEqual(c.preferences(actor)["效忠倾向"], old - 5)
        with self.assertRaises(ValueError):
            c.evaluate(actor, "财政改革", roll=9)
        u = g.troops[0]
        a = g.holder(u["seat"])["id"]
        before = g.skill(u["seat"], "war")
        c.rows[a]["skills"]["练兵"]["base"] = 0
        self.assertLess(g.skill(u["seat"], "war"), before)

    def test_legacy_save_migration(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).parents[1] / "alpha") as tmp:
            base = Path(tmp)
            actions = [{"kind": "advance", "step": "月"}, {"kind": "promote", "actor": "谢怀瑾"}]
            old = {"version": fingerprint(True), "seed": 617, "day": 31, "actions": actions}
            file = base / "auto.json"
            data = json.dumps(old)
            file.write_text(data, encoding="utf8")
            session = Session(base / "new", base)
            g = session.game
            self.addCleanup(g.close)
            self.assertEqual(g.holder(FINANCE)["grade"], 4)
            self.assertEqual(g.migration, 2)
            g.act(
                {
                    "kind": "schedule",
                    "actor": EMPEROR,
                    "plan": {**g.characters.rows[EMPEROR]["schedule"], "subject": "监察"},
                }
            )
            g.act({"kind": "advance", "step": "月"})
            session.save("auto")
            loaded = session.read("auto")
            self.addCleanup(loaded.close)
            self.assertEqual(g.state(), loaded.state())
            self.assertEqual(g.characters.detail(EMPEROR), loaded.characters.detail(EMPEROR))
            self.assertEqual(file.read_text(encoding="utf8"), data)
