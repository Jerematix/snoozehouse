"""Offline checks for the bounded experiment, its price estimate and the film."""
import json
from pathlib import Path
import re
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

BASE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(BASE / "src"), str(BASE / "film" / "tools")]
import bucket_cost as cost
import scale
import scale_data


class ScaleTest(unittest.TestCase):
    def test_seed_ranges(self):
        self.assertEqual(len(scale.PLAN), 1000)
        self.assertEqual(sum(scale.PLAN.values()), 5_050_000_000)
        self.assertEqual(sum(scale.PLAN[k] for k in scale.PILOT), 132_000_000)
        for name, count in scale.PLAN.items():
            pos = 0
            for sql in scale.seed(name):
                offset, n = map(int, re.search(r"numbers_mt\((\d+),(\d+)\)", sql).groups())
                self.assertEqual(pos, offset)
                self.assertTrue(0 < n <= 40_000_000)
                pos += n
            self.assertEqual(pos, count)

    def test_pause_resume_deadline(self):
        with tempfile.TemporaryDirectory() as work, patch.object(scale, "ROOT", Path(work)):
            calls = []
            def run():
                return scale.batch(["a","b"], calls.append, 1, "sent", time.monotonic()+2)
            stop = Path(work) / "STOP"
            stop.touch()
            with self.assertRaises(RuntimeError):
                run()
            stop.unlink()
            with self.assertRaises(TimeoutError):
                scale.batch(["a"], calls.append, 1, "sent", time.monotonic()-1)
            run()
            run()
            self.assertEqual(calls, ["a", "b"])

    def test_zero_or_wrong_marker_fails(self):
        for bad in ["1500001\t1\t101", "1500001\t0\t100", "1500002\t2\t100", "1500000\t1\t100"]:
            with patch.object(scale, "query", return_value={"answer": bad}):
                with self.assertRaises(RuntimeError):
                    scale.verify("s0100")

    def test_price(self):
        data = {
            cost.METRICS[0]: {"pool": {"BidiWriteObject.Open": 1000, "BidiReadObject.Open": 2000,
                                       "BidiWriteObject": 3000, "BidiReadObject": 4000, "DeleteObject": 42},
                              "customers": {"WriteObject": 1000, "ReadObject": 1000}},
            cost.METRICS[1]: {"pool": {"BidiWriteObject": 2 << 30}, "customers": {"WriteObject": 8 << 30}},
            cost.METRICS[2]: {"pool": {"BidiReadObject": 1 << 30}},
        }
        prices = cost.estimate(data)
        self.assertEqual(prices["pool"]["counts"], {"A":1000,"B":2000,"C":3000,"D":4000,"free":42})
        self.assertAlmostEqual(prices["pool"]["ops_USD"], .003485, delta=.000006)
        self.assertEqual(prices["pool"]["transfer_USD"], .007)
        self.assertEqual(prices["customers"]["ops_USD"], .0054)
        self.assertEqual(prices["customers"]["transfer_USD"], 0)

class FilmTest(unittest.TestCase):
    def setUp(self):
        self.data = {name: json.loads((scale_data.RUN / (name+".json")).read_text())
                     for name in ("loaded", "sent", "verified", "ingest", "scan", "fork")}

    def test_published_measurements(self):
        movie = json.loads((scale_data.FILM / "scale.json").read_text())
        self.assertEqual(scale_data.validate(self.data), movie)
        self.assertEqual(sorted(movie["checked"]), list(range(1000)))
        self.assertEqual(sorted(movie["sent"]), list(range(1000)))

    def test_missing_database(self):
        del self.data["verified"]["s0999"]
        with self.assertRaisesRegex(ValueError, "incomplete"):
            scale_data.validate(self.data)

    def test_fork_leak(self):
        self.data["fork"]["fresh_view"]["private_rows"] = 1
        with self.assertRaisesRegex(ValueError, "fresh_view"):
            scale_data.validate(self.data)

    def test_engines_opened(self):
        self.data["ingest"]["opened"] = 1
        with self.assertRaisesRegex(ValueError, "activity"):
            scale_data.validate(self.data)

    def test_warm_first_run(self):
        self.data["scan"]["runs"][0]["warm"] = True
        with self.assertRaisesRegex(ValueError, "cold query"):
            scale_data.validate(self.data)
