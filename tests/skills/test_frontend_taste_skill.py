"""The optional frontend-taste skill credits Taste Skill and stays short."""

from pathlib import Path

import hermes_yaml as yaml

SKILL = (
    Path(__file__).resolve().parents[2]
    / "optional-skills" / "web-development" / "frontend-taste" / "SKILL.md"
)


def test_frontmatter_and_credit():
    text = SKILL.read_text(encoding="utf-8")
    meta = yaml.safe_load(text.split("---", 2)[1])

    assert meta["name"] == "frontend-taste"
    assert "windows" in meta["platforms"]
    assert meta["description"].endswith(".")
    assert len(meta["description"]) <= 60
    assert "https://github.com/Leonxlnx/taste-skill" in text
    assert "does not vendor" in text
