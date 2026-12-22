import unittest

from dynasty.demo import TARGET, script, snapshot


class ProvinceDemoTests(unittest.TestCase):
    def test_offline_data_is_current(self):
        self.assertEqual(TARGET.read_text(encoding="utf8"), script())

    def test_opening(self):
        data = snapshot()
        rows = data["states"]
        self.assertEqual(len(rows), 13)
        self.assertEqual(rows[4]["province"], "凉州")
        self.assertEqual(sum(r["population"] for r in rows), 150000000)
        self.assertEqual(sum(r["regular"] for r in rows), 900000)
        self.assertEqual(sum(r["stock"] for r in rows), 60000000)
        deficits = {r["province"]: -(r["net_kg"] // 2400000) for r in rows if r["net_kg"] < 0}
        self.assertEqual(deficits, {"凉州": 24, "雍州": 81, "幽州": 5})
