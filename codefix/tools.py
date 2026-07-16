"""The four tools the agent can call, each sandboxed to one target repository.

Two design choices carry most of the reliability:

* ``edit_file`` is an *exact string replacement* that refuses to run unless the
  ``old`` snippet occurs exactly once. An edit therefore either lands in the one
  place it was meant to or fails loudly -- it can never silently patch the wrong
  line or half a dozen lines at once.
* every path is resolved against the target root and rejected if it escapes,
  so a model that asks to read ``../../etc/passwd`` gets an error, not the file.
"""

from __future__ import annotations

import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

DEFAULT_GLOB = "**/*.py"


class ToolError(Exception):
    """A tool could not complete its request (bad path, ambiguous edit, ...)."""


@dataclass
class TestResult:
    """Parsed outcome of a ``unittest`` run -- the agent's reward signal."""

    ran: int
    failures: int
    errors: int
    returncode: int
    output: str

    @property
    def passed(self) -> bool:
        return self.returncode == 0 and self.failures == 0 and self.errors == 0

    def summary(self) -> str:
        status = "PASS" if self.passed else "FAIL"
        return f"{status}: ran={self.ran} failures={self.failures} errors={self.errors}"


_RAN_RE = re.compile(r"^Ran (\d+) tests? in", re.MULTILINE)
_FAILURES_RE = re.compile(r"failures=(\d+)")
_ERRORS_RE = re.compile(r"errors=(\d+)")


def parse_test_output(output: str, returncode: int) -> TestResult:
    """Turn raw ``unittest`` text into counts. Works for both OK and FAILED runs."""

    ran_match = _RAN_RE.search(output)
    failures_match = _FAILURES_RE.search(output)
    errors_match = _ERRORS_RE.search(output)
    return TestResult(
        ran=int(ran_match.group(1)) if ran_match else 0,
        failures=int(failures_match.group(1)) if failures_match else 0,
        errors=int(errors_match.group(1)) if errors_match else 0,
        returncode=returncode,
        output=output,
    )


class Tools:
    """Search/read/edit/run-tests, all confined to a single repository root."""

    def __init__(self, root: str | Path) -> None:
        self.root = Path(root).resolve()
        if not self.root.is_dir():
            raise ToolError(f"target repository does not exist: {self.root}")
        # relpath -> original content, captured the first time a file is edited,
        # so the report can diff every change back to its starting point.
        self.edits: dict[str, str] = {}

    # -- helpers ---------------------------------------------------------------

    def _resolve(self, path: str) -> Path:
        candidate = (self.root / path).resolve()
        if candidate != self.root and not candidate.is_relative_to(self.root):
            raise ToolError(f"path escapes the target repository: {path!r}")
        return candidate

    def _relpath(self, path: Path) -> str:
        return path.relative_to(self.root).as_posix()

    # -- the four tools --------------------------------------------------------

    def search_code(self, pattern: str, glob: str = DEFAULT_GLOB) -> str:
        """Return ``path:line: text`` for every line matching ``pattern``."""

        try:
            regex = re.compile(pattern)
        except re.error as exc:
            raise ToolError(f"invalid regex {pattern!r}: {exc}") from exc
        matches: list[str] = []
        for file in sorted(self.root.glob(glob)):
            if not file.is_file():
                continue
            try:
                text = file.read_text(encoding="utf-8")
            except (UnicodeDecodeError, OSError):
                continue
            rel = self._relpath(file)
            for lineno, line in enumerate(text.splitlines(), start=1):
                if regex.search(line):
                    matches.append(f"{rel}:{lineno}: {line.strip()}")
        if not matches:
            return f"No matches for {pattern!r} in {glob}."
        return "\n".join(matches)

    def read_file(self, path: str, start: int | None = None, end: int | None = None) -> str:
        """Return the file with 1-based line numbers, optionally limited to a range."""

        file = self._resolve(path)
        if not file.is_file():
            raise ToolError(f"not a file: {path}")
        lines = file.read_text(encoding="utf-8").splitlines()
        first = 1 if start is None else max(1, start)
        last = len(lines) if end is None else min(len(lines), end)
        return "\n".join(f"{n:>4}\t{lines[n - 1]}" for n in range(first, last + 1))

    def edit_file(self, path: str, old: str, new: str) -> str:
        """Replace the single, exact occurrence of ``old`` with ``new``.

        Fails if ``old`` is missing or appears more than once -- the check that
        keeps edits unambiguous.
        """

        file = self._resolve(path)
        if not file.is_file():
            raise ToolError(f"not a file: {path}")
        content = file.read_text(encoding="utf-8")
        occurrences = content.count(old)
        if occurrences == 0:
            raise ToolError(f"`old` text not found in {path}")
        if occurrences > 1:
            raise ToolError(f"`old` text is not unique in {path} (found {occurrences} times)")
        rel = self._relpath(file)
        self.edits.setdefault(rel, content)
        file.write_text(content.replace(old, new, 1), encoding="utf-8")
        return f"Edited {rel} (1 replacement)."

    def run_tests(self) -> TestResult:
        """Run ``python3 -m unittest discover`` in the target repo and parse it.

        ``-B`` disables bytecode caching so an edit is always re-imported from
        source. Without it, an edit that keeps a file the same size within the
        same second can be masked by a stale ``.pyc`` and the loop would never
        see its own fix.
        """

        proc = subprocess.run(
            [sys.executable, "-B", "-m", "unittest", "discover", "-v"],
            cwd=self.root,
            capture_output=True,
            text=True,
        )
        return parse_test_output(proc.stdout + proc.stderr, proc.returncode)

    # -- dispatch --------------------------------------------------------------

    def dispatch(self, name: str, arguments: dict) -> str:
        """Run a tool by name and return a string result for the model."""

        if name == "search_code":
            return self.search_code(arguments["pattern"], arguments.get("glob", DEFAULT_GLOB))
        if name == "read_file":
            return self.read_file(arguments["path"], arguments.get("start"), arguments.get("end"))
        if name == "edit_file":
            return self.edit_file(arguments["path"], arguments["old"], arguments["new"])
        if name == "run_tests":
            result = self.run_tests()
            return f"{result.summary()}\n\n{result.output}"
        raise ToolError(f"unknown tool: {name}")


# JSON-schema tool definitions passed straight to the model.
TOOL_SCHEMAS: list[dict] = [
    {
        "name": "search_code",
        "description": (
            "Search the target repository for a regular expression across files "
            "matching a glob. Returns 'path:line: text' for each match."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "pattern": {"type": "string", "description": "Python regular expression."},
                "glob": {"type": "string", "description": "Files to search (default '**/*.py')."},
            },
            "required": ["pattern"],
        },
    },
    {
        "name": "read_file",
        "description": (
            "Read a file from the target repository with 1-based line numbers. "
            "Optionally limit output to a [start, end] line range."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Path relative to the repo root."},
                "start": {"type": "integer", "description": "First line to show (1-based)."},
                "end": {"type": "integer", "description": "Last line to show (inclusive)."},
            },
            "required": ["path"],
        },
    },
    {
        "name": "edit_file",
        "description": (
            "Replace an exact, unique snippet of text in a file. Fails if `old` is "
            "missing or appears more than once, which guarantees an unambiguous edit. "
            "Include enough surrounding context to make `old` unique."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Path relative to the repo root."},
                "old": {"type": "string", "description": "Exact text to replace (must be unique)."},
                "new": {"type": "string", "description": "Replacement text."},
            },
            "required": ["path", "old", "new"],
        },
    },
    {
        "name": "run_tests",
        "description": (
            "Run 'python3 -m unittest discover' in the target repository and report the "
            "number of tests run, failures, and errors, plus the raw output."
        ),
        "input_schema": {"type": "object", "properties": {}},
    },
]
