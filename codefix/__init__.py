"""code-fix-agent: a mini software-engineering agent that fixes failing tests.

The public surface is small on purpose:

* :class:`~codefix.tools.Tools`      -- sandboxed search/read/edit/run-tests tools
* :class:`~codefix.agent.Agent`      -- the run-tests / edit / rerun loop
* :func:`~codefix.report.render_report` -- the final report
"""

from __future__ import annotations

__version__ = "0.1.0"

__all__ = ["__version__"]
