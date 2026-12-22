import sqlite3
import unittest
from contextlib import closing

from dynasty.atlas import areas
from dynasty.military import Military
from dynasty.muster import populate
from dynasty.scenario import load

E = "天子"
W = "初代西凉王"


class MilitaryTests(unittest.TestCase):
    def setUp(self):
        self.m = Military()
        self.g = self.m.gov
        self.db = self.m.db
        self.addCleanup(self.db.close)
        self.addCleanup(self.g.db.close)
        for actor in ("玩家", "AI"):
            self.g.register(actor, grade=5)

    def test_rebuild(self):
        with closing(sqlite3.connect(":memory:")) as rebuilt:
            populate(rebuilt)
            self.db.row_factory = None
            self.assertEqual(list(rebuilt.iterdump()), list(self.db.iterdump()))
        self.assertEqual(self.db.execute("pragma integrity_check").fetchone()[0], "ok")
        self.assertEqual(self.db.execute("pragma foreign_key_check").fetchall(), [])
        with self.assertRaises(ValueError):
            Military(self.g)

    def test_area_reconciliation(self):
        districts = [r for r in areas(load()) if r["level"]=="郡"]
        for r in districts:
            row = self.m.district(r["id"])
            self.assertEqual(row["population"],r["population"])
            self.assertEqual(row["reserve"],r["population"]//100)
            self.assertEqual({p["product"]:p["annual"] for p in row["resources"]},r["annual"])
            self.assertEqual(sum(row["units"].values()), row["regular"])
        self.assertEqual(tuple(self.db.execute(
            "SELECT count(*),sum(population),sum(regular),sum(reserve) FROM province_summary"
        ).fetchone()),(13,150000000,900000,1500000))
        self.assertEqual(len(self.m.units),179)
        self.assertEqual(self.m.district("武威郡")["regular"],9000)
        self.assertEqual(self.m.provision("武威郡")["horse_candidates"],1505)

    def test_strength(self):
        for table, field, expected in [("vessel","ships",1720),("horse_stock","heads",150000),
                                       ("budget","wan_guan",7231)]:
            self.assertEqual(self.db.execute(f"SELECT sum({field}) FROM {table}").fetchone()[0],expected)
        self.assertEqual(dict(self.db.execute(
            "SELECT arm,sum(strength) FROM roster WHERE category='骑兵' GROUP BY arm")),
            {"具装重骑":20000,"轻骑兵":25000,"骑射兵":30000,"枪骑兵":25000})
        self.assertEqual(self.m.summary("殿前六直")["strength"],6000)
        self.assertEqual(self.m.summary("西凉铁骑")["banner"],{"河西军":4000,"镇羌军":4000})
        self.assertEqual(self.m.summary("玄甲铁骑"),self.m.summary("玄甲营"))

    def test_finance(self):
        self.assertEqual(self.m.salary("河西军","具装重骑",special="玄甲营"),67200)
        self.assertEqual(self.m.salary("河西军","具装重骑","伍长",special="玄甲铁骑",campaign=True),98400)
        with self.assertRaises(ValueError):
            self.m.salary("河西军","具装重骑","队正",special="玄甲营")
        n = self.m.needs()
        self.assertEqual((n["officers"],n["officer_base_wen"],n["officer_rice_shi"]),
                         (58500,9946800000,3501000))
        self.assertEqual((n["ration_kg"],n["horse_feed_kg"],n["fodder_kg"]),
                         (394200000,109500000,383250000))

    def test_dual_register(self):
        m = self.m
        order = m.dispatch(W,"西凉铁骑","武威郡")
        for key in ("河西军","镇羌军"):
            self.assertEqual(m.summary(key)["free"],16000)
            with self.assertRaises(ValueError):
                m.dispatch(W,key,"武威郡")
        second = m.dispatch(W,"河西军","金城郡",remaining=True)
        self.assertEqual(m.summary("河西军")["free"],0)
        m.close_order(W, order)
        self.assertEqual(m.summary("河西军")["free"],4000)
        self.assertEqual(m.summary("镇羌军")["free"],20000)
        m.close_order(E,second)
        self.assertEqual(m.summary("河西军")["free"],20000)

    def test_guard(self):
        self.g.appoint(E,"AI","殿前都指挥使")
        self.m.dispatch("AI","御龙直","京兆郡")
        self.assertEqual(self.m.summary("左羽林卫")["free"],5500)
        with self.assertRaises(ValueError):
            self.m.dispatch(E,"殿前六直","京兆郡")
        self.assertEqual(self.m.summary("殿前六直")["free"],5000)

    def test_central_chain(self):
        m, g = self.m,self.g
        g.appoint(E,"玩家","上郡太守","雍州/1")
        g.appoint(E,"AI","兵部尚书")
        for actor in ("玩家","AI"):
            with self.assertRaises(PermissionError):
                m.dispatch(actor,"天策军","天水郡")
            tid = g.appoint(E,actor,"军都指挥使","军/天策军")
            self.assertEqual(m.command_posts(actor,"天策军"),["行伍/军都指挥使"])
            with self.assertRaises(PermissionError):
                m.dispatch(actor,"天策军","天水郡")
            decree = m.authorize(E,actor,"天策军","京兆郡",10)
            with self.assertRaises(PermissionError):
                m.dispatch(actor,"天策军","武威郡",decree=decree)
            order = m.dispatch(actor,"天策军","京兆郡",decree=decree)
            m.close_order(actor,order)
            with self.assertRaises(PermissionError):
                m.dispatch(actor,"天策军","京兆郡",decree=decree)
            fresh = m.authorize(E,actor,"天策军","京兆郡",10)
            g.dismiss(E,tid)
            with self.assertRaises(PermissionError):
                m.dispatch(actor,"天策军","京兆郡",decree=fresh)

    def test_frontier(self):
        m, g = self.m,self.g
        g.appoint(W,"AI","军都指挥使","军/河西军")
        with self.assertRaises(PermissionError):
            g.appoint(W,"AI","军都指挥使","军/天策军")
        with self.assertRaises(PermissionError):
            m.dispatch(W,"西凉铁骑","天水郡")
        d = m.authorize(E,W,"西凉铁骑","天水郡",2)
        g.advance_to(2)
        with self.assertRaises(PermissionError):
            m.dispatch(W,"西凉铁骑","天水郡",decree=d)
        g.restrain(E,"统领西凉铁骑")
        g.inherit(W,"玩家")
        with self.assertRaises(PermissionError):
            m.dispatch("玩家","河西军","武威郡")
        self.assertEqual(m.summary("河西军")["free"],20000)
        g.restrain(E,"统领西凉铁骑",False)
        with self.assertRaises(PermissionError):
            m.dispatch(W,"西凉铁骑","武威郡")
        d = m.authorize(E,"玩家","西凉铁骑","天水郡",5)
        m.dispatch("玩家","西凉铁骑","天水郡",decree=d)

    def test_preview_is_advisory(self):
        m = self.m
        self.g.appoint(E, "AI", "枢密使")
        edict = m.authorize(E, "AI", "神策军", "颍川郡", 5)
        before = self.db.total_changes
        self.assertTrue(m.preview("AI","神策军","颍川郡",decree=edict)["allowed"])
        self.assertFalse(m.preview("玩家","神策军","颍川郡",decree=edict)["allowed"])
        self.assertFalse(m.preview("AI","神策军","颍川郡")["allowed"])
        self.assertEqual(self.db.total_changes,before)
        order = m.dispatch(E,"神策军","颍川郡")
        with self.assertRaises(ValueError):
            m.dispatch("AI","神策军","颍川郡",decree=edict)
        m.close_order(E,order)
        m.dispatch("AI","神策军","颍川郡",decree=edict)

    def test_local_garrison(self):
        self.g.appoint(E, "玩家", "郡都尉", "雍州/1")
        self.assertTrue(self.m.preview("玩家","天水郡兵","天水郡")["allowed"])
        self.assertFalse(self.m.preview("玩家","天水郡兵","陇西郡")["allowed"])
        self.assertFalse(self.m.preview("玩家","天策军","天水郡")["allowed"])
        self.assertFalse(self.m.preview("玩家","陇西郡兵","陇西郡")["allowed"])

    def test_reserve(self):
        m = self.m
        with self.assertRaises(PermissionError):
            m.mobilize(W,"天水郡",100,ready=100)
        key=m.mobilize(W,"武威郡",300,ready=400)
        for n, cap in [(101,400),(8501,9999),(-1,10),(True,10)]:
            with self.assertRaises(ValueError):
                m.mobilize(W,"武威郡",n,ready=cap)
        row=m.district("武威郡")
        self.assertEqual((row["called"],row["reserve_left"],row["non_serving"]),(300,8500,870700))
        m.demobilize(W,key)
        with self.assertRaises(ValueError):
            m.demobilize(W,key)
        self.assertEqual(m.district("武威郡")["non_serving"],871000)
