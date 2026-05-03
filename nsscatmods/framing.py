# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

# Copyright (c) 2026 Mark Bailey

"""K3-oriented CAT framing: semicolon-terminated messages; swallow extraneous octets."""

from __future__ import annotations

import re
from typing import List

# Elecraft-style ASCII message: 1–3 letters, then printable ASCII / space, ending with ';'
_CAT_LINE = re.compile(rb"^[A-Za-z]{1,3}[\x20-\x7e]*;$")

MAX_MESSAGE_LEN = 512
MAX_BUFFER = 8192


class K3StreamFramer:
    """Independent framer for one serial direction (own buffer, own swallow count)."""

    __slots__ = ("_buf", "swallowed", "leg_name")

    def __init__(self, leg_name: str) -> None:
        self.leg_name = leg_name
        self._buf = bytearray()
        self.swallowed = 0

    def feed(self, chunk: bytes) -> List[bytes]:
        """Append *chunk*, return zero or more complete messages (bytes, including trailing ';')."""
        self._buf.extend(chunk)
        out: List[bytes] = []
        while True:
            self._swallow_leading_junk()
            if not self._buf:
                break
            try:
                semi = self._buf.index(ord(";"))
            except ValueError:
                if len(self._buf) > MAX_BUFFER:
                    n = len(self._buf)
                    self._buf.clear()
                    self.swallowed += n
                break
            candidate = bytes(self._buf[: semi + 1])
            del self._buf[: semi + 1]
            if _valid_cat_message(candidate):
                out.append(candidate)
            else:
                self.swallowed += len(candidate)
        return out

    def _swallow_leading_junk(self) -> None:
        while self._buf and not _is_ascii_letter(self._buf[0]):
            self._buf.pop(0)
            self.swallowed += 1

    def reset(self) -> None:
        if self._buf:
            self.swallowed += len(self._buf)
            self._buf.clear()


def _is_ascii_letter(b: int) -> bool:
    return (65 <= b <= 90) or (97 <= b <= 122)


def _valid_cat_message(msg: bytes) -> bool:
    if len(msg) < 2 or len(msg) > MAX_MESSAGE_LEN:
        return False
    if not msg.endswith(b";"):
        return False
    return _CAT_LINE.fullmatch(msg) is not None
