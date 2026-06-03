"""Platform-specific sleep-inhibition logic for :class:`StayAwake`."""

from __future__ import annotations

import atexit
import subprocess
import sys
from typing import List, Optional


class StayAwake:
    """Keep the machine awake for as long as the guard is active.

    Works as a context manager (auto-rollback on exit) or via explicit
    ``start()`` / ``stop()`` calls. An :func:`atexit` hook guarantees the
    inhibitor is torn down even if the process crashes.

    Parameters
    ----------
    display:
        Also keep the display awake (macOS ``caffeinate -d``). On Linux the
        ``idle`` lock is always requested, which has a similar effect.
    lid:
        Prevent sleep even when the laptop lid is closed. On macOS this calls
        ``sudo pmset -a disablesleep 1`` (DANGEROUS: the system will never
        sleep until rolled back). On Linux it adds ``handle-lid-switch`` to the
        inhibit lock.
    wait_pid:
        If given, the inhibitor is bound to this PID and dies with it
        (macOS ``caffeinate -w <pid>``). On Linux the lifetime is bound to the
        ``sleep infinity`` child process we spawn.
    why:
        Human-readable reason shown by ``systemd-inhibit`` (Linux only).
    """

    def __init__(
        self,
        display: bool = False,
        lid: bool = False,
        wait_pid: Optional[int] = None,
        why: str = "heimdallur: long task in progress",
    ) -> None:
        self.display = display
        self.lid = lid
        self.wait_pid = wait_pid
        self.why = why

        self._proc: Optional[subprocess.Popen] = None
        self._disabled_sleep = False
        self._started = False

    def __enter__(self) -> "StayAwake":
        self.start()
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.stop()

    def start(self) -> "StayAwake":
        """Activate sleep inhibition. Idempotent."""
        if self._started:
            return self

        if sys.platform == "darwin":
            self._start_macos()
        elif sys.platform.startswith("linux"):
            self._start_linux()
        else:
            raise RuntimeError(
                "heimdallur supports only macOS and Linux, got: %s" % sys.platform
            )

        self._started = True
        atexit.register(self.stop)
        return self

    def stop(self) -> None:
        """Tear down inhibition and roll back any system changes. Idempotent."""
        if not self._started:
            return

        if self._proc is not None and self._proc.poll() is None:
            self._proc.terminate()
            try:
                self._proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self._proc.kill()
        self._proc = None

        if self._disabled_sleep:
            subprocess.run(
                ["sudo", "pmset", "-a", "disablesleep", "0"],
                check=False,
            )
            self._disabled_sleep = False

        self._started = False

    def _start_macos(self) -> None:
        cmd: List[str] = ["caffeinate", "-i", "-s"]
        if self.display:
            cmd.append("-d")
        if self.wait_pid is not None:
            cmd += ["-w", str(self.wait_pid)]
        self._proc = subprocess.Popen(cmd)

        if self.lid:
            result = subprocess.run(
                ["sudo", "pmset", "-a", "disablesleep", "1"],
                check=False,
            )
            if result.returncode == 0:
                self._disabled_sleep = True

    def _start_linux(self) -> None:
        what = "sleep:idle"
        if self.lid:
            what += ":handle-lid-switch"
        cmd: List[str] = [
            "systemd-inhibit",
            "--what=%s" % what,
            "--why=%s" % self.why,
            "--mode=block",
            "sleep",
            "infinity",
        ]
        self._proc = subprocess.Popen(cmd)


# Friendly alias matching the project name.
Heimdallur = StayAwake
