"""Importer logging: a malformed YAML preset is logged with its path and still reported."""
import os
import tempfile
import unittest
from unittest import mock

from server.core import importer


class TestImporterMalformedYamlLogging(unittest.TestCase):
    """A YAML parse failure must be logged through the importer's logger and reported."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp_path = tmp.name

    def test_malformed_yaml_is_logged_with_path_and_reported(self):
        bad_path = os.path.join(self.tmp_path, "broken.yaml")
        with open(bad_path, "w", encoding="utf-8") as fh:
            fh.write("base: [unclosed\nname: : :\n  bad: indent\n")

        with mock.patch.object(importer, "PF_DIR", self.tmp_path):
            with self.assertLogs(importer.logger.name, level="ERROR") as cm:
                report = importer.import_all(sources=("promptforge",))

        # A record from the importer's logger must mention the malformed file's path.
        path_records = [r for r in cm.records
                        if r.name == importer.logger.name and bad_path in r.getMessage()]
        self.assertTrue(path_records, "no importer log record contains the malformed file path")

        # The report entry for the malformed file must still be produced.
        entries = [e for e in report if e.get("file") == "broken.yaml"]
        self.assertEqual(len(entries), 1, f"expected one report entry, got {report!r}")
        self.assertEqual(entries[0]["action"], "error")
        self.assertEqual(entries[0]["source"], "promptforge")


if __name__ == "__main__":
    unittest.main()
