"""Tests for server.core.images._job_rejection_message."""
import unittest

from server.core.images import _job_rejection_message

DEFAULT = "PromptForge did not accept the job"


class TestJobRejectionMessage(unittest.TestCase):
    def test_string_error_returned_unchanged(self):
        result = _job_rejection_message({"error": "quota exceeded"})
        self.assertIsInstance(result, str)
        self.assertEqual(result, "quota exceeded")

    def test_missing_error_returns_default(self):
        result = _job_rejection_message({})
        self.assertIsInstance(result, str)
        self.assertEqual(result, DEFAULT)

    def test_none_error_returns_default(self):
        result = _job_rejection_message({"error": None})
        self.assertIsInstance(result, str)
        self.assertEqual(result, DEFAULT)

    def test_empty_or_whitespace_error_includes_default_and_payload_repr(self):
        for err in ("", "   "):
            with self.subTest(err=err):
                payload = {"error": err}
                result = _job_rejection_message(payload)
                self.assertIsInstance(result, str)
                self.assertIn(DEFAULT, result)
                self.assertIn(repr(payload), result)

    def test_int_error_returns_string(self):
        result = _job_rejection_message({"error": 500})
        self.assertIsInstance(result, str)
        self.assertEqual(result, "500")

    def test_dict_error_returns_string_containing_value(self):
        result = _job_rejection_message({"error": {"code": 42}})
        self.assertIsInstance(result, str)
        self.assertIn("42", result)


if __name__ == "__main__":
    unittest.main()
