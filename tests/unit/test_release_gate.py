"""Unit tests for release gate status aggregation."""
import unittest
from tools.release_gate import aggregate_status


class ReleaseGateUnitTests(unittest.TestCase):
    def test_all_pass_is_release_pass(self):
        self.assertEqual(aggregate_status([{"status":"PASS"}] * 5), "PASS")

    def test_fail_takes_precedence(self):
        self.assertEqual(aggregate_status([
            {"status":"PASS"}, {"status":"REVIEW_REQUIRED"}, {"status":"FAIL"}
        ]), "FAIL")

    def test_blocked_precedes_review_required(self):
        self.assertEqual(aggregate_status([
            {"status":"REVIEW_REQUIRED"}, {"status":"BLOCKED"}
        ]), "BLOCKED")

    def test_review_required_prevents_release_pass(self):
        self.assertEqual(aggregate_status([
            {"status":"PASS"}, {"status":"REVIEW_REQUIRED"}
        ]), "REVIEW_REQUIRED")

    def test_not_run_prevents_release_pass(self):
        self.assertEqual(aggregate_status([
            {"status":"PASS"}, {"status":"NOT RUN"}
        ]), "NOT RUN")


if __name__ == "__main__":
    unittest.main()
