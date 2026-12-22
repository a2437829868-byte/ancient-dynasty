"""三代独立剧本和皇帝视角回归；不会用测试家世填充正式开局。"""

import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from dynasty.alpha import Session
from dynasty.genealogy import Genealogy
from dynasty.reign import EMPEROR, KING, Reign


class GenealogyTests(unittest.TestCase):
    def setUp(self):
        # A、X 同名，且第三代并不是祖辈婚配信息的持有人。
        self.people = dict(A="周明", B="周安", C="周宁", X="周明", M="王英", U="王宁")
        self.g = Genealogy(self.people)
        self.addCleanup(self.g.close)
        self.g.clan("ZH", "周氏", "族册")
        self.g.branch("ZH-2", "ZH", "二房", "分房文书")
        self.g.member("mem-c", "C", "ZH", branch="ZH-2", source="宗簿", descent="嫡", status="入籍")
        self.g.parent("ab", "A", "B", source="乙出生簿", start=2)
        self.g.parent("bc", "B", "C", source="丙出生簿", start=5)
        self.g.parent("xc", "X", "C", source="立嗣文书", kind="收养", start=9, stop=30, status="立嗣", public=False)
        self.g.marry("bm", "M", "B", source="婚书", start=3, stop=20, status="正婚")

    def test_three_generations_and_homonym(self):
        self.assertEqual(self.people["A"], self.people["X"])
        self.assertEqual(self.g.ancestors("C", 10), [{"person": "B", "generation": 1}, {"person": "A", "generation": 2}])
        self.assertEqual(self.g.ancestors("C", 10, kind="收养", viewer="C"), [{"person": "X", "generation": 1}])
        self.assertEqual(self.g.ancestors("C", 10, kind="收养", viewer="U"), [])
        self.assertFalse(self.g.ancestors("C", 30, kind="收养", viewer="C"))
        self.assertFalse(self.g.ancestors("C", 4))
        self.assertEqual(self.g.profile("C", 10, "U")["memberships"][0]["branch"], "二房")

    def test_reject_lineage_cycle_and_invalid_references(self):
        for ancestor, descendant in (("C", "A"), ("C", "C"), ("C", "X")):
            with self.assertRaisesRegex(ValueError, "循环"):
                self.g.parent("bad", ancestor, descendant, source="错误记录")
        with self.assertRaises(ValueError):
            self.g.parent("bad", "404", "C", source="错误记录")
        with self.assertRaisesRegex(ValueError, "凭据"):
            self.g.parent("bad", "M", "C", source=" ")
        self.g.clan("W", "王氏", "另录")
        with self.assertRaises(ValueError):
            self.g.member("bad", "U", "W", branch="ZH-2", source="错房")

    def test_marriage_order_and_recorded_dates(self):
        r = self.g.profile("B", 10, "U")["marriages"][0]
        self.assertEqual((r["spouse_a"], r["spouse_b"], r["stop"]), ("B", "M", None))
        self.assertEqual(self.g.profile("M", 20, "U")["marriages"][0]["stop"], 20)
        with self.assertRaises(ValueError):
            self.g.marry("duplicate", "B", "M", source="婚书", start=3)

    def test_hidden_intermediate_blocks_ancestry(self):
        self.g.parent("mc", "M", "B", source="密录", public=False)
        self.assertNotIn("M", [x["person"] for x in self.g.ancestors("C", 10, viewer="C")])
        self.assertIn("M", [x["person"] for x in self.g.ancestors("C", 10, viewer="M")])

    def test_sql_snapshot(self):
        with closing(sqlite3.connect(":memory:")) as db:
            db.executescript("PRAGMA foreign_keys=ON; CREATE TABLE character(id TEXT PRIMARY KEY);")
            db.executemany("INSERT INTO character VALUES(?)", ((p,) for p in self.people))
            self.g.export(db)
            self.assertEqual(db.execute("SELECT count(*) FROM parentage").fetchone()[0], 3)
            self.assertFalse(db.execute("PRAGMA foreign_key_check").fetchall())

    def test_alpha_replays_previous_save_without_inferring_or_rewriting(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "existing"
            folder.mkdir()
            # Phase 2 fingerprint, captured before the change or any database rebuild.
            version = Path(__file__).parent.joinpath("fixtures/phase2_fingerprint.txt").read_text().strip()
            actions = [{"kind": "advance", "step": "日"}]
            old = folder / "auto.json"
            old.write_text(json.dumps(dict(version=version, day=1, seed=617, actions=actions, migration=0, social_start=0)))
            original = old.read_bytes()
            session = Session(Path(tmp) / "new", previous=folder)
            self.addCleanup(session.game.close)
            self.assertEqual(old.read_bytes(), original)
            self.assertEqual(session.game.g.day, 1)
            self.assertEqual(session.profile(KING, "")["genealogy"]["memberships"][0]["clan"], "周氏")
            self.assertFalse(session.profile(KING, "")["genealogy"]["ancestors"])
            ordinary = next(k for k, p in session.game.people.items() if p["kind"] != "宗室")
            self.assertFalse(session.profile(ordinary, "")["genealogy"]["memberships"])
            with closing(Reign(names_version=1)) as continuous:
                continuous.act(actions[0])
                self.assertEqual(continuous.state(), session.game.state())
                self.assertEqual(continuous.genealogy.profile(KING, 1, EMPEROR),
                                 session.game.genealogy.profile(KING, 1, EMPEROR))
