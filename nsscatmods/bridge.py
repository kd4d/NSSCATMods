# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

# Copyright (c) 2026 Mark Bailey

"""Asyncio dual-leg relay: N1MM virtual COM (COM0COM) ↔ K3 physical COM.

CAT syntax and semantics follow **only** the **Elecraft Programmer’s Reference** (K3).

Pass-through, K3 framing, optional capture (IMPLEMENTATION_PLAN.md §10, §8.2),
optional K3→N1MM frequency substitution, and physical-leg reconnect (§7). On any
physical-session end or failed physical open (reconnect loop), **partial parse buffers
and the radio substitution cache are discarded** — no queued CAT is re-sent; only bytes
read **after** the new session are forwarded.
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path
from typing import Callable, List, Optional

import serial
import serial_asyncio
from serial.serialutil import SerialException

from nsscatmods.capture import MessageLogWriter, OdWriter, open_optional_message_log, open_optional_od
from nsscatmods.config import AppConfig
from nsscatmods.framing import K3StreamFramer
from nsscatmods.substitution import RadioCache, apply_k3_to_n1mm_substitution
from nsscatmods.serial_util import normalize_com_url

DIR_N1MM_TO_K3 = "N1MM>K3"
DIR_K3_TO_N1MM = "K3>N1MM"
# K3→N1MM bytes as framed from the radio, before optional substitution (same encoding as §8.2.1).
DIR_K3_TO_N1MM_PRE_SUB = "K3>N1MM(raw)"

# Serial drivers (especially on Windows) can stall ``wait_closed()`` indefinitely.
_WAIT_CLOSED_S = 3.0


def interrupt_bridge(
    stop: asyncio.Event,
    writers_for_interrupt: Optional[List[Optional[asyncio.StreamWriter]]],
) -> None:
    """Set *stop* and close serial writers. Intended for ``call_soon_threadsafe`` from SIGINT or GUI stop.

    Relays often block on ``await writer.drain()``; closing the transport completes or errors ``drain``
    so tasks can exit. Safe to call when *writers_for_interrupt* is empty or contains ``None`` entries.
    """
    stop.set()
    if not writers_for_interrupt:
        return
    for w in writers_for_interrupt:
        if w is not None:
            try:
                w.close()
            except Exception:
                pass


async def _await_writer_closed(w: Optional[asyncio.StreamWriter], label: str) -> None:
    if w is None:
        return
    try:
        await asyncio.wait_for(w.wait_closed(), timeout=_WAIT_CLOSED_S)
    except asyncio.TimeoutError:
        print(
            f"[NSSCATMods] wait_closed({label}) timed out after {_WAIT_CLOSED_S}s — continuing shutdown.",
            file=sys.stderr,
        )
    except Exception:
        pass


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
            # Explicit 8N1 + no HW flow control (Elecraft PR serial expectations). DTR/RTS levels are
            # forced inactive in run_bridge via _deassert_dtr_rts (defaults can still assert DTR).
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


def _deassert_dtr_rts(writer: asyncio.StreamWriter, port_label: str) -> None:
    """Drive DTR/RTS inactive after open.

    ``rtscts=False`` / ``dsrdtr=False`` only disables flow control on those lines; pyserial
    may still assert DTR (common on Windows USB–serial). Some CAT interfaces misbehave
    until both are explicitly off.
    """
    transport = writer.transport
    if transport is None:
        return
    ser = transport.get_extra_info("serial") if hasattr(transport, "get_extra_info") else None
    if ser is None:
        ser = getattr(transport, "serial", None)
    if ser is None:
        return
    try:
        ser.dtr = False
        ser.rts = False
    except Exception as e:
        print(f"[NSSCATMods] could not deassert DTR/RTS on {port_label}: {e}", file=sys.stderr)


_VIRT_EOF_MSG = (
    "[NSSCATMods] Serial read returned 0 bytes (EOF) on N1MM→K3 leg (virtual port closed). "
    "Exiting per IMPLEMENTATION_PLAN.md §7."
)
_PHYS_EOF_MSG = (
    "[NSSCATMods] Serial read returned 0 bytes (EOF) on K3→N1MM leg (physical radio port)."
)


def _discard_cat_state_after_physical_leg(
    fr_n1mm: K3StreamFramer,
    fr_k3: K3StreamFramer,
    radio_cache: RadioCache,
) -> None:
    """After a physical COM session ends: drop partial frames and radio cache (no carry-over, no re-send)."""
    fr_n1mm.reset()
    fr_k3.reset()
    radio_cache.clear()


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
    *,
    phys_eof_event: Optional[asyncio.Event] = None,
    radio_cache: Optional[RadioCache] = None,
    out_transform: Optional[Callable[[bytes], bytes]] = None,
    premod_msg_log: Optional[MessageLogWriter] = None,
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
                if direction == DIR_K3_TO_N1MM and phys_eof_event is not None:
                    print(_PHYS_EOF_MSG, file=sys.stderr)
                    phys_eof_event.set()
                    return
                print(_VIRT_EOF_MSG, file=sys.stderr)
                stop.set()
                return
            if raw_od is not None:
                await asyncio.to_thread(raw_od.write, data)
            msgs = list(framer.feed(data))
            if radio_cache is not None:
                for msg in msgs:
                    radio_cache.feed_message(msg)
            for msg in msgs:
                if stop.is_set():
                    return
                if premod_msg_log is not None and direction == DIR_K3_TO_N1MM:
                    await asyncio.to_thread(premod_msg_log.write, DIR_K3_TO_N1MM_PRE_SUB, msg)
                out_msg = out_transform(msg) if out_transform is not None else msg
                writer.write(out_msg)
                await writer.drain()
                if msg_log is not None:
                    await asyncio.to_thread(msg_log.write, direction, out_msg)
    except asyncio.CancelledError:
        return
    except Exception as e:
        print(f"[{direction}] relay error: {e}", file=sys.stderr)
        stop.set()


def _resolve_log_path(log_base: Path, name: str) -> Path:
    p = Path(name)
    return p if p.is_absolute() else (log_base / p)


async def run_bridge(
    cfg: AppConfig,
    log_base: Path,
    stop: asyncio.Event,
    writers_for_interrupt: Optional[List[Optional[asyncio.StreamWriter]]] = None,
) -> None:
    """Run the dual-leg bridge. *log_base* is the directory for relative capture paths (IMPLEMENTATION_PLAN §4 / USERS_GUIDE)."""
    msg_n = open_optional_message_log(
        _resolve_log_path(log_base, cfg.message_log_n1mm_to_k3), cfg.capture_messages
    )
    msg_k = open_optional_message_log(
        _resolve_log_path(log_base, cfg.message_log_k3_to_n1mm), cfg.capture_messages
    )
    msg_k_premod = open_optional_message_log(
        _resolve_log_path(log_base, cfg.message_log_k3_before_sub), cfg.capture_k3_before_sub
    )
    raw_n = open_optional_od(_resolve_log_path(log_base, cfg.raw_log_n1mm_to_k3), cfg.capture_raw_od)
    raw_k = open_optional_od(_resolve_log_path(log_base, cfg.raw_log_k3_to_n1mm), cfg.capture_raw_od)

    r_virt: Optional[asyncio.StreamReader] = None
    w_virt: Optional[asyncio.StreamWriter] = None
    r_phys: Optional[asyncio.StreamReader] = None
    w_phys: Optional[asyncio.StreamWriter] = None
    both_ports_open = False
    radio_cache = RadioCache()
    out_xform: Optional[Callable[[bytes], bytes]] = None
    if cfg.substitution_enabled:
        out_xform = lambda m: apply_k3_to_n1mm_substitution(m, radio_cache, cfg)
        print(
            f"[NSSCATMods] K3→N1MM frequency substitution ENABLED (config version {cfg.version}, "
            f"{len(cfg.ham_bands)} band(s)).",
            file=sys.stderr,
        )
    else:
        print(
            "[NSSCATMods] K3→N1MM frequency substitution DISABLED (substitution_enabled false or "
            "version 1 config): N1MM sees raw radio frequencies. For substitution, use version 2 "
            "JSON as in nsscatmods.json.example (substitution_enabled true and all v2 keys).",
            file=sys.stderr,
        )

    try:
        try:
            r_virt, w_virt = await _open_serial_exclusive(cfg.virtual_com, cfg.baud_virtual)
            if writers_for_interrupt is not None:
                writers_for_interrupt[0] = w_virt
        except SerialException as e:
            if "Access is denied" in str(e) or "PermissionError" in str(e):
                raise RuntimeError(_access_denied_hint("virtual (N1MM / COM0COM) port", cfg.virtual_com)) from e
            raise RuntimeError(f"Failed to open virtual (N1MM / COM0COM) port {cfg.virtual_com!r}: {e}") from e
        except Exception as e:
            raise RuntimeError(f"Failed to open virtual (N1MM / COM0COM) port {cfg.virtual_com!r}: {e}") from e

        _deassert_dtr_rts(w_virt, f"virtual {cfg.virtual_com!r}")

        phys_first_attempt = True
        retry_delay_s = cfg.physical_reconnect_initial_s
        fr_n1mm = K3StreamFramer("n1mm_to_k3")

        while not stop.is_set():
            fr_k3 = K3StreamFramer("k3_to_n1mm")
            phys_eof = asyncio.Event()

            try:
                r_phys, w_phys = await _open_serial_exclusive(cfg.physical_com, cfg.baud_physical)
            except Exception as e:
                if phys_first_attempt:
                    w_virt.close()
                    await _await_writer_closed(w_virt, "virtual (rollback)")
                    if isinstance(e, SerialException) and (
                        "Access is denied" in str(e) or "PermissionError" in str(e)
                    ):
                        raise RuntimeError(_access_denied_hint("physical (K3) port", cfg.physical_com)) from e
                    if isinstance(e, SerialException):
                        raise RuntimeError(f"Failed to open physical (K3) port {cfg.physical_com!r}: {e}") from e
                    raise RuntimeError(f"Failed to open physical (K3) port {cfg.physical_com!r}: {e}") from e
                if not cfg.physical_reconnect or stop.is_set():
                    raise RuntimeError(f"Failed to reopen physical (K3) port {cfg.physical_com!r}: {e}") from e
                print(
                    f"[NSSCATMods] physical port open failed ({e!r}); retry in {retry_delay_s:.1f}s …",
                    file=sys.stderr,
                )
                try:
                    await asyncio.wait_for(stop.wait(), timeout=retry_delay_s)
                except asyncio.TimeoutError:
                    pass
                retry_delay_s = min(cfg.physical_reconnect_max_s, max(retry_delay_s * 2.0, cfg.physical_reconnect_initial_s))
                _discard_cat_state_after_physical_leg(fr_n1mm, fr_k3, radio_cache)
                continue

            phys_first_attempt = False
            both_ports_open = True
            retry_delay_s = cfg.physical_reconnect_initial_s
            if writers_for_interrupt is not None:
                writers_for_interrupt[1] = w_phys
            _deassert_dtr_rts(w_phys, f"physical {cfg.physical_com!r}")

            t_n = asyncio.create_task(
                _relay(
                    r_virt,
                    w_phys,
                    fr_n1mm,
                    msg_n,
                    raw_n,
                    DIR_N1MM_TO_K3,
                    stop,
                ),
                name="n1mm_to_k3",
            )
            t_k = asyncio.create_task(
                _relay(
                    r_phys,
                    w_virt,
                    fr_k3,
                    msg_k,
                    raw_k,
                    DIR_K3_TO_N1MM,
                    stop,
                    phys_eof_event=phys_eof,
                    radio_cache=radio_cache,
                    out_transform=out_xform,
                    premod_msg_log=msg_k_premod,
                ),
                name="k3_to_n1mm",
            )
            done, pending = await asyncio.wait({t_n, t_k}, return_when=asyncio.FIRST_COMPLETED)
            for t in pending:
                t.cancel()
            await asyncio.gather(t_n, t_k, return_exceptions=True)

            for w, label in ((w_phys, "physical (session)"),):
                if w is not None:
                    try:
                        w.close()
                    except Exception:
                        pass
                    await _await_writer_closed(w, label)
            r_phys = None
            w_phys = None
            if writers_for_interrupt is not None and len(writers_for_interrupt) > 1:
                writers_for_interrupt[1] = None

            _discard_cat_state_after_physical_leg(fr_n1mm, fr_k3, radio_cache)

            finished = done.pop()
            if stop.is_set():
                break
            if finished is t_n:
                break
            if phys_eof.is_set() and cfg.physical_reconnect:
                print("[NSSCATMods] Reconnecting physical K3 port after drop…", file=sys.stderr)
                try:
                    await asyncio.wait_for(stop.wait(), timeout=retry_delay_s)
                except asyncio.TimeoutError:
                    pass
                retry_delay_s = min(cfg.physical_reconnect_max_s, max(retry_delay_s * 2.0, cfg.physical_reconnect_initial_s))
                continue
            break

    finally:
        stop.set()
        for w, label in ((w_virt, "virtual"), (w_phys, "physical")):
            if w is not None:
                try:
                    w.close()
                except Exception:
                    pass
                await _await_writer_closed(w, label)
        for fh in (msg_n, msg_k, msg_k_premod, raw_n, raw_k):
            if fh is not None:
                try:
                    await asyncio.to_thread(fh.close)
                except Exception:
                    pass
        if both_ports_open:
            print_swallowed_summary(fr_n1mm, fr_k3)
        if writers_for_interrupt is not None:
            for i in range(len(writers_for_interrupt)):
                writers_for_interrupt[i] = None
