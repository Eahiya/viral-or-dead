"""Finds and tests fixes, with an AI agent when there is a key and with fixed rules otherwise."""

from collections.abc import Callable

import anthropic

from vod_agent.loop import AgentConfig, AgentStopped, make_client, run_agent
from vod_agent.rules import run_rules
from vod_agent.schema import Fix, Report, Simulation, Step, Usage
from vod_agent.toolbox import Case, NoCache, Toolbox, compare

__all__ = [
    "AgentConfig",
    "Case",
    "Fix",
    "NoCache",
    "Report",
    "Simulation",
    "Step",
    "Usage",
    "compare",
    "find_fixes",
]

NO_MODEL = "There is an API key but no model. Set ANTHROPIC_MODEL in .env."


def find_fixes(
    case: Case,
    config: AgentConfig | None,
    on_step: Callable[[list[Step]], None],
    usage: Usage,
    client: anthropic.Anthropic | None = None,
) -> Report:
    """`usage` is filled in as the run goes, so what was spent is known even if the run fails."""
    note = None
    steps: list[Step] = []
    if config and not config.model:
        note = NO_MODEL
    elif config:
        try:
            toolbox = Toolbox(case, on_step, steps)
            return run_agent(toolbox, config, usage, client or make_client(config))
        except AgentStopped as error:
            note = str(error)
    report = run_rules(Toolbox(case, on_step, steps))
    if note:
        report.note = f"{note} These fixes come from fixed rules instead."
    return report
