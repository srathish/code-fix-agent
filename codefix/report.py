"""The final report: iterations used, files touched, a unified diff, and the
before/after test counts. The diff is reconstructed from the originals that
``Tools`` captured on the first edit of each file.
"""

from __future__ import annotations

import difflib

from .agent import AgentResult
from .tools import Tools


def build_diff(tools: Tools) -> str:
    """Unified diff of every file the agent changed, oldest content vs. current."""

    chunks: list[str] = []
    for rel in sorted(tools.edits):
        original = tools.edits[rel]
        current = (tools.root / rel).read_text(encoding="utf-8")
        diff = difflib.unified_diff(
            original.splitlines(keepends=True),
            current.splitlines(keepends=True),
            fromfile=f"a/{rel}",
            tofile=f"b/{rel}",
        )
        chunk = "".join(diff)
        if chunk:
            chunks.append(chunk)
    return "\n".join(chunks)


def _outcome(result: AgentResult) -> str:
    if result.fixed:
        return "RED -> GREEN"
    if result.before.passed:
        return "already green"
    return "still failing"


def render_report(result: AgentResult, tools: Tools) -> str:
    lines = [
        "=" * 60,
        "code-fix-agent report",
        "=" * 60,
        f"iterations used : {result.iterations}",
        f"files touched   : {', '.join(result.files_touched) or '(none)'}",
        f"tests before    : {result.before.summary()}",
        f"tests after     : {result.after.summary()}",
        f"outcome         : {_outcome(result)}",
    ]
    diff = build_diff(tools)
    if diff:
        lines += ["", "unified diff of changes:", "-" * 60, diff.rstrip("\n")]
    return "\n".join(lines)
