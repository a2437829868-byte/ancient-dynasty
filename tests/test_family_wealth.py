import json
import tempfile
import unittest
from pathlib import Path

from dynasty.alpha import Session, fingerprint
from dynasty.reign import KING


class FamilyWealthTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.session=Session(Path(temp.name))
        self.g=self.session.game
        self.addCleanup(self.g.close)
        self.a=KING

    def view(self):
        return self.session.profile(self.a,"")["assets"]

    def test_current_commands_do_not_register_or_deduct(self):
        a=dict(kind="assets",op="登记财产",actor=self.a, attested=True,
               evidence="虚拟田契01",category="私产",description="不存在的田产")
        with self.assertRaisesRegex(ValueError,"只读"):
            self.session.change(dict(action=a,revision=0,token=self.session.token,replay_assets=True))
        self.assertEqual(self.g.actions,[])
        self.assertTrue(self.view()["read_only"])
        self.assertNotIn("can_register",self.view())
        self.assertEqual(self.view()["personal"]["properties"],[])

    def test_delivered_royal_gift_is_automatically_visible_not_balance(self):
        self.g.act(dict(kind="social",op="赏赐财物",actor=self.a,amount=42))
        self.assertEqual(self.view()["awards"],[])
        for _ in range(8):
            self.g.act(dict(kind="advance",step="日"))
        v=self.view()
        self.assertEqual([(r["id"],r["amount"]) for r in v["awards"]],[("御令/0",42000)])
        self.assertIsNone(v["personal"]["cash"])
        self.assertIsNone(v["paid_cash"]["cash"])
        self.assertEqual(self.g.social.wallet[self.a],42)
        self.assertEqual(self.g.e.audit(),[])

    def test_actual_payroll_is_visible_only_after_posting(self):
        self.assertGreater(self.g.people[self.a]["pay"],0)
        self.assertIsNone(self.view()["paid_cash"]["cash"])
        self.g.e.collect("税粮实征验收",self.g.emperor,"京兆郡","田赋","夏")
        self.g.e.stipend("实发俸禄验收",self.g.emperor,self.a)
        v=self.view()["paid_cash"]
        self.assertEqual(v["cash"],self.g.e.balance("私产/"+self.a))
        self.assertGreater(v["cash"],0)
        self.assertEqual({x["id"] for x in v["movements"]},{"实发俸禄验收"})
        self.assertEqual(self.g.e.audit(),[])

    def test_previous_version_fixture_replays_once_and_can_be_resaved(self):
        old=Session(self.session.folder/"old")
        self.addCleanup(old.game.close)
        old.version=fingerprint(previous_assets=True)
        actions=[
            dict(kind="social",op="赏赐财物",actor=self.a,amount=50),
            *(dict(kind="advance",step="日") for _ in range(8)),
            dict(kind="assets",op="划入赏款",actor=self.a,receipt="御令/0",
                 evidence="旧账甲01",attested=True),
            dict(kind="assets",op="登记财产",actor=self.a,category="私产",description="旧田契",
                 evidence="旧田甲01",attested=True),
        ]
        original=old.path("1")
        original.write_text(json.dumps(dict(version=old.version,seed=617,day=8,
            names_version=2,actions=actions,migration=0,social_start=0)))
        before=original.read_bytes()
        session=Session(self.session.folder/"new", assets=old.folder)
        session.game.close()
        session.game=session.read("1")
        self.addCleanup(session.game.close)
        v=session.profile(self.a,"")["assets"]
        self.assertEqual(v["personal"]["cash"],50000)
        self.assertEqual(v["awards"][0]["posted_to_old_book"],"A00000010/赏款")
        self.assertEqual(v["personal"]["properties"][0]["description"],"旧田契")
        self.assertEqual(session.game.social.wallet[self.a],0)
        session.save("1")
        restored=session.read("1")
        self.addCleanup(restored.close)
        self.assertEqual(v,restored.assets.visible(self.a))
        self.assertEqual(original.read_bytes(),before)
        self.assertEqual(restored.e.audit(),[])

    def test_appended_handwritten_action_outside_replay_prefix_is_rejected(self):
        action=dict(kind="assets",op="登记财产",actor=self.a, attested=True,
                    evidence="越界契书01",category="私产",description="后加伪账")
        self.session.path("2").write_text(json.dumps(dict(version=self.session.version,day=0,
            seed=617, names_version=2,asset_replay_until=0,actions=[action])))
        with self.assertRaisesRegex(ValueError,"只读"):
            self.session.read("2")
