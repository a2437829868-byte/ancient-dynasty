import unittest
from collections import Counter

from dynasty.scenario import controls_frontier, districts, load, validate


class EmpireTests(unittest.TestCase):
    def setUp(self):
        self.data = load()

    def test_empire(self):
        d = self.data
        self.assertEqual((d["name"], d["capital"], d["imperial_surname"]),
                         ("中华帝国", "长安", "周"))
        self.assertTrue(d["exams"])
        self.assertEqual(len(d["grades"]), 18)
        self.assertEqual(len(d["peerages"]), 5)

    def test_rollup(self):
        areas = list(districts(self.data))
        self.assertEqual(Counter(d.level for d in areas),
                         {"州": 13, "郡": 143, "县": 1430, "乡": 14300})
        counts = Counter()
        for d in areas:
            counts[d.parent] += d.population
        self.assertEqual(counts[None], 150_000_000)
        for d in areas:
            if d.level != "乡":
                self.assertEqual(counts[d.key], d.population)

    def test_fiefs(self):
        areas = [d for d in districts(self.data) if d.house]
        self.assertEqual(Counter(d.level for d in areas), {"郡": 3, "县": 12})
        self.assertEqual(sum(d.house == "军功世家" for d in areas), 12)
        self.data["fiefs"][3]["id"] = "豫州/3/1"
        with self.assertRaises(ValueError):
            validate(self.data)

    def test_liang(self):
        self.assertTrue(controls_frontier(self.data, "凉州", "西凉王"))
        self.assertFalse(controls_frontier(self.data, "凉州", "太守"))
        self.assertEqual(self.data["frontier"]["threat"], "西羌")
        self.assertNotIn("西羌", [p["name"] for p in self.data["provinces"]])
        self.data["frontier"]["strength"] += 1
        with self.assertRaises(ValueError):
            validate(self.data)

    def test_population_mismatch(self):
        self.data["provinces"][0]["population"] += 1
        with self.assertRaises(ValueError):
            validate(self.data)
