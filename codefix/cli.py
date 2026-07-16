"""Command-line entry point.

    python -m codefix fix examples/buggy_calculator --mock   # offline, no key
    python -m codefix fix path/to/repo                        # live model
"""

from __future__ import annotations

import argparse
import sys

from .agent import Agent
from .demo import build_demo_client
from .llm import AnthropicClient, MissingAPIKeyError
from .report import render_report
from .tools import ToolError, Tools


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="codefix", description="Fix a repository's failing unittest suite."
    )
    sub = parser.add_subparsers(dest="command", required=True)
    fix = sub.add_parser("fix", help="Run the fixing loop against a target repository.")
    fix.add_argument("path", help="Path to the target repository (contains a tests/ suite).")
    fix.add_argument(
        "--mock", action="store_true", help="Use the offline mock client (no API key needed)."
    )
    fix.add_argument(
        "--max-iterations", type=int, default=10, help="Maximum fix iterations (default 10)."
    )
    fix.add_argument("--model", default=None, help="Override ANTHROPIC_MODEL for this run.")
    return parser


def run_fix(path: str, *, mock: bool, max_iterations: int, model: str | None) -> int:
    try:
        tools = Tools(path)
    except ToolError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if mock:
        client = build_demo_client()
    else:
        try:
            client = AnthropicClient(model=model)
        except MissingAPIKeyError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
    result = Agent(tools, client, max_iterations=max_iterations).run()
    print(render_report(result, tools))
    if result.before.passed or result.after.passed:
        return 0
    return 1


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    return run_fix(
        args.path, mock=args.mock, max_iterations=args.max_iterations, model=args.model
    )


if __name__ == "__main__":
    raise SystemExit(main())
