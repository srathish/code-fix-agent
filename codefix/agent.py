"""The fixing loop.

The shape is deliberately simple and mirrors how a person debugs: run the tests
first, and while they are red and we still have iterations left, hand the model
the current failure output plus the running history, execute whatever tool calls
it returns, then rerun the tests. The test result is the reward signal -- the
loop stops the moment the suite is green.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .llm import LLMClient, ModelResponse, ToolCall
from .tools import TOOL_SCHEMAS, TestResult, ToolError, Tools

SYSTEM_PROMPT = """You are a software-engineering agent that fixes failing tests.

You are given the output of a project's unittest suite. Investigate the code with
search_code and read_file, then make the smallest change that makes the suite pass
using edit_file. edit_file requires the `old` snippet to be exact and unique, so
include enough surrounding context to identify a single location. Use run_tests to
check your work. Fix the code under test -- never edit the tests to make them pass."""


@dataclass
class AgentResult:
    """Everything the report needs to describe a run."""

    before: TestResult
    after: TestResult
    iterations: int
    files_touched: list[str]

    @property
    def fixed(self) -> bool:
        return not self.before.passed and self.after.passed


class Agent:
    """Drives the model + tools until the target suite passes or gives up."""

    def __init__(
        self,
        tools: Tools,
        client: LLMClient,
        *,
        max_iterations: int = 10,
        system_prompt: str = SYSTEM_PROMPT,
    ) -> None:
        self.tools = tools
        self.client = client
        self.max_iterations = max_iterations
        self.system_prompt = system_prompt
        self.iterations = 0

    def run(self) -> AgentResult:
        before = self.tools.run_tests()
        latest = before
        if not before.passed:
            messages: list[dict[str, Any]] = [
                {"role": "user", "content": self._initial_prompt(before)}
            ]
            while not latest.passed and self.iterations < self.max_iterations:
                self.iterations += 1
                response = self.client.complete(self.system_prompt, messages, TOOL_SCHEMAS)
                messages.append(self._assistant_message(response))
                if not response.tool_calls:
                    break  # the model has nothing left to try
                results = [self._run_tool(call) for call in response.tool_calls]
                messages.append({"role": "user", "content": results})
                latest = self.tools.run_tests()  # refresh the reward signal
                messages.append({"role": "user", "content": self._progress_prompt(latest)})
        return AgentResult(
            before=before,
            after=latest,
            iterations=self.iterations,
            files_touched=sorted(self.tools.edits),
        )

    # -- internals -------------------------------------------------------------

    def _run_tool(self, call: ToolCall) -> dict[str, Any]:
        try:
            output = self.tools.dispatch(call.name, call.arguments)
            is_error = False
        except (ToolError, KeyError) as exc:
            output = f"Error: {exc}"
            is_error = True
        return {
            "type": "tool_result",
            "tool_use_id": call.id,
            "content": output,
            "is_error": is_error,
        }

    @staticmethod
    def _assistant_message(response: ModelResponse) -> dict[str, Any]:
        content: list[dict[str, Any]] = []
        if response.text:
            content.append({"type": "text", "text": response.text})
        for call in response.tool_calls:
            content.append(
                {"type": "tool_use", "id": call.id, "name": call.name, "input": call.arguments}
            )
        return {"role": "assistant", "content": content}

    @staticmethod
    def _initial_prompt(result: TestResult) -> str:
        return (
            "The test suite is failing. Fix the code under test so every test passes.\n\n"
            f"{result.summary()}\n\n{result.output}"
        )

    @staticmethod
    def _progress_prompt(result: TestResult) -> str:
        if result.passed:
            return "All tests pass now. Stop."
        return (
            "Tests are still failing after your changes. Keep going.\n\n"
            f"{result.summary()}\n\n{result.output}"
        )
