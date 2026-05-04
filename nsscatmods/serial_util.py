# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

# Copyright (c) 2026 Mark Bailey

"""Serial port name helpers for Windows."""

from __future__ import annotations

import sys


def normalize_com_url(name: str) -> str:
    """Return a device name suitable for pyserial on Windows.

    Use the ``\\\\.\\COMn`` Win32 device namespace for **every** ``COM`` + digits
    name (not only COM10+). That avoids legacy ``CreateFile`` quirks and matches
    Microsoft’s guidance for reliable serial opens.
    """
    n = name.strip()
    if not n:
        return n
    upper = n.upper()
    if upper.startswith("COM") and upper[3:].isdigit():
        if sys.platform == "win32":
            return "\\\\.\\" + n
        if int(upper[3:]) > 9:
            return "\\\\.\\" + n
    return n
