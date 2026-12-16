"""Locate the Grok Build CLI (``grok``), then ``cursor-agent``, then ``agent``.

Lookup only: this module never runs the CLI and never reads credentials.
``agent`` is Cursor's current binary name and also a common unrelated command,
so it counts only inside a Grok or Cursor install directory, never from PATH.
"""

from __future__ import annotations

from hermes_platform.resolver.core import LookupContext, locate_command
from hermes_platform.resolver.known_dirs import grok_build_dirs

_NAMES = ("grok", "cursor-agent")


def resolve_grok_build_cli() -> str | None:
    """First installed binary: ``grok``, then ``cursor-agent``, then a known-dir ``agent``."""
    dirs = grok_build_dirs()
    for name in _NAMES:
        found = locate_command(name, known_dirs=dirs)
        if found.found and found.command:
            return found.command[0]
    # path="" skips PATH. A random ``agent`` on PATH is not this CLI.
    fallback = locate_command("agent", LookupContext(path=""), known_dirs=dirs)
    if fallback.found and fallback.command:
        return fallback.command[0]
    return None
