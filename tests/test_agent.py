"""Tests for the fixing loop: green stop condition and the iteration cap."""

import shutil
import tempfile
import textwrap
import unittest
from pathlib import Path

from codefix.agent import Agent
from codefix.llm import MockClient, ToolCall
from codefix.tools import Tools


def write_fixture(root: Path, *, buggy: bool) -> None:
    """A one-file fixture whose single test passes only when ``double`` doubles."""

    factor = "1" if buggy else "2"
    (root / "mymath.py").write_text(
        f"def double(n):\n    return n * {factor}\n", encoding="utf-8"
    )
    tests_dir = root / "tests"
    tests_dir.mkdir()
    (tests_dir / "__init__.py").write_text("", encoding="utf-8")
    (tests_dir / "test_mymath.py").write_text(
        textwrap.dedent(
            """
            import unittest
            from mymath import double

            class DoubleTests(unittest.TestCase):
                def test_double(self):
                    self.assertEqual(double(2), 4)
            """
        ).lstrip(),
        encoding="utf-8",
    )


def fix_script() -> list[list[ToolCall]]:
    return [
        [
            ToolCall(
                id="edit-1",
                name="edit_file",
                arguments={"path": "mymath.py", "old": "return n * 1", "new": "return n * 2"},
            )
        ]
    ]


class AgentLoopTestCase(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_stops_as_soon_as_green(self):
        write_fixture(self.dir, buggy=True)
        result = Agent(Tools(self.dir), MockClient(fix_script()), max_iterations=5).run()
        self.assertTrue(result.fixed)
        self.assertFalse(result.before.passed)
        self.assertTrue(result.after.passed)
        self.assertEqual(result.iterations, 1)
        self.assertEqual(result.files_touched, ["mymath.py"])

    def test_already_green_does_no_work(self):
        write_fixture(self.dir, buggy=False)
        result = Agent(Tools(self.dir), MockClient([]), max_iterations=5).run()
        self.assertTrue(result.before.passed)
        self.assertEqual(result.iterations, 0)
        self.assertEqual(result.files_touched, [])

    def test_iteration_cap_is_enforced(self):
        write_fixture(self.dir, buggy=True)
        # A client that only ever reads -- never fixes anything -- so the loop
        # keeps going until the cap stops it.
        noop = [
            [ToolCall(id=f"r{i}", name="read_file", arguments={"path": "mymath.py"})]
            for i in range(10)
        ]
        result = Agent(Tools(self.dir), MockClient(noop), max_iterations=3).run()
        self.assertFalse(result.after.passed)
        self.assertEqual(result.iterations, 3)

    def test_empty_turn_breaks_the_loop(self):
        write_fixture(self.dir, buggy=True)
        result = Agent(Tools(self.dir), MockClient([[]]), max_iterations=5).run()
        self.assertFalse(result.after.passed)
        self.assertEqual(result.iterations, 1)


if __name__ == "__main__":
    unittest.main()
