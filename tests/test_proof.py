"""Offline regression tests for the cluster recording and both films."""
import copy
import json
import unittest

from demo.replay import BASE, RESULTS, read, validate


class RecordingTest(unittest.TestCase):
    def setUp(self):
        self.events = read(RESULTS / "cluster.ndjson")

    def test_exact_film_input(self):
        movie = json.loads((BASE / "film/trace.json").read_text())
        self.assertEqual(self.events, movie["events"])
        self.assertEqual((RESULTS / "keeper.log").read_text().splitlines(), movie["keeper"])
        self.assertEqual(6, len(movie["keeper"]))

    def test_requires_full_cycle(self):
        for index in range(len(self.events)):
            with self.subTest(index=index), self.assertRaises(ValueError):
                validate(self.events[:index] + self.events[index+1:])

    def test_rejects_mismatches(self):
        events = self.events
        for index, key, wrong in [
            (5, "attached", 1), (5, "epoch", -1), (6, "ms", 0), (7, "warm", True),
            (8, "phase", "stopped"), (9, "ms", events[7]["ms"] + 100),
            (9, "disk", events[1]["version"]), (10, "sql", "SELECT 1"),
            (11, "tsv", "1500001\t1\t0"), (11, "rows_fetched", 0),
            (12, "machine", events[8]["machine"]), (12, "disk", events[8]["disk"]),
            (12, "on", "other"), (13, "version", events[8]["disk"]), (13, "marker", 123),
        ]:
            with self.subTest(index=index, key=key), self.assertRaises(ValueError):
                mutated = copy.deepcopy(events)
                mutated[index][key] = wrong
                validate(mutated)

    def test_tagged_text_stays_out_of_narration(self):
        voice = BASE / "film/voice"
        script = json.loads((voice / "lines.json").read_text())
        timing = json.loads((voice / "en/timings.json").read_text())
        self.assertEqual(set(timing), {scene["id"] for scene in script})
        for scene in script:
            with self.subTest(id=scene["id"]):
                words = timing[scene["id"]]["words"]
                self.assertEqual(scene["text"]["en"].split(), [word[0] for word in words])
                self.assertTrue(scene["style"])
                self.assertNotIn("<", scene["say"])
                self.assertTrue((voice / "en" / (scene["id"]+".wav")).is_file())
