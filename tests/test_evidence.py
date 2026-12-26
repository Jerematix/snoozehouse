"""Cross-check the earlier experiments used in the film against their raw reports."""
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"


def read(path):
    return json.loads(path.read_text())


class EvidenceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.movie = read(ROOT / "film/data.json")

    def test_scale_and_keeper(self):
        run = read(RESULTS / "chaos-after-fixes.json")
        # A sample during leader loss has only host stats, no pool observations.
        observations = [[round(sample["at"], 1), len(pool["machines"]), pool["asked_for"]]
                        for sample in run["samples"] for pool in [sample["pool"]]
                        if "machines" in pool]
        self.assertEqual(observations, self.movie["scale"])
        self.assertEqual([round(s, 3) for s in run["opened_in_turn_s"]], self.movie["woken"])
        self.assertEqual((2, 4), (observations[0][1], max(row[1] for row in observations)))
        journal = (RESULTS / "operations.log").read_text().splitlines()
        keeper = (RESULTS / "proof/keeper.log").read_text().splitlines()
        self.assertEqual([line.replace(" c0 ", " ", 1) for line in journal
                          if line[9:11] == "c0" and "17:42:17" <= line[:8] <= "17:43:20"], keeper)
        self.assertEqual((len(run["asked"]), sum(n for k, n in run["errors"].items()
                                                if k.startswith("query:"))), (5071, 1))
        self.assertEqual([run[k] for k in ("lost", "doubled", "torn")], [0, 0, 0])

    def test_gate_failover(self):
        events = read(RESULTS / "demo-power.json")
        replies = [[e["t"], e["rows"]] for e in events if e["kind"] == "in"]
        self.assertEqual(replies, self.movie["power"])
        self.assertEqual([e["t"] for e in events if e["kind"] == "no answer"], self.movie["silent"])
        gap = max(b[0] - a[0] for a, b in zip(replies, replies[1:]))
        self.assertEqual(round(gap, 1), 23.6)
        check = events[-1]
        self.assertEqual(check, self.movie["check"])
        self.assertEqual(check["after"] - check["before"], check["sent"])
        self.assertEqual(check["sent"], replies[-1][1])
        self.assertEqual([n for _, n in replies], list(range(500, 193501, 500)))
        self.assertEqual(check["groups"], "387\t500\t500")

    def test_restore_and_customer_queries(self):
        self.assertEqual(read(RESULTS / "demo-ask.json"), self.movie["ask"])
        restore = read(RESULTS / "demo-restore.json")
        self.assertEqual(restore, self.movie["restore"])
        before = restore[0][1].split("before: ")[1].split()
        after = restore[-1][1].split("after:")[1].split("|")[0].split()
        self.assertEqual(len(before), 2)  # row count and checksum
        self.assertEqual(before, after)
        self.assertIn("disks of it left: []", [text for _, text in restore])
