import unittest

from scripts.review_eval import CASES, score


class ReviewEvalTests(unittest.TestCase):
    def setUp(self):
        self.rows = {k: dict(hit=False, false_positives=0, incomplete=False,
                             specialists=[specialist], tokens=100)
                     for k, (_, _, specialist, _) in CASES.items()}

    def test_false_alarms_misses_and_incomplete_are_separate(self):
        self.rows["a"]["hit"] = True
        self.rows["b"].update(false_positives=1, specialists=[])
        self.rows["d"]["incomplete"] = True
        self.assertEqual(score(self.rows), {
            "recall": 0.5, "precision": 0.5, "incomplete": 1, "clean_cases_with_false_alarm": 1,
            "specialist_exact_match": 0.75, "total_tokens": 400, "tokens_per_known_hit": 400
        })

    def test_unknown_usage_and_silence_cannot_inflate_metrics(self):
        self.rows["c"].pop("tokens")
        report = score(self.rows)
        self.assertIsNone(report["precision"])
        self.assertIsNone(report["total_tokens"])
        self.assertIsNone(report["tokens_per_known_hit"])
        self.assertEqual(0, report["recall"])
        self.rows["b"]["hit"] = True
        with self.assertRaises(ValueError):
            score(self.rows)
        del self.rows["b"]
        with self.assertRaises(ValueError):
            score(self.rows)
