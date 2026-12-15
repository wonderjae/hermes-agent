"""``python -m plugins.grok_build`` — same commands as ``hermes grok``."""

from __future__ import annotations

import argparse
import sys

from plugins.grok_build.cli import dispatch, register_cli


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m plugins.grok_build")
    register_cli(parser)
    args = parser.parse_args(argv)
    return dispatch(args)


if __name__ == "__main__":
    sys.exit(main())
