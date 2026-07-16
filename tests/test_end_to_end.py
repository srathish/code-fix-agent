"""End-to-end: the mock demo takes the bundled fixture from red to green.

The bundled fixture in the repo stays buggy; every run here operates on a fresh
temp copy, so the committed example is never modified.
"""

import shutil
import tempfile
import unittest
from pathlib import Path

from codefix.agent import Agent
from codefix.demo import build_demo_client
from codefix.report import render_report
from codefix.tools import Tools

FIXTURE = Path(__file__).resolve().parents[1] / "examples" / "buggy_calculator"


class EndToEndMockTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.target = self.tmp / "buggy_calculator"
        shutil.copytree(FIXTURE, self.target)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_fixture_starts_red_with_two_failures(self):
        before = Tools(self.target).run_tests()
        self.assertFalse(before.passed)
        self.assertEqual(before.failures, 2)

    def test_mock_demo_goes_red_to_green(self):
        tools = Tools(self.target)
        result = Agent(tools, build_demo_client(), max_iterations=5).run()
        self.assertFalse(result.before.passed)
        self.assertTrue(result.after.passed)
        self.assertTrue(result.fixed)
        self.assertEqual(result.files_touched, ["calculator.py", "stats.py"])
        report = render_report(result, tools)
        self.assertIn("RED -> GREEN", report)
        self.assertIn("calculator.py", report)

    def test_committed_fixture_is_left_untouched(self):
        # Read-only confirmation that the fixture shipped in the repo is still red.
        self.assertFalse(Tools(FIXTURE).run_tests().passed)


if __name__ == "__main__":
    unittest.main()
