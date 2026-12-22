import unittest
from collections import Counter
from pathlib import Path

from dynasty.atlas import UNITS, areas, lookup, producers
from dynasty.gazetteer import render
from dynasty.scenario import load, districts, validate


class AtlasTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = load()

    def test_identity(self):
        rows = list(areas(self.data))
        self.assertEqual(len(rows), 156)
        self.assertEqual(len({r["name"] for r in rows}), 156)
        self.assertEqual(lookup(self.data, "直隶/1"), lookup(self.data, "京兆郡"))
        for d in districts(self.data):
            if d.level == "郡":
                self.assertEqual(lookup(self.data, d.key)["name"], d.name)
        with self.assertRaises(KeyError):
            lookup(self.data, "西羌")

    def test_totals(self):
        rows = list(areas(self.data))
        for p in (r for r in rows if r["level"] == "州"):
            total = Counter()
            for child in rows:
                if child["level"] == "郡" and child["province"] == p["name"]:
                    total.update(child["annual"])
            self.assertEqual(total, p["annual"])
        self.assertEqual({k for r in rows for k in r["annual"]}, set(UNITS))
        self.assertEqual(sum(d.population for d in districts(self.data) if d.house), 5378000)

    def test_product(self):
        supply = producers(self.data, "马", "凉州")
        self.assertEqual(supply[0]["name"], "祁连郡")
        self.assertTrue(all(r["province"] == "凉州" for r in supply))
        self.assertEqual(sum(r["annual"]["马"] for r in supply),
                         lookup(self.data, "凉州")["annual"]["马"])
        self.assertEqual(producers(self.data, "井盐", level="州")[0]["name"], "益州")
        with self.assertRaises(KeyError):
            producers(self.data, "不存在")

    def test_invalid_records(self):
        for field, bad in (("name", "扶风郡"), ("population", 1), ("geography", ""),
                           ("annual", {"稻": 0, "麦": 1, "马": 2})):
            data = load()
            data["commandery_data"]["直隶/1"][field] = bad
            with self.assertRaises(ValueError):
                validate(data)

    def test_reference_matches_data(self):
        path = Path(__file__).resolve().parents[1] / "docs/world/gazetteer.md"
        self.assertEqual(path.read_text(encoding="utf-8"), render(self.data))
