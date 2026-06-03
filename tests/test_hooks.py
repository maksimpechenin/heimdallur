"""Tests for :mod:`heimdallur.hooks`."""

from __future__ import annotations

import json
import stat
from pathlib import Path

import pytest

from heimdallur.hooks import (
    HOOK_ENTRY,
    HOOK_SCRIPT_NAME,
    install_hooks,
    uninstall_hooks,
)


def _cursor_dir(tmp_path: Path) -> Path:
    """Return a pre-created fake ~/.cursor/ directory inside tmp_path."""
    d = tmp_path / ".cursor"
    d.mkdir()
    return d


# ---------------------------------------------------------------------------
# install_hooks
# ---------------------------------------------------------------------------


def test_install_creates_hooks_json_from_scratch(tmp_path: Path) -> None:
    cursor = _cursor_dir(tmp_path)
    install_hooks(cursor_dir=cursor)

    hooks_json = cursor / "hooks.json"
    assert hooks_json.exists()
    config = json.loads(hooks_json.read_text())
    assert config["version"] == 1
    session = config["hooks"]["sessionStart"]
    assert any(h["command"] == HOOK_ENTRY["command"] for h in session)


def test_install_creates_executable_script(tmp_path: Path) -> None:
    cursor = _cursor_dir(tmp_path)
    install_hooks(cursor_dir=cursor)

    script = cursor / "hooks" / HOOK_SCRIPT_NAME
    assert script.exists()
    mode = script.stat().st_mode
    assert mode & stat.S_IXUSR, "script must be user-executable"


def test_install_merges_into_existing_hooks_json(tmp_path: Path) -> None:
    cursor = _cursor_dir(tmp_path)
    existing = {
        "version": 1,
        "hooks": {
            "beforeShellExecution": [{"command": "hooks/other.sh"}],
        },
    }
    (cursor / "hooks.json").write_text(json.dumps(existing))

    install_hooks(cursor_dir=cursor)

    config = json.loads((cursor / "hooks.json").read_text())
    # other hook must survive
    assert config["hooks"]["beforeShellExecution"] == [{"command": "hooks/other.sh"}]
    # heimdallur entry added
    session = config["hooks"]["sessionStart"]
    assert any(h["command"] == HOOK_ENTRY["command"] for h in session)


def test_install_is_idempotent(tmp_path: Path) -> None:
    cursor = _cursor_dir(tmp_path)
    install_hooks(cursor_dir=cursor)
    install_hooks(cursor_dir=cursor)  # second call — must not duplicate

    config = json.loads((cursor / "hooks.json").read_text())
    session = config["hooks"]["sessionStart"]
    matching = [h for h in session if h["command"] == HOOK_ENTRY["command"]]
    assert len(matching) == 1, "entry must appear exactly once after two installs"


def test_install_force_overwrites_existing_entry(tmp_path: Path) -> None:
    cursor = _cursor_dir(tmp_path)
    install_hooks(cursor_dir=cursor)

    # Manually corrupt the entry
    hooks_json = cursor / "hooks.json"
    config = json.loads(hooks_json.read_text())
    config["hooks"]["sessionStart"][0]["timeout"] = 99
    hooks_json.write_text(json.dumps(config))

    install_hooks(force=True, cursor_dir=cursor)

    config2 = json.loads(hooks_json.read_text())
    session = config2["hooks"]["sessionStart"]
    matching = [h for h in session if h["command"] == HOOK_ENTRY["command"]]
    assert len(matching) == 1
    assert matching[0]["timeout"] == HOOK_ENTRY["timeout"]


def test_install_raises_when_cursor_dir_missing(tmp_path: Path) -> None:
    missing = tmp_path / "no_such_dir"
    with pytest.raises(RuntimeError, match="not found"):
        install_hooks(cursor_dir=missing)


# ---------------------------------------------------------------------------
# uninstall_hooks
# ---------------------------------------------------------------------------


def test_uninstall_removes_only_heimdallur_entries(tmp_path: Path) -> None:
    cursor = _cursor_dir(tmp_path)
    install_hooks(cursor_dir=cursor)

    # Add an unrelated hook alongside heimdallur's
    hooks_json = cursor / "hooks.json"
    config = json.loads(hooks_json.read_text())
    config["hooks"]["sessionStart"].insert(0, {"command": "hooks/other.sh"})
    hooks_json.write_text(json.dumps(config))

    uninstall_hooks(cursor_dir=cursor)

    config2 = json.loads(hooks_json.read_text())
    session = config2["hooks"]["sessionStart"]
    assert all(h["command"] != HOOK_ENTRY["command"] for h in session)
    assert any(h["command"] == "hooks/other.sh" for h in session)


def test_uninstall_removes_script(tmp_path: Path) -> None:
    cursor = _cursor_dir(tmp_path)
    install_hooks(cursor_dir=cursor)

    script = cursor / "hooks" / HOOK_SCRIPT_NAME
    assert script.exists()

    uninstall_hooks(cursor_dir=cursor)
    assert not script.exists()


def test_uninstall_cleans_empty_session_start(tmp_path: Path) -> None:
    cursor = _cursor_dir(tmp_path)
    install_hooks(cursor_dir=cursor)
    uninstall_hooks(cursor_dir=cursor)

    hooks_json = cursor / "hooks.json"
    config = json.loads(hooks_json.read_text())
    assert "sessionStart" not in config.get("hooks", {})


def test_uninstall_is_idempotent(tmp_path: Path) -> None:
    cursor = _cursor_dir(tmp_path)
    install_hooks(cursor_dir=cursor)
    uninstall_hooks(cursor_dir=cursor)
    uninstall_hooks(cursor_dir=cursor)  # second call must not raise
