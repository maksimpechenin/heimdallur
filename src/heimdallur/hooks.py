"""Cursor hook installation/uninstallation for heimdallur."""

from __future__ import annotations

import json
import stat
from pathlib import Path
from typing import Any, Dict, List

CURSOR_DIR = Path.home() / ".cursor"
HOOKS_JSON = CURSOR_DIR / "hooks.json"
HOOKS_DIR = CURSOR_DIR / "hooks"
HOOK_SCRIPT_NAME = "heimdallur-session.sh"
HOOK_SCRIPT_PATH = HOOKS_DIR / HOOK_SCRIPT_NAME

# Relative to ~/.cursor/ — that is the base for user-level hook paths.
_HOOK_COMMAND = "hooks/" + HOOK_SCRIPT_NAME

HOOK_ENTRY: Dict[str, Any] = {
    "command": _HOOK_COMMAND,
    "timeout": 5,
    "failClosed": False,
}

HOOK_SCRIPT_CONTENT = """\
#!/bin/bash
# heimdallur: keep machine awake during Cursor agent sessions (sessionStart hook).
# Reads JSON from stdin, extracts the process PID, launches heimdallur bound to it.
INPUT=$(cat)
CURSOR_PID=$(printf '%s' "$INPUT" | python3 -c \
  "import sys,json; d=json.load(sys.stdin); print(d.get('pid',''))" \
  2>/dev/null || echo "")
if [ -n "$CURSOR_PID" ]; then
    heimdallur -w "$CURSOR_PID" &
else
    heimdallur &
fi
echo '{"permission": "allow"}'
"""


def install_hooks(force: bool = False, cursor_dir: Path = CURSOR_DIR) -> None:
    """Install Cursor user-level hooks so heimdallur starts automatically.

    Places a ``sessionStart`` hook entry in ``~/.cursor/hooks.json`` and
    writes the companion shell script. Merges into existing config; does not
    overwrite unrelated hooks.

    Parameters
    ----------
    force:
        Overwrite existing heimdallur entries even when already present.
    cursor_dir:
        Override the ``~/.cursor/`` base directory (used in tests).
    """
    hooks_json = cursor_dir / "hooks.json"
    hooks_dir = cursor_dir / "hooks"
    script_path = hooks_dir / HOOK_SCRIPT_NAME

    if not cursor_dir.exists():
        raise RuntimeError(
            f"{cursor_dir} not found. "
            "Is Cursor installed? Install hooks require the Cursor IDE."
        )

    created: List[str] = []
    skipped: List[str] = []

    hooks_dir.mkdir(parents=True, exist_ok=True)

    if script_path.exists() and not force:
        skipped.append(str(script_path))
    else:
        script_path.write_text(HOOK_SCRIPT_CONTENT)
        script_path.chmod(
            script_path.stat().st_mode
            | stat.S_IXUSR
            | stat.S_IXGRP
            | stat.S_IXOTH
        )
        created.append(str(script_path))

    if hooks_json.exists():
        try:
            config: Dict[str, Any] = json.loads(hooks_json.read_text())
        except json.JSONDecodeError:
            config = {"version": 1, "hooks": {}}
    else:
        config = {"version": 1, "hooks": {}}

    config.setdefault("version", 1)
    hooks = config.setdefault("hooks", {})
    session_hooks: List[Dict[str, Any]] = hooks.setdefault("sessionStart", [])

    already = any(h.get("command") == _HOOK_COMMAND for h in session_hooks)

    if already and not force:
        skipped.append(str(hooks_json) + " (sessionStart entry)")
    else:
        if already:
            session_hooks[:] = [
                h for h in session_hooks if h.get("command") != _HOOK_COMMAND
            ]
        session_hooks.append(HOOK_ENTRY)
        hooks_json.write_text(json.dumps(config, indent=2) + "\n")
        created.append(str(hooks_json) + " (sessionStart entry)")

    _report("created/updated", created)
    _report("skipped (already present)", skipped)


def uninstall_hooks(cursor_dir: Path = CURSOR_DIR) -> None:
    """Remove heimdallur's Cursor hooks, leaving all other hooks intact.

    Parameters
    ----------
    cursor_dir:
        Override the ``~/.cursor/`` base directory (used in tests).
    """
    hooks_json = cursor_dir / "hooks.json"
    hooks_dir = cursor_dir / "hooks"
    script_path = hooks_dir / HOOK_SCRIPT_NAME

    removed: List[str] = []
    skipped: List[str] = []

    if script_path.exists():
        script_path.unlink()
        removed.append(str(script_path))
    else:
        skipped.append(str(script_path) + " (not found)")

    if not hooks_json.exists():
        skipped.append(str(hooks_json) + " (not found)")
        _report("removed", removed)
        _report("skipped", skipped)
        return

    try:
        config: Dict[str, Any] = json.loads(hooks_json.read_text())
    except json.JSONDecodeError:
        skipped.append(str(hooks_json) + " (invalid JSON, not modified)")
        _report("removed", removed)
        _report("skipped", skipped)
        return

    hooks = config.get("hooks", {})
    session_hooks: List[Dict[str, Any]] = hooks.get("sessionStart", [])
    filtered = [h for h in session_hooks if h.get("command") != _HOOK_COMMAND]

    if len(filtered) == len(session_hooks):
        skipped.append(str(hooks_json) + " (no heimdallur entry found)")
    else:
        if filtered:
            hooks["sessionStart"] = filtered
        else:
            hooks.pop("sessionStart", None)
        if not hooks:
            config.pop("hooks", None)
        hooks_json.write_text(json.dumps(config, indent=2) + "\n")
        removed.append(str(hooks_json) + " (sessionStart entry)")

    _report("removed", removed)
    _report("skipped", skipped)


def _report(label: str, items: List[str]) -> None:
    for item in items:
        print(f"heimdallur: {label}: {item}")
