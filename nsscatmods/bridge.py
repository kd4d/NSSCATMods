# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

# Copyright (c) 2026 Mark Bailey

"""Asyncio dual-leg relay: N1MM virtual COM (COM0COM) ↔ K3 physical COM (Phase 1).

Phase 1: transparent pass-through, K3 framing, optional message and raw capture
(IMPLEMENTATION_PLAN.md §10 Phase 1, §8.2). Does not implement §7 automatic reconnect;
on EOF from either leg the bridge stops — restart the application.
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path
from typing import Optional

import serial
import serial_asyncio
from serial.serialutil import SerialException

from nsscatmods.capture import MessageLogWriter, OdWriter, open_optional_message_log, open_optional_od
from nsscatmods.config import AppConfig
from nsscatmods.framing import K3StreamFramer
from nsscatmods.serial_util import normalize_com_url

DIR_N1MM_TO_K3 = "N1MM>K3"
DIR_K3_TO_N1MM = "K3>N1MM"


def _serial_urls_for_open(raw: str) -> list[str]:
    """Windows: try ``\\\\.\\COMn`` then plain ``COMn`` (pyserial/driver differences). Else: raw name."""
    n = raw.strip()
    if not n:
        return []
    if sys.platform != "win32":
        return [n]
    nu = normalize_com_url(n)
    if nu == n:
        return [n]
    return [nu, n]


def _access_denied_hint(port_label: str, raw_name: str) -> str:
    return (
        f"Failed to open {port_label} {raw_name!r}: access denied after all retries. "
        "Run `python -m nsscatmods --probe-port COM9` (with N1MM on/off) to see which process wins. "
        "Exit N1MM fully; Resource Monitor → search COM9. In N1MM Configurer check for a **second** radio row "
        "on the mate port. Try `virtual_com` as the com0com name from `setupc list` (e.g. `CNCB2`) instead of "
        "`COM9`, or swap ends (N1MM on COM9, `virtual_com` COM8). See Docs/Installation_Guide.md §3.3 / §7."
    )


def _is_access_denied(exc: BaseException) -> bool:
    s = str(exc)
    return "Access is denied" in s or "PermissionError" in s


async def _open_serial_exclusive(raw_port: str, baudrate: int) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
    """Open serial: Windows tries ``\\\\.\\COMn`` then plain ``COMn``, each exclusive then non-exclusive."""
    urls = _serial_urls_for_open(raw_port)
    if not urls:
        raise ValueError("empty serial port name")
    last_exc: BaseException | None = None
    exclusive_modes = [True, False] if sys.platform == "win32" else [False]

    for idx, url in enumerate(urls):
        if idx:
            print(
                f"[NSSCATMods] serial open: trying alternate device path {url!r} (prior path denied) …",
                file=sys.stderr,
            )
        for use_exclusive in exclusive_modes:
            # Explicit 8N1 + no HW flow control — matches K3 CAT / N1MM and avoids USB–RS-232
            # adapters that mis-handle default DTR/RTS (common “no response” symptom).
            kwargs: dict[str, object] = {
                "url": url,
                "baudrate": baudrate,
                "bytesize": serial.EIGHTBITS,
                "parity": serial.PARITY_NONE,
                "stopbits": serial.STOPBITS_ONE,
                "rtscts": False,
                "dsrdtr": False,
                "xonxoff": False,
            }
            if sys.platform == "win32" and use_exclusive:
                kwargs["exclusive"] = True
            try:
                return await serial_asyncio.open_serial_connection(**kwargs)
            except TypeError:
                if kwargs.pop("exclusive", None) is not None:
                    print(
                        "[NSSCATMods] serial open: exclusive= not supported by this pyserial build; retrying.",
                        file=sys.stderr,
                    )
                    try:
                        return await serial_asyncio.open_serial_connection(**kwargs)
                    except SerialException as e2:
                        last_exc = e2
                        continue
                raise
            except SerialException as e:
                last_exc = e
                if sys.platform == "win32" and use_exclusive and _is_access_denied(e):
                    print(
                        "[NSSCATMods] serial open: Access denied with exclusive=True — retrying without "
                        "exclusive lock (common with COM0COM when N1MM holds the paired port).",
                        file=sys.stderr,
                    )
                    continue
                if sys.platform == "win32" and not use_exclusive and _is_access_denied(e):
                    break
                raise

    if last_exc is not None:
        raise last_exc
    raise SerialException(f"could not open port {raw_port!r}")


_PHASE1_NO_RECONNECT_MSG = (
    "[NSSCATMods] Serial read returned 0 bytes (EOF) on this leg. "
    "Automatic reconnect (IMPLEMENTATION_PLAN §7) is not implemented in Phase 1 — "
    "restart the application after fixing cabling or software."
)


def print_swallowed_summary(fr_n1mm: K3StreamFramer, fr_k3: K3StreamFramer) -> None:
    print(
        f"Swallowed extraneous bytes — N1MM→K3 leg: {fr_n1mm.swallowed}; "
        f"K3→N1MM leg: {fr_k3.swallowed}",
        file=sys.stderr,
    )


async def _relay(
    reader: asyncio.StreamReader,
    writer: asyncio.StreamWriter,
    framer: K3StreamFramer,
    msg_log: Optional[MessageLogWriter],
    raw_od: Optional[OdWriter],
    direction: str,
    stop: asyncio.Event,
) -> None:
    try:
        while not stop.is_set():
            try:
                data = await asyncio.wait_for(reader.read(4096), timeout=0.25)
            except asyncio.TimeoutError:
                continue
            except asyncio.CancelledError:
                return
            if not data:
                print(f"{_PHASE1_NO_RECONNECT_MSG} ({direction})", file=sys.stderr)
                stop.set()
                return
            if raw_od is not None:
                raw_od.write(data)
            for msg in framer.feed(data):
                if msg_log is not None:
                    msg_log.write(direction, msg)
                writer.write(msg)
                await writer.drain()
    except asyncio.CancelledError:
        return
    except Exception as e:
        print(f"[{direction}] relay error: {e}", file=sys.stderr)
        stop.set()


def _resolve_log_path(log_base: Path, name: str) -> Path:
    p = Path(name)
    return p if p.is_absolute() else (log_base / p)


async def run_bridge(cfg: AppConfig, log_base: Path, stop: asyncio.Event) -> None:
    """Run the dual-leg bridge. *log_base* is the directory for relative capture paths (IMPLEMENTATION_PLAN §4 / USERS_GUIDE)."""
    fr_n1mm = K3StreamFramer("n1mm_to_k3")
    fr_k3 = K3StreamFramer("k3_to_n1mm")

    msg_n = open_optional_message_log(
        _resolve_log_path(log_base, cfg.message_log_n1mm_to_k3), cfg.capture_messages
    )
    msg_k = open_optional_message_log(
        _resolve_log_path(log_base, cfg.message_log_k3_to_n1mm), cfg.capture_messages
    )
    raw_n = open_optional_od(_resolve_log_path(log_base, cfg.raw_log_n1mm_to_k3), cfg.capture_raw_od)
    raw_k = open_optional_od(_resolve_log_path(log_base, cfg.raw_log_k3_to_n1mm), cfg.capture_raw_od)

    r_virt: Optional[asyncio.StreamReader] = None
    w_virt: Optional[asyncio.StreamWriter] = None
    r_phys: Optional[asyncio.StreamReader] = None
    w_phys: Optional[asyncio.StreamWriter] = None
    both_ports_open = False

    try:
        try:
            r_virt, w_virt = await _open_serial_exclusive(cfg.virtual_com, cfg.baud_virtual)
        except SerialException as e:
            if "Access is denied" in str(e) or "PermissionError" in str(e):
                raise RuntimeError(_access_denied_hint("virtual (N1MM / COM0COM) port", cfg.virtual_com)) from e
            raise RuntimeError(f"Failed to open virtual (N1MM / COM0COM) port {cfg.virtual_com!r}: {e}") from e
        except Exception as e:
            raise RuntimeError(f"Failed to open virtual (N1MM / COM0COM) port {cfg.virtual_com!r}: {e}") from e
        try:
            r_phys, w_phys = await _open_serial_exclusive(cfg.physical_com, cfg.baud_physical)
        except SerialException as e:
            w_virt.close()
            try:
                await w_virt.wait_closed()
            except Exception:
                pass
            if "Access is denied" in str(e) or "PermissionError" in str(e):
                raise RuntimeError(_access_denied_hint("physical (K3) port", cfg.physical_com)) from e
            raise RuntimeError(f"Failed to open physical (K3) port {cfg.physical_com!r}: {e}") from e
        except Exception as e:
            w_virt.close()
            try:
                await w_virt.wait_closed()
            except Exception:
                pass
            raise RuntimeError(f"Failed to open physical (K3) port {cfg.physical_com!r}: {e}") from e

        both_ports_open = True
        t_n = asyncio.create_task(
            _relay(r_virt, w_phys, fr_n1mm, msg_n, raw_n, DIR_N1MM_TO_K3, stop),
            name="n1mm_to_k3",
        )
        t_k = asyncio.create_task(
            _relay(r_phys, w_virt, fr_k3, msg_k, raw_k, DIR_K3_TO_N1MM, stop),
            name="k3_to_n1mm",
        )
        _, pending = await asyncio.wait({t_n, t_k}, return_when=asyncio.FIRST_COMPLETED)
        stop.set()
        for t in pending:
            t.cancel()
        await asyncio.gather(t_n, t_k, return_exceptions=True)
    finally:
        stop.set()
        for w in (w_virt, w_phys):
            if w is not None:
                try:
                    w.close()
                    await w.wait_closed()
                except Exception:
                    pass
        for fh in (msg_n, msg_k, raw_n, raw_k):
            if fh is not None:
                try:
                    fh.close()
                except Exception:
                    pass
        if both_ports_open:
            print_swallowed_summary(fr_n1mm, fr_k3)
