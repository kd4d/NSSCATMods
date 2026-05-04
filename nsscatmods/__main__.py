# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

# Copyright (c) 2026 Mark Bailey

"""CLI entry: `python -m nsscatmods` or `python -m nsscatmods --no-gui`."""

from __future__ import annotations

import argparse
import asyncio
import signal
import sys
from pathlib import Path

from nsscatmods.bridge import run_bridge
from nsscatmods.config import default_config_path, load_config
from nsscatmods.gui import run_gui


def exe_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path.cwd()


async def _run_bridge_with_sigint(cfg, log_base: Path) -> None:
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()

    def _sigint_handler(*_: object) -> None:
        loop.call_soon_threadsafe(stop.set)

    try:
        signal.signal(signal.SIGINT, _sigint_handler)
    except ValueError:
        # e.g. not main thread
        pass
    await run_bridge(cfg, log_base, stop)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="NSSCATMods — N1MM ↔ K3 serial bridge (Phase 1)")
    parser.add_argument(
        "--config",
        type=Path,
        default=None,
        help="Path to nsscatmods.json (default: nsscatmods.json in cwd / executable directory)",
    )
    parser.add_argument("--no-gui", action="store_true", help="Run bridge from JSON only (no Tkinter)")
    args = parser.parse_args(argv)

    base = exe_dir()
    cfg_path = args.config if args.config is not None else default_config_path(base)
    try:
        cfg = load_config(cfg_path)
    except Exception as e:
        print(f"Config error: {e}", file=sys.stderr)
        return 2

    log_base = cfg_path.resolve().parent

    if args.no_gui:
        try:
            asyncio.run(_run_bridge_with_sigint(cfg, log_base))
        except KeyboardInterrupt:
            pass
        return 0

    run_gui(base)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
