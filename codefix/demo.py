"""The recorded mock session that fixes the bundled ``buggy_calculator`` fixture.

The agent runs the real test suite between turns, so this script only supplies
the tool calls a competent model would make: look around first, then apply the
two edits that turn the suite green. Because ``edit_file`` demands an exact,
unique ``old`` snippet, the recorded edits double as a check that the fixture
still contains exactly the bugs they target.
"""

from __future__ import annotations

from .llm import MockClient, ToolCall


def build_demo_client() -> MockClient:
    script = [
        # Turn 1: investigate the two suspect files.
        [
            ToolCall(
                id="call-search",
                name="search_code",
                arguments={"pattern": r"return a //|range\(", "glob": "**/*.py"},
            ),
            ToolCall(id="call-read-calc", name="read_file", arguments={"path": "calculator.py"}),
            ToolCall(id="call-read-stats", name="read_file", arguments={"path": "stats.py"}),
        ],
        # Turn 2: fix the integer-division bug and the off-by-one bug.
        [
            ToolCall(
                id="call-edit-divide",
                name="edit_file",
                arguments={
                    "path": "calculator.py",
                    "old": "    return a // b",
                    "new": "    return a / b",
                },
            ),
            ToolCall(
                id="call-edit-maximum",
                name="edit_file",
                arguments={
                    "path": "stats.py",
                    "old": "    for index in range(1, len(numbers) - 1):",
                    "new": "    for index in range(1, len(numbers)):",
                },
            ),
        ],
    ]
    return MockClient(script)
