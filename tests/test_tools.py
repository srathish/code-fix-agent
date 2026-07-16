"""Tests for the four tools and the test-output parser -- stdlib unittest only."""

import shutil
import tempfile
import unittest
from pathlib import Path

from codefix.tools import Tools, ToolError, parse_test_output


class ToolsTestCase(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        # "return 1" appears twice on purpose, to exercise the uniqueness guard.
        (self.dir / "sample.py").write_text(
            "def f():\n    return 1\n\n\ndef g():\n    return 1\n", encoding="utf-8"
        )
        self.tools = Tools(self.dir)

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_edit_rejects_non_unique_old(self):
        with self.assertRaises(ToolError):
            self.tools.edit_file("sample.py", "return 1", "return 2")

    def test_edit_rejects_missing_old(self):
        with self.assertRaises(ToolError):
            self.tools.edit_file("sample.py", "return 99", "return 2")

    def test_edit_applies_unique_replacement(self):
        self.tools.edit_file("sample.py", "def f():\n    return 1", "def f():\n    return 42")
        text = (self.dir / "sample.py").read_text(encoding="utf-8")
        self.assertIn("return 42", text)
        self.assertEqual(text.count("return 1"), 1)  # g() is untouched
        self.assertIn("sample.py", self.tools.edits)

    def test_path_traversal_is_rejected(self):
        with self.assertRaises(ToolError):
            self.tools.read_file("../outside.txt")

    def test_absolute_path_escape_is_rejected(self):
        with self.assertRaises(ToolError):
            self.tools.read_file("/etc/hosts")

    def test_search_reports_file_and_line(self):
        out = self.tools.search_code(r"def g", "**/*.py")
        self.assertIn("sample.py:5:", out)

    def test_search_invalid_regex_raises(self):
        with self.assertRaises(ToolError):
            self.tools.search_code("(", "**/*.py")

    def test_read_file_is_numbered_and_ranged(self):
        self.assertEqual(self.tools.read_file("sample.py", start=1, end=1), "   1\tdef f():")

    def test_dispatch_unknown_tool_raises(self):
        with self.assertRaises(ToolError):
            self.tools.dispatch("nope", {})


class ParseTestOutputTestCase(unittest.TestCase):
    def test_parses_a_passing_run(self):
        text = "....\n----\nRan 4 tests in 0.001s\n\nOK\n"
        result = parse_test_output(text, 0)
        self.assertTrue(result.passed)
        self.assertEqual((result.ran, result.failures, result.errors), (4, 0, 0))

    def test_parses_a_failing_run(self):
        text = "FE\n----\nRan 2 tests in 0.002s\n\nFAILED (failures=1, errors=1)\n"
        result = parse_test_output(text, 1)
        self.assertFalse(result.passed)
        self.assertEqual((result.ran, result.failures, result.errors), (2, 1, 1))


if __name__ == "__main__":
    unittest.main()
