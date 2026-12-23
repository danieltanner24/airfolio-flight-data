from datetime import date
import json
import unittest
from fleets import update, ROOT


def observation(i, code="AAA", tail="N40099", model="B738"):
    return f"{code}123,{i},KORD,KBNA,{tail},{model}"


class FleetTests(unittest.TestCase):
    def setUp(self):
        self.tails = [f"N2000{i}" for i in range(10)]
        self.snapshot = {"start": "2026-07-01", "end": "2026-12-20", "fleets": [
            {"name": "A", "codes": ["AA", "AAA"], "models": {"B738": self.tails}},
            {"name": "B", "codes": ["BBB"], "models": {"A320": ["G-ABCD"]}}]}

    def run_days(self, days):
        result = update(self.snapshot, days, date(2026, 12, 21))
        return [set(t for group in f["models"].values() for t in group) for f in result["fleets"]]

    def test_new_and_duplicate(self):
        a, _ = self.run_days([(0, [observation(0)] * 4), (1, [observation(1)])])
        self.assertNotIn("N40099", a)
        a, _ = self.run_days([(0, [observation(0), observation(2)]), (1, [observation(1)])])
        self.assertIn("N40099", a)

    def test_no_unreliable_additions(self):
        for args in [{"model": "XXXX"}, {"code": "ZZZ"}, {"tail": "UNKNOWN"}]:
            a, _ = self.run_days([(i, [observation(i, **args)]) for i in range(6)])
            self.assertEqual(a, set(self.tails))
        a, _ = self.run_days([(i, [observation(i, model="A321" if i else "B738")]) for i in range(6)])
        self.assertEqual(a, set(self.tails))

    def test_gaps_and_aging(self):
        def days(n, count):
            return [(i, [observation(i, tail=t) for t in self.tails[:count]]) for i in range(n)]
        self.assertEqual(self.run_days(days(54, 9))[0], set(self.tails))
        self.assertEqual(self.run_days(days(60, 7))[0], set(self.tails))
        self.assertEqual(self.run_days(days(60, 9))[0], set(self.tails[:9]))
        self.assertIn("G-ABCD", self.run_days(days(60, 9))[1])
        with self.assertRaises(ValueError):
            self.run_days([(7, [observation(0)])])

    def test_transfer_requires_sustained_evidence(self):
        tail = self.tails[0]
        days = [(i, [observation(i, "BBB", tail)]) for i in range(8)]
        self.assertIn(tail, self.run_days(days[:4])[0])
        a, b = self.run_days(days)
        self.assertNotIn(tail, a)
        self.assertIn(tail, b)
        days[0][1].append(observation(20, "AAA", tail))
        self.assertIn(tail, self.run_days(days)[0])

    def test_published_directory(self):
        data = json.loads((ROOT / "fleets.json").read_bytes())
        self.assertGreaterEqual(len(data["fleets"]), 750)
        tails = []
        for row in data["fleets"]:
            self.assertRegex(row["country"], "^[A-Z]{2}$")
            for group in row["models"].values():
                tails.extend(t.replace("-", "") for t in group)
        self.assertEqual(len(tails), len(set(tails)))
        self.assertGreaterEqual(len(tails), 24000)
