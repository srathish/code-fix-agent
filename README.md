# code-fix-agent

A mini software-engineering agent that fixes failing tests. It searches a target
repository, edits files through exact string replacement, reruns the suite, and
iterates until the tests are green.

I built this to have a small, honest example of the "agent loop" pattern that I
could actually reason about end to end — no framework, no hidden state, just a
model, four tools, and a test runner used as the scoreboard. It runs live against
the Anthropic API, and it also runs completely offline with `--mock` so anyone can
watch the red-to-green demo without a key.

## How it works

The loop is intentionally the same thing a person does when a test breaks: run the
suite, read the failure, change the code, run the suite again.

```
                 ┌──────────────────────────────────────────────┐
                 │                    Agent                      │
                 │                                               │
   run tests ───▶│  failing?  ──▶  ask model (failures+history)  │
      ▲          │                        │                      │
      │          │                        ▼                      │
      │          │            execute returned tool calls        │
      │          │                        │                      │
      └──────────┼──── rerun tests ◀──────┘                      │
   green? stop   └──────────────────────────────────────────────┘
                                  │
                                  ▼
        ┌───────────────── Tools (sandboxed to target repo) ──────────────┐
        │  search_code   read_file   edit_file(exact+unique)   run_tests   │
        └─────────────────────────────────────────────────────────────────┘
                                  │
                                  ▼
                    Model (Anthropic SDK) or MockClient
```

The pieces:

- **`codefix/tools.py`** — the four tools, each sandboxed to the target repo:
  `search_code` (regex over the tree), `read_file` (numbered lines with an optional
  range), `edit_file` (exact, unique string replacement), and `run_tests`
  (`python3 -m unittest discover`, parsed into ran/failures/errors counts).
- **`codefix/agent.py`** — the loop: run tests first, then while failing and under
  the iteration cap, send the failure output plus history to the model, execute the
  tool calls it returns, and rerun the tests. It stops the instant the suite is green.
- **`codefix/llm.py`** — a thin wrapper over the `anthropic` SDK, plus a `MockClient`
  that replays a recorded sequence of tool calls so the demo runs with no key.
- **`codefix/report.py`** — the final report: iterations used, files touched, a
  unified diff of every change, and the before/after test counts.
- **`examples/buggy_calculator/`** — a small package with two seeded bugs and a
  unittest suite, so the suite starts red.

## Design decisions

**Why exact-string edits with a uniqueness check.** The single most important
reliability property of a code-editing agent is that an edit lands *only* where it
was meant to. `edit_file` takes an `old` snippet and a `new` snippet and refuses to
run unless `old` occurs exactly once in the file. If the snippet is missing, or
ambiguous, the tool returns an error instead of guessing. That turns a whole class
of silent failures — patching the wrong line, or every matching line at once — into
a loud, recoverable error the model can react to (usually by reading more context
and retrying with a longer, unique snippet). I preferred this over line-number edits
(which drift the moment the file changes) and over free-form rewrites (which are hard
to review and easy to get subtly wrong).

**Why test output is the reward signal.** The agent never asks the model "did you fix
it?" — it asks the test runner. Every iteration ends by actually running
`unittest discover` in the target repo and parsing the result, and the loop's only
stop condition is a green suite. The model's job is to propose changes; the
environment decides whether they worked. This keeps the agent grounded in something
verifiable rather than in the model's own confidence, and it makes the whole run
trivially auditable: the before/after counts and the diff are the proof.

**Why a sandbox.** Every path a tool touches is resolved against the target repo root
and rejected if it escapes. The agent can't read or write outside the repo it was
pointed at, so a stray `../../` in a tool call is an error, not an incident.

## Quickstart

Requires Python 3.11+. The tests and the mock demo need nothing installed; live runs
need the `anthropic` SDK and an API key.

```bash
# Run the offline demo — takes the bundled fixture from red to green, no key needed.
# (The demo runs on a temp copy; the committed fixture stays buggy.)
python -m codefix fix examples/buggy_calculator --mock

# Run the test suite (standard-library unittest only).
python -m unittest discover -s tests -v

# Run live against any repo that has a tests/ suite.
pip install -r requirements.txt
export ANTHROPIC_API_KEY=sk-...          # ANTHROPIC_MODEL is optional
python -m codefix fix path/to/your/repo
```

If you run `--mock` directly against `examples/buggy_calculator`, it will fix the
files in place (that is what the CLI does — it fixes the path you give it). To keep
the shipped example buggy, point it at a copy, or just run the test suite, which does
the copy for you.

## How I know it works

- **`python3 -m py_compile`** on every `.py` file — no syntax errors.
- **`python3 -m unittest discover -s tests -v`** — the full suite passes. It covers
  each tool (uniqueness failure, path-traversal rejection, search, ranged reads),
  test-output parsing for both passing and failing runs, the loop stopping when green,
  the max-iteration cutoff, and the end-to-end mock red-to-green on a temp copy.
- **The red-to-green demo.** `examples/buggy_calculator` ships with two real bugs:
  `divide` uses integer division (`//`) instead of true division, and `maximum` has an
  off-by-one range that skips the last element. On a fresh copy the suite reports two
  failures. The agent reads the two files, applies two exact-string edits, reruns the
  suite, and it comes back green — reported as `RED -> GREEN` with the unified diff of
  both one-line fixes. This exact flow is also encoded as a test
  (`tests/test_end_to_end.py`) that runs on a temp copy, so the fixture in the repo
  stays red and the demo stays reproducible.

## Limitations

I kept the scope small on purpose, so it's worth being clear about what this is not:

- **The mock is scripted, not intelligent.** `--mock` replays a fixed sequence that
  fixes the bundled fixture; it demonstrates the loop end to end but won't fix an
  arbitrary repo. Real fixing requires the live model.
- **One target suite, unittest only.** `run_tests` shells out to
  `python3 -m unittest discover`. There's no pytest support, no per-test selection,
  and it assumes the suite is discoverable from the repo root.
- **No retry/branching strategy.** The loop is greedy and linear: it applies the
  model's edits and reruns. It doesn't roll back a change that made things worse or
  explore alternatives — it just keeps going until it's green or hits the cap.
- **Whole-file reads.** For large files the model reads more than it strictly needs;
  there's no chunking or embedding-based retrieval.
- **Trusts the model's edits within the sandbox.** Edits are confined to the target
  repo, but there's no human-in-the-loop approval step before an edit is written.
