import json
import tempfile
import unittest
from pathlib import Path

from dynasty.alpha import Session, fingerprint
from dynasty.reign import EMPEROR, KING, Reign


class EstateTests(unittest.TestCase):
    def setUp(self):
        self.g = Reign()
        self.addCleanup(self.g.close)
        self.a, self.b = "P0171", "P0172"
        self.e = self.g.estates

    def children(self, *children):
        for a in children:
            self.g.genealogy.parent("proof/" + a, KING, a, status="在册", source="官谱")

    def death(self):
        self.g.g.advance_to(1)
        self.g.characters.rows[KING]["health"] = 0
        self.g.characters.status(KING, "独立验收")
        self.assertIsNone(self.g.prince)

    def cmd(self, op, *, evidence=None, **more):
        self.g.act(dict(kind="estate", actor=KING, op=op, evidence=evidence or "宗正案编号/" + op,
                        attested=True, **more))

    def funding(self):
        with self.g.e.db:
            self.g.e.db.execute("INSERT INTO journal VALUES('known-paid',0,?,'stipend','{}')",(EMPEROR,))
            self.g.e._move("known-paid", "国库", "私产/"+KING, "文", 10_001)

    def property(self):
        self.g.e.db.execute("""INSERT INTO family_property
            (id,owner,category,description,filed,source)
            VALUES('property',?,'私产','登记案卷中的藏书',0,'旧契书')""", (KING,))
        self.g.e.db.commit()

    def test_no_known_children_is_preserved_and_title_vacant(self):
        self.funding()
        self.death()
        before = self.e._balance(KING)
        self.assertGreater(before, 0)
        self.assertFalse(self.g.g.powers(KING, "凉州"))
        self.assertEqual(self.e.visible(KING)["children"],[])
        with self.assertRaisesRegex(ValueError,"无在册"):
            self.cmd("分配遗产")
        self.assertEqual(self.e._balance(KING),before)

    def test_multiple_children_need_ruling_for_goods_but_cash_is_split(self):
        self.children(self.a,self.b)
        self.property()
        self.funding()
        self.death()
        cash = self.e._balance(KING)
        before = self.g.e.balance("王府")
        with self.assertRaisesRegex(ValueError,"多人"):
            self.cmd("分配遗产")
        self.cmd("分配遗产",other=self.b)
        data = self.e.visible(KING)
        self.assertEqual(data["cash"],0)
        verdict = json.loads(data["case"]["verdict"])
        self.assertEqual(verdict["heirs"],[self.a,self.b])
        self.assertEqual(self.e._balance(self.a) + self.e._balance(self.b),cash)
        self.assertEqual(self.e._properties(self.b)[0]["description"],"登记案卷中的藏书")
        self.assertEqual(before,self.g.e.balance("王府"))
        self.assertEqual([],self.g.e.audit())
        with self.assertRaisesRegex(ValueError,"已结清"):
            self.cmd("分配遗产", evidence="补呈宗正案")
        self.assertEqual(self.e._balance(self.a) + self.e._balance(self.b),cash)

    def test_minor_needs_guardian_and_cannot_hold_royal_powers(self):
        self.children(self.a)
        self.g.people[self.a]["age"]=14
        self.death()
        with self.assertRaisesRegex(ValueError,"监护"):
            self.cmd("分配遗产")
        with self.assertRaisesRegex(ValueError,"成年"):
            self.cmd("承袭西凉王",other=self.a)
        self.g.genealogy.db.execute("INSERT INTO guardian VALUES(?,?,?,?,?,NULL,?,NULL)",
                                    ("test-guardian",self.a,self.b,1,100,"备案"))
        self.cmd("分配遗产")
        self.assertFalse(self.g.g.powers(self.a,"凉州"))
        self.assertIsNone(self.g.prince)

    def test_actual_succession_preserves_cavalry_and_restraint(self):
        self.children(self.a)
        self.g.act(dict(kind="restrain",right="统领西凉铁骑",enabled=True))
        roster = list(self.g.m.db.execute("SELECT * FROM roster"))
        self.death()
        self.cmd("承袭西凉王",other=self.a)
        self.assertEqual(self.g.prince,self.a)
        self.assertEqual(self.g.state()["prince"],self.a)
        self.assertFalse(self.g.g.powers(KING,"凉州"))
        self.assertNotIn("统领西凉铁骑",self.g.g.powers(self.a,"凉州"))
        self.g.act(dict(kind="restrain",right="统领西凉铁骑",enabled=False))
        self.assertIn("统领西凉铁骑",self.g.g.powers(self.a,"凉州"))
        self.assertEqual(roster,list(self.g.m.db.execute("SELECT * FROM roster")))
        self.assertEqual(self.e.visible(KING)["title"]["heir"],self.a)
        with self.assertRaisesRegex(ValueError,"前任"):
            self.cmd("承袭西凉王",other=self.a,evidence="重复承袭备案")

    def test_partition_only_existing_property_without_creating_cash(self):
        self.children(self.a)
        self.property()
        cash=self.e._balance(KING)
        self.cmd("分家",other=self.a,ref="property")
        self.assertFalse(self.e._properties(KING))
        self.assertEqual(self.e._properties(self.a)[0]["description"],"登记案卷中的藏书")
        self.assertEqual(self.e._balance(KING),cash)
        self.assertEqual(self.e._balance(self.a),0)
        with self.assertRaisesRegex(ValueError,"本人的"):
            self.cmd("分家",other=self.a,ref="property",evidence="第二次分家呈请")

    def test_frozen_debt_must_clear_once_before_distribution(self):
        self.children(self.a)
        self.funding()
        self.g.e.db.execute(
            "INSERT INTO journal VALUES('legacy-note',0,?,'宗正/借据','{}')",(EMPEROR,))
        self.g.e.db.execute("""INSERT INTO family_debt
            (id,creditor,debtor,principal,opened,due,source,status,issued)
            VALUES('debt','ZHOU',?,100,0,10,'旧契','有效','legacy-note')""",(KING,))
        self.g.e.db.commit()
        self.death()
        before=self.e._balance(KING)
        self.assertEqual(self.e.visible(KING)["debts"][0]["status"],"冻结")
        with self.assertRaisesRegex(ValueError,"未清偿债务"):
            self.cmd("分配遗产")
        self.cmd("清偿遗债",ref="debt")
        self.assertEqual(self.g.assets._cash("ZHOU"),100)
        self.assertEqual(self.e.visible(KING)["debts"][0]["estate_paid"],100)
        with self.assertRaisesRegex(ValueError,"已清算"):
            self.cmd("清偿遗债",ref="debt",evidence="再次清偿呈请")
        self.cmd("分配遗产")
        self.assertEqual(self.e._balance(self.a),before-100)
        self.assertEqual([],self.g.e.audit())

    def test_v7_source_is_read_only_and_new_save_replays(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            session=Session(root/"now")
            self.addCleanup(session.game.close)
            session.game.act(dict(kind="advance",step="日"))
            session.save("1")
            raw=json.loads(session.path("1").read_text(encoding="utf8"))
            raw["version"]=fingerprint(previous_wealth=True)
            source=root/"old"
            source.mkdir()
            old=source/"1.json"
            old.write_text(json.dumps(raw),encoding="utf8")
            original=old.read_bytes()
            loaded=Session(root/"isolated",assets=source)
            self.addCleanup(loaded.game.close)
            loaded.game.close()
            loaded.game=loaded.read("1")
            self.assertEqual(loaded.game.state(),session.game.state())
            self.assertEqual(old.read_bytes(),original)
            loaded.save("1")
            new=loaded.read("1")
            self.addCleanup(new.close)
            self.assertEqual(new.state(),loaded.game.state())
