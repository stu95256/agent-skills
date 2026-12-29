import unittest

from scripts.review_eval import CASES, compare, score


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

    def test_profile_comparison_requires_measured_values_and_second_seat_attribution(self):
        for row in self.rows.values():
            row["elapsed_seconds"] = 3.25
        self.rows["a"].update(hit=True, second_only=True)
        self.rows["d"]["incomplete"] = True
        report = compare(self.rows, self.rows, self.rows)
        self.assertEqual(1, report["deep"]["second_only_known_hits"])
        self.assertEqual(1, report["deep"]["false_negatives"])
        self.assertEqual(0.25, report["quick"]["incomplete_rate"])
        self.assertEqual(13, report["light"]["elapsed_seconds"])
        self.assertIsNone(report["light"]["ai_credits"])
        self.rows["a"].pop("second_only")
        self.assertIsNone(compare(self.rows, self.rows, self.rows)["deep"]["second_only_known_hits"])
        self.rows["b"]["second_only"] = True
        with self.assertRaises(ValueError):
            compare(self.rows, self.rows, self.rows)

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
