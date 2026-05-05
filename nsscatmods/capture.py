# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

# Copyright (c) 2026 Mark Bailey

"""Message-oriented logs and optional od-style raw dumps."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import BinaryIO, Optional, TextIO


def encode_message_for_log(msg: bytes) -> str:
    """Printable ASCII (including space) literally; other bytes as 0xhh (lowercase, concatenated)."""
    parts: list[str] = []
    for c in msg:
        if c == 0x20 or (0x21 <= c <= 0x7E):
            parts.append(chr(c))
        else:
            parts.append(f"0x{c:02x}")
    return "".join(parts)


def _wall_timestamp() -> str:
    """Local wall time with offset, millisecond resolution (for message logs)."""
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="milliseconds")


class MessageLogWriter:
    __slots__ = ("_f",)

    def __init__(self, path: Path) -> None:
        self._f: TextIO = path.open("w", encoding="utf-8", newline="\n")

    def write(self, direction: str, msg: bytes) -> None:
        line = f"{_wall_timestamp()}\t{direction}\t{encode_message_for_log(msg)}\n"
        self._f.write(line)
        self._f.flush()

    def close(self) -> None:
        self._f.close()


class OdWriter:
    """od-style: offset, space-separated hex pairs, ASCII column (layout only; not on-wire)."""

    __slots__ = ("_f", "_line", "_offset", "_bytes_per_line")

    def __init__(self, path: Path, bytes_per_line: int = 16) -> None:
        self._f: BinaryIO = path.open("wb")
        self._line = bytearray()
        self._offset = 0
        self._bytes_per_line = bytes_per_line

    def write(self, data: bytes) -> None:
        self._line.extend(data)
        while len(self._line) >= self._bytes_per_line:
            chunk = self._line[: self._bytes_per_line]
            del self._line[: self._bytes_per_line]
            self._flush_line(bytes(chunk))

    def _flush_line(self, chunk: bytes) -> None:
        hexpart = " ".join(f"{b:02x}" for b in chunk)
        asc = "".join(chr(b) if 32 <= b < 127 else "." for b in chunk)
        line = f"{self._offset:06x}  {hexpart}  |{asc}|\n"
        self._f.write(line.encode("ascii", errors="replace"))
        self._offset += len(chunk)

    def close(self) -> None:
        if self._line:
            self._flush_line(bytes(self._line))
            self._line.clear()
        self._f.close()


def open_optional_message_log(path: Path, enabled: bool) -> Optional[MessageLogWriter]:
    if not enabled:
        return None
    return MessageLogWriter(path)


def open_optional_od(path: Path, enabled: bool) -> Optional[OdWriter]:
    if not enabled:
        return None
    return OdWriter(path)
