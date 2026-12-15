"""User PATH registration: fresh console versus an unknown environment."""

import os

from hermes_cli._launchers import user_path_may_register


def test_fresh_console_may_register(tmp_path):
    root = tmp_path / "hermes"
    root.mkdir()

    assert user_path_may_register(True, None, root) is True


def test_unknown_environment_may_not_register(tmp_path):
    root = tmp_path / "hermes"
    root.mkdir()

    assert user_path_may_register(False, None, root) is False


def test_other_home_may_not_register(tmp_path):
    root = tmp_path / "hermes"
    other = tmp_path / "other"
    root.mkdir()
    other.mkdir()

    assert user_path_may_register(True, other, root) is False


def test_same_home_may_register(tmp_path):
    root = tmp_path / "hermes"
    root.mkdir()
    linked = os.path.realpath(root)

    assert user_path_may_register(True, linked, root) is True
