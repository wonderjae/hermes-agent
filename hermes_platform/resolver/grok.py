"""Locate the Grok Build CLI (``grok``) or the older ``cursor-agent`` binary.

Lookup only: this module never runs the CLI and never reads credentials.
"""

from __future__ import annotations

from hermes_platform.resolver.core import locate_command
from hermes_platform.resolver.known_dirs import grok_build_dirs

_NAMES = ("grok", "cursor-agent")


def resolve_grok_build_cli() -> str | None:
    """First installed binary, preferring ``grok`` over ``cursor-agent``."""
    dirs = grok_build_dirs()
    for name in _NAMES:
        found = locate_command(name, known_dirs=dirs)
        if found.found and found.command:
            return found.command[0]
    return None
