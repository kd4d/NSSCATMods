# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

# Copyright (c) 2026 Mark Bailey

"""K3→N1MM frequency substitution (sub-receiver / ``SB1`` mirror only).

CAT field meanings follow **only** the **Elecraft K3/K4 Programmer’s Reference** (PDF).

**Policy:** No substitution when **VFO A** (``FA``) is **already inside** configured
``ham_bands``. When **``SB1``** (sub on), **``FA``** is **out of band**, and **``FB``**
(the listening / sub VFO) is **in band**, replace **``FA``** and the leading **``IF``**
``[f]`` (when it equals ``FA``) with **``FB``’s Hz** only — no mode-based band edges,
no anchor logic, **``FB``** is never rewritten.

If ``FT`` reports transmit on VFO B (``1``), mirroring is disabled so SPLIT semantics
are not overridden.

The bridge updates ``RadioCache`` only from bytes **read from the radio** (K3→N1MM
leg).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional

from nsscatmods.config import AppConfig

_RE_FA = re.compile(rb"^FA(\d{11});$")
_RE_FB = re.compile(rb"^FB(\d{11});$")
_RE_FT = re.compile(rb"^FT([01]);$")
_RE_SB = re.compile(rb"^SB([01]);$")
_RE_IF = re.compile(rb"^IF(\d{11})")


def _hz11(n: int) -> bytes:
    s = f"{int(n):011d}"
    return s.encode("ascii")


@dataclass
class RadioCache:
    """Last ``FA``/``FB`` Hz, ``FT``, ``SB`` from the radio leg."""

    tx_vfo: Optional[int] = None  # from ``FT`` only: 0 = A transmits, 1 = B
    sb_on: Optional[bool] = None
    fa_hz: Optional[int] = None
    fb_hz: Optional[int] = None

    def clear(self) -> None:
        self.tx_vfo = None
        self.sb_on = None
        self.fa_hz = None
        self.fb_hz = None

    def feed_message(self, msg: bytes) -> None:
        m = _RE_FT.match(msg)
        if m:
            self.tx_vfo = int(m.group(1))
            return
        m = _RE_SB.match(msg)
        if m:
            self.sb_on = m.group(1) == b"1"
            return
        m = _RE_FA.match(msg)
        if m:
            self.fa_hz = int(m.group(1))
            return
        m = _RE_FB.match(msg)
        if m:
            self.fb_hz = int(m.group(1))
            return

    def mirror_fa_if_to_sub_fb(self, cfg: AppConfig) -> bool:
        """``SB1``, ``FA`` OOB, ``FB`` IB, and ``FT`` does not force TX on B."""
        if self.sb_on is not True:
            return False
        if self.tx_vfo == 1:
            return False
        if self.fa_hz is None or self.fb_hz is None:
            return False
        if _in_any_band(self.fa_hz, cfg) or not _in_any_band(self.fb_hz, cfg):
            return False
        return True


def _in_any_band(hz: int, cfg: AppConfig) -> bool:
    for b in cfg.ham_bands:
        if b.low_hz <= hz <= b.high_hz:
            return True
    return False


def apply_k3_to_n1mm_substitution(msg: bytes, cache: RadioCache, cfg: AppConfig) -> bytes:
    """Return possibly rewritten *msg* (complete CAT line including ``;``)."""
    if not cfg.substitution_enabled:
        return msg

    mirror = cache.mirror_fa_if_to_sub_fb(cfg)

    m = _RE_FA.match(msg)
    if m:
        hz = int(m.group(1))
        if _in_any_band(hz, cfg):
            return msg
        if mirror and cache.fb_hz is not None:
            return b"FA" + _hz11(cache.fb_hz) + b";"
        return msg

    m = _RE_FB.match(msg)
    if m:
        return msg

    m = _RE_IF.match(msg)
    if m:
        hz = int(m.group(1))
        if cache.fa_hz is not None and _in_any_band(cache.fa_hz, cfg):
            return msg
        if mirror and cache.fa_hz is not None and hz == cache.fa_hz and cache.fb_hz is not None:
            return _RE_IF.sub(b"IF" + _hz11(cache.fb_hz), msg, count=1)
        return msg

    return msg
