"""县乡保留任官辖区，经济与军籍只建立郡级节点。"""

import unittest
from collections import Counter

from dynasty.economy import Economy
from dynasty.scenario import districts, load


class SimulationScopeTests(unittest.TestCase):
    def setUp(self):
        self.e = Economy()
        for db in (self.e.gov.db, self.e.m.db, self.e.db):
            self.addCleanup(db.close)

    def test_commandery_nodes(self):
        regions = list(districts(load()))
        self.assertEqual(
            Counter(r.level for r in regions), {"州": 13, "郡": 143, "县": 1430, "乡": 14300}
        )
        population = {r.key: r.population for r in regions if r.level == "郡"}
        children = Counter()
        for r in regions:
            if r.level in ("县", "乡"):
                children[r.parent] += r.population
        for r in regions:
            if r.level in ("郡", "县"):
                self.assertEqual(children[r.key], r.population)
        for db, table in ((self.e.db, "district"), (self.e.m.db, "area")):
            self.assertEqual(dict(db.execute(f"SELECT id,population FROM {table}")), population)
        for table in ("market", "assessment", "resource", "land", "cohort"):
            areas = {row[0] for row in self.e.db.execute(f"SELECT DISTINCT area FROM {table}")}
            self.assertEqual(areas, set(population), table)
        self.assertEqual(
            {r[0] for r in self.e.m.db.execute("SELECT DISTINCT area FROM battalion")}, set(population)
        )

    def test_local_posts_do_not_grant_commandery_rights(self):
        g = self.e.gov
        for title, scope, action in (
            ("中县县令", "豫州/1/1", "征收县税"),
            ("县尉", "豫州/1/1", "县级治安"),
            ("乡长", "豫州/1/1/1", "组织赋役"),
        ):
            g.register(title)
            g.appoint("天子", title, title, scope)
            self.assertTrue(g.can(title, action, scope))
            self.assertFalse(g.can(title, action, "豫州/1"))
            self.assertFalse(g.can(title, action, "豫州/1/2"))
            with self.assertRaises(KeyError):
                self.e.quote(scope, "麦")
            with self.assertRaises(PermissionError):
                self.e.collect(title, title, "豫州/1", "田赋", "夏")
            with self.assertRaises(PermissionError):
                self.e.release(title, title, "豫州/1", 1)
        self.assertEqual(self.e.db.execute("SELECT count(*) FROM journal").fetchone()[0], 0)
