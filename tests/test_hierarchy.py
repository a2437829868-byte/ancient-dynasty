import tempfile
import unittest
from pathlib import Path
from dynasty.alpha import Session
from dynasty.reign import EMPEROR, KING


class HierarchyTests(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.session = Session(Path(d.name))
        self.g = self.session.game
        self.addCleanup(self.g.close)

    def view(self, actor):
        return self.session.profile(actor, "")["hierarchy"]

    def test_unknown_relatives_do_not_follow_surname_or_clan_membership(self):
        h = self.view(EMPEROR)
        self.assertEqual([n["id"] for n in h["family"]["nodes"]], [EMPEROR])
        self.assertEqual(h["family"]["edges"], [])
        self.assertGreater(len(h["clans"][0]["groups"][0]["members"]), 1)

    def test_family_edges_are_typed_and_respect_viewer_and_day(self):
        ids = list(self.g.people)[1:6]
        mother, child, spouse, guardian, secret = ids
        g = self.g.genealogy
        g.parent("a", mother, EMPEROR, source="家谱")
        g.parent("b", EMPEROR, child, source="家谱")
        g.parent("c", guardian, child, source="收养呈请", kind="收养", start=4)
        g.parent("d", spouse, child, source="家谱")
        g.parent("e", secret, mother, source="未报家谱", public=False)
        g.marry("m", EMPEROR, spouse, source="婚书")
        visible = self.view(EMPEROR)["family"]
        self.assertEqual({n["id"]:n["generation"] for n in visible["nodes"]},
                         {mother:-1,EMPEROR:0,spouse:0,child:1})
        self.assertEqual({(r["start"],r["end"],r["kind"]) for r in visible["edges"]},
                         {(mother,EMPEROR,"血缘"),(EMPEROR,child,"血缘"),(spouse,child,"血缘"),
                          (*sorted([EMPEROR,spouse]),"婚姻")})
        self.assertNotIn(secret,[n["id"] for n in self.view(mother)["family"]["nodes"]])

    def test_actual_grants_and_restraints(self):
        h=self.view(KING)
        active={x["action"]:x for x in h["authority"]["appointments"][0]["rights"]}
        self.assertEqual(active["统领西凉铁骑"]["state"],"生效")
        self.assertEqual(h["authority"]["mandate"]["peer"],"亲王")
        self.assertFalse(h["authority"]["commands"])
        self.g.act(dict(kind="restrain",right="统领西凉铁骑",enabled=True))
        h=self.view(KING)
        active={x["action"]:x for x in h["authority"]["appointments"][0]["rights"]}
        self.assertEqual(active["统领西凉铁骑"]["state"],"被节制")
        self.assertFalse(h["authority"]["mandate"]["troop_active"])
        example=h["authority"]["examples"][0]
        self.assertIn("封驳诏令",[r["action"] for r in example["rights"]])
        self.assertTrue(all(r["workflow"]=="未接入" for r in example["rights"]))

    def test_jurisdiction_is_not_a_reporting_line(self):
        h=self.view(KING)["government"]
        self.assertEqual(len(h["territories"]),13)
        l=next(r for r in h["territories"] if r["id"]=="凉州")
        self.assertEqual(l["kind"],"朝廷节制下的王府封域")
        self.assertEqual(l["head"],KING)
        self.assertGreater(len(l["counties"]),1)
        self.assertFalse(set(c["id"] for c in l["counties"]) & {r["person"] for r in h["reports"]})
        self.assertEqual({r["person"] for r in h["reports"] if r["role"]=="属官"},
                         {self.g.posts[k]["actor"] for k in self.g.provinces["凉州"]["team"]})
        self.assertEqual({len(h["superiors"]),len([r for r in h["reports"] if r["role"]=="部将"])},{1,2})

    def test_current_appointment_computes_effectiveness_and_workflow_separately(self):
        h=self.view(EMPEROR)["authority"]
        now={r["action"]:r for r in h["appointments"][0]["rights"]}
        self.assertEqual(now["批准调兵"]["workflow"],"规则已接 · 不可代办")
        self.assertTrue(next(x for x in h["commands"] if x["route"]=="官职任免")["ready"])
        self.g.characters.rows[EMPEROR]["spent"]=self.g.characters.rows[EMPEROR]["schedule"]["work"]
        h=self.view(EMPEROR)["authority"]
        self.assertTrue(all(not x["ready"] and "时间" in x["reason"] for x in h["commands"]))
        candidate=next(a for a,p in self.g.people.items() if p["kind"]=="文" and not p["post"])
        self.assertFalse(self.view(candidate)["authority"]["appointments"])
        self.assertFalse(self.view(candidate)["authority"]["commands"])

    def test_clan_branch_groups_do_not_leak_private_members(self):
        visible=next(i for i,p in self.g.people.items() if i!=EMPEROR and p["kind"]!="宗室")
        hidden=next(i for i,p in self.g.people.items() if i!=visible and p["kind"]!="宗室")
        g=self.g.genealogy
        g.branch("br","ZHOU","左房","族谱")
        g.member("visible",visible,"ZHOU",branch="br",source="宗籍登记")
        g.member("hidden",hidden,"ZHOU",branch="br",source="内府封存",public=False)
        group=next(r for r in self.view(EMPEROR)["clans"][0]["groups"] if r["branch"]=="br")
        self.assertEqual(group["members"],[visible])
        self.assertNotIn(visible,[r["id"] for r in self.view(EMPEROR)["family"]["nodes"]])

    def test_actual_adoption_edges_are_drawn_as_adoption(self):
        parent=next(i for i in self.g.people if i!=EMPEROR)
        self.g.genealogy.parent("adopt",parent,EMPEROR,source="记载",kind="收养")
        h=self.view(EMPEROR)["family"]
        self.assertEqual(h["edges"],[dict(start=parent,end=EMPEROR,kind="收养",source="记载")])
        self.assertEqual(next(n["generation"] for n in h["nodes"] if n["id"]==parent),-1)

    def test_established_graph_does_not_mutate_save_or_actions(self):
        snapshots=[self.g.state(), list(self.g.actions)]
        self.view(EMPEROR)
        self.view(KING)
        self.assertEqual(snapshots,[self.g.state(),self.g.actions])
