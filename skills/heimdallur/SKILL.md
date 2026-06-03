---
name: heimdallur
description: Keep the machine awake during long agent tasks so it does not sleep or suspend when the lid closes. Trigger when the user says "keep awake", "prevent sleep", "don't suspend", "machine keeps sleeping", "agent stops when lid closed", "keep screen on", "stay awake", "don't let it sleep".
---

# Heimdallur

Long task ahead → prevent system sleep.

## Quick start

**1. Ensure the CLI is installed:**

```bash
pip install heimdallur
```

If `heimdallur` is not found in PATH after install, try `pip install --user heimdallur` or use the full path.

**2. Start the guard tied to the current process:**

```bash
heimdallur -w $PPID &
```

This binds the guard to the parent PID — it will stop automatically when the process exits.

- **Lid-close prevention** (macOS, no external monitor): add `--lid` flag. Requires `sudo`.
- **Keep display on** as well: add `--display` flag.

Example with display kept on:

```bash
heimdallur -w $PPID --display &
```

**3. After the task:** The guard exits automatically (via `atexit` / `-w PID`). No manual cleanup needed.

## Python API

```python
from heimdallur import StayAwake

with StayAwake(display=False, lid=False):
    run_long_task()
```

## Full automation (Cursor Hooks)

To make heimdallur start automatically on every agent session without any manual step:

```bash
heimdallur --install-hooks
```

This installs Cursor hooks under `~/.cursor/` so heimdallur activates at session start and stops at session end — fully hands-free.

To remove the hooks:

```bash
heimdallur --uninstall-hooks
```

## Platform notes

| Platform | Mechanism |
|----------|-----------|
| macOS    | `caffeinate -i -s -w <pid>` |
| Linux    | `systemd-inhibit --what=sleep:idle` |
| Other    | `RuntimeError` — not supported |

## Warnings

- `--lid` (macOS) calls `sudo pmset -a disablesleep 1`. Always auto-reverts to `0` on exit (via `atexit`).
- In non-interactive contexts (agent) `sudo` may hang waiting for a password — do not use `--lid` without passwordless sudo configured.
