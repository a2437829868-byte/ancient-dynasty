import tempfile
import unittest
from pathlib import Path

from dynasty.alpha import Session


class FamilyAssetsTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.session=Session(Path(temp.name))
        self.g=self.session.game
        self.addCleanup(self.g.close)
        self.e=self.g.emperor
        self.a,self.b,self.c=[a for a,p in self.g.people.items()
                              if p["kind"]=="宗室" and a!=self.e][:3]
        self.outsider=next(a for a,p in self.g.people.items() if p["kind"]!="宗室")

    def record(self, op, actor=None, **extra):
        self.g.act(dict(kind="assets",op=op,actor=actor or self.a,
            evidence=extra.pop("evidence",f"宗正簿/{len(self.g.actions)+1}"),attested=True,**extra), replay_asset_record=True)

    def advance(self, n):
        for _ in range(n):
            self.g.act(dict(kind="advance",step="日"))

    def grant(self, actor, n):
        key=f"御令/{len(self.g.actions)}"
        self.g.act(dict(kind="social",op="赏赐财物",actor=actor,amount=n))
        while not self.g.assets.receipts(actor):
            self.advance(1)
        return key

    def fund(self, actor, n):
        self.record("划入赏款",actor,receipt=self.grant(actor,n))

    def test_unknown_wealth_and_scope_privacy(self):
        view=self.g.assets.visible(self.a)
        self.assertIsNone(view["personal"]["cash"])
        self.assertFalse(view["personal"]["properties"])
        self.assertFalse(self.g.assets.visible(self.outsider)["available"])
        with self.assertRaises(ValueError):
            self.record("登记财产",self.outsider,category="私产",description="田地")
        with self.assertRaises(ValueError):
            self.record("登记财产",category="私产",description="田地",owner="王府")

    def test_deed_and_company_share_are_separate_from_cash(self):
        self.record("登记财产",category="私产",description="武威田契")
        self.record("登记财产",category="族产",owner="ZHOU",description="周氏义庄")
        self.record("登记财产",category="商号份额",description="隆和商号",business="SH01",shares_bp=6000)
        with self.assertRaises(ValueError):
            self.record("登记财产",self.b,category="商号份额",description="隆和商号",business="SH01",shares_bp=5000)
        view=self.g.assets.visible(self.a)
        self.assertEqual({r["category"] for r in view["personal"]["properties"]},{"私产","商号份额"})
        self.assertEqual([r["category"] for r in view["clan"]["properties"]],["族产"])
        self.assertIsNone(view["personal"]["cash"])
        deed=next(p["id"] for p in view["personal"]["properties"] if p["category"]=="私产")
        self.record("核销财产",ref=deed)
        self.assertEqual(next(p for p in self.g.assets.visible(self.a)["personal"]["properties"] if p["id"]==deed)["status"],"已核销")
        with self.assertRaises(ValueError):
            self.record("核销财产",ref=deed)

    def test_gift_bridge_has_one_source_and_no_second_public_debit(self):
        key=self.grant(self.a,50)
        funds=self.g.funds.copy()
        self.record("划入赏款",receipt=key)
        self.assertEqual(self.g.funds,funds)
        self.assertEqual(self.g.social.wallet[self.a],0)
        view=self.g.assets.visible(self.a)
        self.assertEqual(view["personal"]["cash"],50000)
        with self.assertRaises(ValueError):
            self.record("划入赏款",receipt=key)
        self.assertEqual(self.g.e.audit(),[])

    def test_family_loan_and_repayment_share_the_fiscal_journal(self):
        self.fund(self.a,50)
        self.record("缴入族产",amount=40000)
        self.record("订立借据",creditor="ZHOU",debtor=self.b,amount=30000,days=5)
        view=self.g.assets.visible(self.b)
        loan=view["personal"]["loans"][0]["id"]
        self.assertEqual(view["personal"]["cash"],30000)
        self.assertEqual(self.g.assets.visible(self.a)["personal"]["cash"],10000)
        self.advance(5)
        state=self.g.assets.visible(self.b)["personal"]
        self.assertEqual(state["loans"][0]["status"],"已归还")
        self.assertEqual(state["cash"],0)
        with self.assertRaises(ValueError):
            self.record("办理还款",self.b,ref=loan)
        self.assertEqual(self.g.e.audit(),[])
        for cmd in (state["loans"][0]["issued"],state["loans"][0]["settled"]):
            self.assertEqual(tuple(self.g.e.db.execute("SELECT count(*),sum(delta) FROM entries WHERE cmd=?", (cmd,)).fetchone()),(2,0))

    def test_denied_public_accounts_and_insufficient_balance_make_no_ledger_entry(self):
        funds=self.g.funds.copy()
        for public in ("国库","内库","王府","军需"):
            with self.assertRaises(ValueError):
                self.record("订立借据",creditor=public,debtor=self.b,amount=500,days=5)
        with self.assertRaises(ValueError):
            self.record("订立借据",creditor=self.a,debtor=self.b,amount=500,days=5)
        self.assertEqual(self.g.funds,funds)
        self.assertEqual(self.g.e.db.execute("SELECT count(*) FROM journal").fetchone()[0],0)

    def test_independent_guarantee_pays_once_only_after_due(self):
        self.fund(self.a,50)
        self.fund(self.c,50)
        self.record("订立借据",creditor=self.a,debtor=self.b,guarantor=self.c,
                    guarantee_attested=True,guarantee_evidence="担保正本甲01",amount=35000,days=2)
        loan=self.g.assets.visible(self.b)["personal"]["loans"][0]
        self.assertTrue(loan["guarantee_id"].startswith("G"))
        self.assertEqual(loan["guarantee_source"],"担保正本甲01")
        self.record("缴入族产",self.b,amount=35000)
        with self.assertRaises(ValueError):
            self.record("办理还款",self.b,ref=loan["id"])
        self.advance(2)
        loan=self.g.assets.visible(self.c)["personal"]["loans"][0]
        self.assertEqual((loan["status"],loan["guarantee_status"],loan["payer"]),("已代偿","已代偿",self.c))
        self.assertEqual(loan["settled"],loan["guarantee_movement"])
        self.assertEqual(self.g.assets.visible(self.c)["personal"]["cash"],15000)
        self.assertEqual(self.g.assets.visible(self.a)["personal"]["cash"],50000)
        self.assertEqual(self.g.e.audit(),[])
        self.g.assets.tick()
        self.assertEqual(self.g.e.db.execute("SELECT count(*) FROM movement WHERE cmd=?", (loan["settled"],)).fetchone()[0],1)

    def test_overdue_then_manual_repayment_and_replay(self):
        self.fund(self.a,40)
        self.record("订立借据",creditor=self.a,debtor=self.b,amount=20000,days=1)
        self.record("缴入族产",self.b,amount=20000)
        self.advance(1)
        loan=self.g.assets.visible(self.b)["personal"]["loans"][0]
        self.assertEqual(loan["status"],"逾期")
        self.assertIsNone(loan["settled"])
        self.fund(self.b,20)
        self.record("办理还款",self.b,ref=loan["id"])
        self.session.save("1")
        replay=self.session.read("1")
        self.addCleanup(replay.close)
        self.assertEqual(replay.assets.visible(self.a),self.g.assets.visible(self.a))
        self.assertEqual(replay.assets.visible(self.b),self.g.assets.visible(self.b))
        self.assertEqual(replay.e.audit(),[])
        self.assertEqual(list(replay.e.db.execute("SELECT * FROM entries")),list(self.g.e.db.execute("SELECT * FROM entries")))
        self.assertEqual(replay.funds,self.g.funds)

    def test_failed_guarantee_and_live_permission_are_not_cash_movements(self):
        self.fund(self.a,25)
        before=list(self.g.e.db.execute("SELECT * FROM entries"))
        with self.assertRaises(ValueError):
            self.record("订立借据",creditor=self.a,debtor=self.b,guarantor=self.c,amount=1000,days=2)
        self.g.g.unavailable.add(self.e)
        self.assertTrue(self.g.assets.visible(self.a)["read_only"])
        with self.assertRaises(ValueError):
            self.record("缴入族产",amount=1000)
        self.assertEqual(before,list(self.g.e.db.execute("SELECT * FROM entries")))

    def test_death_freezes_the_book_without_estate_transfer(self):
        self.fund(self.a,20)
        self.record("订立借据",creditor=self.a,debtor=self.b,amount=15000,days=2,
                    guarantor=self.c,guarantee_evidence="独立担保甲",guarantee_attested=True)
        snapshot=list(self.g.e.db.execute("SELECT * FROM entries"))
        self.g.characters.rows[self.b]["health"]=0
        self.g.characters.status(self.b,"病故")
        self.advance(2)
        loan=self.g.assets.visible(self.a)["personal"]["loans"][0]
        self.assertEqual(loan["status"],"冻结")
        self.assertEqual(loan["guarantee_status"],"冻结")
        self.assertIsNone(loan["settled"])
        self.assertEqual(snapshot,list(self.g.e.db.execute("SELECT * FROM entries")))

    def test_previous_named_family_save_remains_intact(self):
        import json
        from dynasty.alpha import fingerprint
        partner=next(i for i,p in self.g.people.items()
                     if p["sex"]=="女" and p["kind"]!="宗室" and p["age"]<=40)
        self.g.act(dict(kind="family",op="婚姻",actor=self.e,other=partner,evidence="合婚备案甲",attested=True))
        self.advance(1)
        old=self.session.path("2")
        old.write_text(json.dumps(dict(version=fingerprint(previous_names=True),day=self.g.g.day,
            seed=self.g.seed,names_version=2,actions=self.g.actions,migration=0,social_start=0)))
        original=old.read_bytes()
        loaded=self.session.read("2")
        self.addCleanup(loaded.close)
        self.assertEqual(loaded.people,self.g.people)
        self.assertEqual(loaded.genealogy.profile(self.e,1,self.e),self.g.genealogy.profile(self.e,1,self.e))
        self.assertIsNone(loaded.assets.visible(self.e)["personal"]["cash"])
        self.assertEqual(old.read_bytes(),original)

    def test_unrelated_and_undelivered_awards_cannot_be_imported(self):
        key=f"御令/{len(self.g.actions)}"
        self.g.act(dict(kind="social",op="赏赐财物",actor=self.a,amount=50))
        self.assertFalse(self.g.assets.receipts(self.a))
        with self.assertRaises(ValueError):
            self.record("划入赏款",receipt=key)
        self.advance(8)
        self.assertTrue(self.g.assets.receipts(self.a))
        self.assertFalse(self.g.assets.receipts(self.b))
        with self.assertRaises(ValueError):
            self.record("划入赏款",self.b,receipt=key)
        self.assertIsNone(self.g.assets.visible(self.b)["personal"]["cash"])
