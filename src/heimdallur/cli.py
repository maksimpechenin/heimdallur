"""Command-line entrypoint for ``heimdallur``."""

from __future__ import annotations

import argparse
import signal
import subprocess
import sys
from typing import List, Optional, Sequence

from ._core import StayAwake


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="heimdallur",
        description="Keep the machine awake while long tasks or agents run.",
        epilog=(
            "Examples:\n"
            "  heimdallur                   keep awake until Ctrl+C\n"
            "  heimdallur -- make build     keep awake while the command runs\n"
            "  heimdallur -w 12345          keep awake while PID 12345 is alive\n"
            "  heimdallur --install-hooks   auto-start on every Cursor agent session\n"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "-d",
        "--display",
        action="store_true",
        help="also keep the display awake",
    )
    parser.add_argument(
        "--lid",
        action="store_true",
        help="prevent sleep even with the lid closed (macOS needs sudo; DANGEROUS)",
    )
    parser.add_argument(
        "-w",
        "--wait-pid",
        type=int,
        default=None,
        metavar="PID",
        help="keep awake only while this PID is alive",
    )
    parser.add_argument(
        "--install-hooks",
        action="store_true",
        help="install Cursor user-level hooks for automatic activation",
    )
    parser.add_argument(
        "--uninstall-hooks",
        action="store_true",
        help="remove previously installed Cursor hooks",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="with --install-hooks: overwrite existing heimdallur hook entries",
    )
    parser.add_argument(
        "command",
        nargs=argparse.REMAINDER,
        help="optional `-- <command>`: keep awake only while it runs",
    )
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    if args.install_hooks:
        from .hooks import install_hooks

        try:
            install_hooks(force=args.force)
        except RuntimeError as exc:
            print("heimdallur: %s" % exc, file=sys.stderr)
            return 1
        return 0

    if args.uninstall_hooks:
        from .hooks import uninstall_hooks

        uninstall_hooks()
        return 0

    command: List[str] = list(args.command)
    if command and command[0] == "--":
        command = command[1:]

    if args.lid:
        print(
            "heimdallur: --lid may require sudo and disables sleep entirely; "
            "rollback happens automatically on exit.",
            file=sys.stderr,
        )

    guard = StayAwake(display=args.display, lid=args.lid, wait_pid=args.wait_pid)

    try:
        guard.start()
    except RuntimeError as exc:
        print("heimdallur: %s" % exc, file=sys.stderr)
        return 2

    try:
        if command:
            return subprocess.run(command).returncode

        if args.wait_pid is not None:
            # caffeinate -w already binds lifetime to the PID; just wait on it.
            if guard._proc is not None:
                guard._proc.wait()
            return 0

        _wait_forever()
        return 0
    finally:
        guard.stop()


def _wait_forever() -> None:
    print("heimdallur: staying awake. Press Ctrl+C to stop.", file=sys.stderr)
    stop = signal.sigwait if hasattr(signal, "sigwait") else None
    try:
        if stop is not None:
            stop({signal.SIGINT, signal.SIGTERM})
        else:  # pragma: no cover - fallback for platforms without sigwait
            signal.pause()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
