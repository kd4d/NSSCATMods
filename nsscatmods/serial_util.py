# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

# Copyright (c) 2026 Mark Bailey

"""Serial port name helpers for Windows."""

from __future__ import annotations


def normalize_com_url(name: str) -> str:
    """Return a pyserial URL/device name suitable for COM ports (handles COM10+ on Windows)."""
    n = name.strip()
    if not n:
        return n
    upper = n.upper()
    if upper.startswith("COM") and upper[3:].isdigit():
        if int(upper[3:]) > 9:
            # Win32 device namespace: \\.\COM10 — four leading backslashes in source → two in string, etc.
            return "\\\\.\\" + n
    return n
