"""Tests for :mod:`heimdallur._core`."""

from __future__ import annotations

from unittest import mock

import pytest

from heimdallur import StayAwake


class FakeProc:
    def __init__(self, alive: bool = True):
        self._alive = alive
        self.terminated = False
        self.killed = False

    def poll(self):
        return None if self._alive else 0

    def terminate(self):
        self.terminated = True
        self._alive = False

    def wait(self, timeout=None):
        return 0

    def kill(self):
        self.killed = True


@pytest.fixture(autouse=True)
def no_atexit():
    with mock.patch("heimdallur._core.atexit.register"):
        yield


def test_macos_basic_flags():
    fake = FakeProc()
    with mock.patch("heimdallur._core.sys.platform", "darwin"), mock.patch(
        "heimdallur._core.subprocess.Popen", return_value=fake
    ) as popen:
        guard = StayAwake()
        guard.start()

    popen.assert_called_once_with(["caffeinate", "-i", "-s"])
    guard._started = True  # ensure stop runs
    guard._proc = fake


def test_macos_display_and_wait_pid():
    fake = FakeProc()
    with mock.patch("heimdallur._core.sys.platform", "darwin"), mock.patch(
        "heimdallur._core.subprocess.Popen", return_value=fake
    ) as popen:
        StayAwake(display=True, wait_pid=4321).start()

    popen.assert_called_once_with(
        ["caffeinate", "-i", "-s", "-d", "-w", "4321"]
    )


def test_macos_lid_sets_and_rolls_back_disablesleep():
    fake = FakeProc()
    run_calls = []

    def fake_run(cmd, check=False):
        run_calls.append(cmd)
        return mock.Mock(returncode=0)

    with mock.patch("heimdallur._core.sys.platform", "darwin"), mock.patch(
        "heimdallur._core.subprocess.Popen", return_value=fake
    ), mock.patch("heimdallur._core.subprocess.run", side_effect=fake_run):
        guard = StayAwake(lid=True)
        guard.start()
        assert guard._disabled_sleep is True
        assert ["sudo", "pmset", "-a", "disablesleep", "1"] in run_calls
        guard.stop()

    assert ["sudo", "pmset", "-a", "disablesleep", "0"] in run_calls
    assert guard._disabled_sleep is False
    assert fake.terminated is True


def test_linux_inhibit_flags():
    fake = FakeProc()
    with mock.patch("heimdallur._core.sys.platform", "linux"), mock.patch(
        "heimdallur._core.subprocess.Popen", return_value=fake
    ) as popen:
        StayAwake(why="testing").start()

    cmd = popen.call_args[0][0]
    assert cmd[0] == "systemd-inhibit"
    assert "--what=sleep:idle" in cmd
    assert "--why=testing" in cmd
    assert cmd[-2:] == ["sleep", "infinity"]


def test_linux_lid_adds_handle_lid_switch():
    fake = FakeProc()
    with mock.patch("heimdallur._core.sys.platform", "linux"), mock.patch(
        "heimdallur._core.subprocess.Popen", return_value=fake
    ) as popen:
        StayAwake(lid=True).start()

    cmd = popen.call_args[0][0]
    assert "--what=sleep:idle:handle-lid-switch" in cmd


def test_unknown_platform_raises():
    with mock.patch("heimdallur._core.sys.platform", "win32"):
        with pytest.raises(RuntimeError):
            StayAwake().start()


def test_stop_terminates_proc():
    fake = FakeProc()
    with mock.patch("heimdallur._core.sys.platform", "darwin"), mock.patch(
        "heimdallur._core.subprocess.Popen", return_value=fake
    ):
        guard = StayAwake()
        guard.start()
        guard.stop()

    assert fake.terminated is True
    assert guard._started is False


def test_context_manager_starts_and_stops():
    fake = FakeProc()
    with mock.patch("heimdallur._core.sys.platform", "darwin"), mock.patch(
        "heimdallur._core.subprocess.Popen", return_value=fake
    ):
        with StayAwake() as guard:
            assert guard._started is True
        assert guard._started is False
    assert fake.terminated is True


def test_start_is_idempotent():
    fake = FakeProc()
    with mock.patch("heimdallur._core.sys.platform", "darwin"), mock.patch(
        "heimdallur._core.subprocess.Popen", return_value=fake
    ) as popen:
        guard = StayAwake()
        guard.start()
        guard.start()

    assert popen.call_count == 1
    guard.stop()
