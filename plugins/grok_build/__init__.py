"""Grok Build plugin: one delegate tool and the ``hermes grok`` command."""

from __future__ import annotations

from .cli import dispatch, register_cli
from .runner import SCHEMA, check_cli, delegate_json


def register(ctx) -> None:
    ctx.register_tool(
        name="grok_delegate",
        toolset="grok_build",
        schema=SCHEMA,
        handler=lambda args, **_kw: delegate_json(args),
        check_fn=check_cli,
        description="Delegate a coding task to the Grok Build CLI.",
        emoji="✎",
    )
    ctx.register_cli_command(
        name="grok",
        help="Grok Build / Cursor CLI status and one approved headless run",
        description=(
            "Find grok (or cursor-agent), and run one headless task. "
            "Default permission mode is dontAsk. always-approve is off unless requested."
        ),
        setup_fn=register_cli,
        handler_fn=dispatch,
    )
