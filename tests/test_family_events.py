import json
import tempfile
import unittest
from pathlib import Path

from dynasty.alpha import Session
from dynasty.reign import Reign


class FamilyEvents(unittest.TestCase):
    def setUp(self):
        self.g = Reign()
        self.addCleanup(self.g.close)
        self.a = self.g.emperor
        self.b = next(i for i, p in self.g.people.items()
                      if p["sex"] == "女" and p["kind"] != "宗室" and 18 <= p["age"] <= 40)

    def record(self, op, a, b=None, **extra):
        self.g.act(dict(kind="family", op=op, actor=a, other=b, evidence="宗正案001",
                        attested=True, **extra))

    def advance(self, days):
        goal = self.g.g.day + days
        while self.g.g.day < goal:
            self.g.act({"kind": "advance", "step": "日"})

    def child(self):
        self.record("婚姻", self.a, self.b)
        self.advance(1)
        self.record("出生", self.a)
        self.g.act({"kind": "advance", "step": "年"})
        self.assertEqual(len(self.g.people), 261)
        return next(i for i in self.g.people if i.startswith("N"))

    def test_marriage_uses_shared_calendar(self):
        self.record("婚姻", self.a, self.b)
        self.assertFalse(self.g.genealogy.profile(self.a, 0, self.a)["marriages"])
        self.advance(1)
        result = self.g.genealogy.profile(self.a, 1, self.a)["marriages"]
        self.assertEqual([(x["spouse_a"], x["spouse_b"], x["start"]) for x in result],
                         [(self.a, self.b, 1)])
        with self.assertRaises(ValueError):
            self.record("婚姻", self.a, self.b)

    def test_birth_registers_real_child_and_replays(self):
        child = self.child()
        p = self.g.people[child]
        self.assertEqual((p["age"], p["grade"], p["post"]), (0, None, None))
        self.assertEqual(self.g.characters.rows[child]["birth"], 281)
        profile = self.g.genealogy.profile(child, self.g.g.day, self.a)
        self.assertEqual({x["person"] for x in profile["ancestors"]}, {self.a, self.b})
        self.assertEqual(profile["memberships"][0]["clan"], "周氏")
        with tempfile.TemporaryDirectory() as folder:
            session = Session(Path(folder))
            session.game.close()
            session.game = self.g
            session.save("1")
            restored = session.read("1")
            self.addCleanup(restored.close)
            self.assertEqual(self.g.people, restored.people)
            self.assertEqual(self.g.family.visible(self.a), restored.family.visible(self.a))
            self.assertEqual(restored.genealogy.profile(child, restored.g.day, self.a), profile)

    def test_consent_authority_and_close_relatives(self):
        with self.assertRaises(ValueError):
            self.g.act(dict(kind="family", op="婚姻", actor=self.a, other=self.b,
                            evidence="宗正案001", attested=False))
        regular = next(i for i,p in self.g.people.items() if p["kind"]=="文")
        with self.assertRaises(ValueError):
            self.record("婚姻", regular, self.b)
        self.g.genealogy.parent("proof", self.a, self.b, source="fixture")
        with self.assertRaises(ValueError):
            self.record("婚姻", self.a, self.b)
        self.assertEqual(self.g.actions, [])

    def test_guardianship_and_adoption_are_independent_of_blood(self):
        child = self.child()
        adult = next(i for i,p in self.g.people.items() if p["age"] >= 25 and i not in (self.a,self.b))
        self.record("监护", child, adult)
        self.advance(1)
        self.assertTrue(self.g.family.visible(child)["guardians"][0]["active"])
        self.record("收养", child, adult)
        self.advance(1)
        profile = self.g.genealogy.profile(child, self.g.g.day, self.a)
        self.assertEqual({x["person"] for x in profile["ancestors"]}, {self.a, self.b})
        self.assertIn(adult, {x["person"] for x in profile["legal_ancestors"]})
        self.assertFalse(self.g.family.visible(child)["guardians"][0]["active"])
        with self.assertRaises(ValueError):
            self.record("收养", child, adult)

    def test_waiting_birth_cancelled_if_mother_dies(self):
        self.record("婚姻", self.a, self.b)
        self.advance(1)
        self.record("出生", self.a)
        with self.assertRaises(ValueError):
            self.record("出生", self.b)
        self.g.characters.rows[self.b]["health"] = 0
        self.g.characters.status(self.b, "病故")
        self.g.act({"kind": "advance", "step": "年"})
        self.assertEqual(len(self.g.people), 260)
        self.assertEqual(self.g.family.visible(self.a)["events"][0]["status"], "退回")

    def test_birth_waiting_save_and_exactly_once_under_fast_forward(self):
        self.record("婚姻", self.a, self.b)
        self.advance(1)
        self.record("出生", self.a)
        self.assertEqual(len(self.g.people), 260)
        with tempfile.TemporaryDirectory() as folder:
            session = Session(Path(folder))
            session.game.close()
            session.game = self.g
            session.save("1")
            restored = session.read("1")
            self.addCleanup(restored.close)
            self.assertEqual(restored.family.visible(self.a), self.g.family.visible(self.a))
            self.g.act({"kind": "advance", "step": "年"})
            for _ in range(self.g.g.day - restored.g.day):
                restored.act({"kind": "advance", "step": "日"})
            self.assertEqual(restored.people, self.g.people)
            before = self.g.family.visible(self.a)
            self.g.family.tick()
            self.g.family.tick()
            self.assertEqual(before, self.g.family.visible(self.a))
            self.assertEqual(len(self.g.people), 261)

    def test_guardian_ends_on_death_and_can_be_replaced(self):
        child = self.child()
        adults = [i for i,p in self.g.people.items() if p["age"] >= 25 and i not in (self.a,self.b)]
        self.record("监护", child, adults[0])
        self.advance(1)
        with self.assertRaises(ValueError):
            self.record("监护", child, adults[1])
        self.g.characters.rows[adults[0]]["health"] = 0
        self.g.characters.status(adults[0], "病故")
        self.assertFalse(self.g.family.visible(child)["guardians"][0]["active"])
        self.record("监护", child, adults[1])
        self.advance(1)
        self.assertTrue(self.g.family.visible(child)["guardians"][0]["active"])

    def test_old_save_remains_unmodified_when_new_slot_is_saved(self):
        from dynasty.alpha import fingerprint
        with tempfile.TemporaryDirectory() as folder:
            old = Path(folder) / "old"
            old.mkdir()
            old_path = old / "auto.json"
            old_path.write_text(json.dumps(dict(version=fingerprint(previous=True), day=1,
                seed=617, actions=[dict(kind="advance",step="日")], migration=0, social_start=0)))
            original = old_path.read_bytes()
            session = Session(Path(folder) / "new", relations=old)
            self.addCleanup(session.game.close)
            self.assertEqual(session.game.g.day, 1)
            self.assertEqual(session.game.family.visible(self.a)["events"], [])
            session.save("auto")
            self.assertEqual(old_path.read_bytes(), original)
            self.assertNotEqual(session.path("auto").read_bytes(), original)

    def test_birth_and_guardianship_through_adulthood(self):
        child = self.child()
        guardian = next(i for i,p in self.g.people.items() if p["age"] < 35 and p["age"] >= 25
                        and i not in (self.a,self.b))
        self.record("监护", child, guardian)
        self.advance(1)
        for _ in range(19):
            self.g.act({"kind": "advance", "step": "年"})
        self.assertEqual(len(self.g.people), 261)
        self.assertGreaterEqual(self.g.people[child]["age"], 18)
        self.assertEqual(self.g.characters.rows[child]["schedule"]["work"], 8)
        record = self.g.family.visible(child)["guardians"][0]
        self.assertEqual(record["reason"], "成年")
        self.assertEqual(record["stop"], self.g.people[child]["birth"]+18*365)
