import unittest
from copy import deepcopy

from dynasty.world import Appointment, World


class LogisticsTests(unittest.TestCase):
    def setUp(self):
        self.w = World({"A": 1000, "B": 100, "C": 0},
                       {("A", "B"): 2, ("A", "C"): 1},
                       [Appointment("甲", "调粮官", frozenset({"A"})),
                        Appointment("乙", "荣衔", frozenset())])

    def test_arrivals_and_conservation(self):
        w = self.w
        w.dispatch("甲", "A", "B", 300)
        w.dispatch("甲", "A", "C", 700)
        for b, c in [(100, 0), (100, 700), (400, 700), (400, 700)]:
            self.assertEqual(w.stock, {"A": 0, "B": b, "C": c})
            self.assertEqual(sum(w.stock.values()) + w.in_transit, 1100)
            w.advance()
        self.assertEqual([(d, e) for d, e, _ in w.journal],
                         [(0, "发运"), (0, "发运"), (1, "入仓"), (2, "入仓")])

    def test_rejection_is_atomic(self):
        w = self.w
        w.dispatch("甲", "A", "B", 300)
        before = deepcopy(w)
        for n in (0, -1, 701, 1.5, True):
            with self.subTest(amount=n), self.assertRaises(ValueError):
                w.dispatch("甲", "A", "B", n)
        with self.assertRaises(ValueError):
            w.dispatch("甲", "A", "D", 1)
        with self.assertRaises(PermissionError):
            w.dispatch("乙", "A", "B", 1)
        self.assertEqual(w, before)

    def test_removal_does_not_cancel_existing_shipments(self):
        w = self.w
        w.dispatch("甲", "A", "B", 30)
        w.appointments.clear()
        with self.assertRaises(PermissionError):
            w.dispatch("甲", "A", "B", 1)
        w.advance()
        w.advance()
        self.assertEqual(w.stock["B"], 130)

    def test_invalid_scenario(self):
        for days in (0, -1, 1.5):
            with self.assertRaises(ValueError):
                World({"A": 1, "B": 0}, {("A", "B"): days}, [])
        with self.assertRaises(ValueError):
            World({"A": -1}, {}, [])
