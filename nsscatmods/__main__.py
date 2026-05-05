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

from nsscatmods.bridge import interrupt_bridge, run_bridge
from nsscatmods.config import default_config_path, load_config
from nsscatmods.gui import run_gui


def probe_serial_port(port_arg: str, baud: int = 38400) -> int:
    """Try to open a COM port several ways; print results to stderr. Returns 0 if any attempt succeeds."""
    import serial

    from nsscatmods.serial_util import normalize_com_url

    n = port_arg.strip()
    paths: list[str] = []
    if sys.platform == "win32":
        nu = normalize_com_url(n)
        paths.append(nu)
        if nu != n:
            paths.append(n)
    else:
        paths.append(n)
    print(f"[NSSCATMods] --probe-port {port_arg!r} — paths {paths}", file=sys.stderr)
    for p in paths:
        for use_exclusive in ([True, False] if sys.platform == "win32" else [False]):
            kw: dict = {
                "port": p,
                "baudrate": baud,
                "timeout": 1.0,
                "bytesize": serial.EIGHTBITS,
                "parity": serial.PARITY_NONE,
                "stopbits": serial.STOPBITS_ONE,
                "rtscts": False,
                "dsrdtr": False,
                "xonxoff": False,
            }
            if sys.platform == "win32" and use_exclusive:
                kw["exclusive"] = True
            label = f"port={p!r} exclusive={use_exclusive}"
            try:
                ser = serial.Serial(**kw)
            except TypeError:
                kw.pop("exclusive", None)
                try:
                    ser = serial.Serial(**kw)
                except Exception as e:
                    print(f"  FAIL  {label} (after TypeError): {e}", file=sys.stderr)
                    continue
            except Exception as e:
                print(f"  FAIL  {label}: {e}", file=sys.stderr)
                continue
            else:
                try:
                    ser.dtr = False
                    ser.rts = False
                except Exception:
                    pass
                ser.close()
                print(f"  OK    {label}", file=sys.stderr)
                return 0
    return 1


def exe_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path.cwd()


async def _run_bridge_with_sigint(cfg, log_base: Path) -> None:
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    writers_interrupt: list = [None, None]

    def _sigint_handler(*_: object) -> None:
        loop.call_soon_threadsafe(interrupt_bridge, stop, writers_interrupt)

    try:
        signal.signal(signal.SIGINT, _sigint_handler)
    except ValueError:
        # e.g. not main thread
        pass
    await run_bridge(cfg, log_base, stop, writers_interrupt)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="NSSCATMods — N1MM ↔ K3 serial bridge")
    parser.add_argument(
        "--config",
        type=Path,
        default=None,
        help="Path to nsscatmods.json (default: nsscatmods.json in cwd / executable directory)",
    )
    parser.add_argument("--no-gui", action="store_true", help="Run bridge from JSON only (no Tkinter)")
    parser.add_argument(
        "--probe-port",
        metavar="PORT",
        default=None,
        help="Diagnostic: try to open PORT (e.g. COM9 or CNCB2); does not load nsscatmods.json",
    )
    args = parser.parse_args(argv)

    if args.probe_port:
        return probe_serial_port(args.probe_port)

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
