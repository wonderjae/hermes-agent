"""The grok-build skill is loadable and states the dontAsk default."""

from pathlib import Path

import hermes_yaml as yaml

SKILL = Path(__file__).resolve().parents[2] / "skills" / "autonomous-ai-agents" / "grok-build" / "SKILL.md"


def _frontmatter():
    text = SKILL.read_text(encoding="utf-8")
    raw = text.split("---", 2)[1]
    return yaml.safe_load(raw), text


def test_frontmatter_names_the_directory_and_windows():
    meta, _body = _frontmatter()

    assert meta["name"] == SKILL.parent.name
    assert "windows" in meta["platforms"]
    assert meta["description"].endswith(".")
    assert len(meta["description"]) <= 60


def test_procedure_states_the_dont_ask_default():
    _meta, body = _frontmatter()

    assert "Default permission mode is dontAsk." in body
    assert "bypassPermissions" in body
