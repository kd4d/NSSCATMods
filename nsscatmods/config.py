# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

# Copyright (c) 2026 Mark Bailey

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

CONFIG_FILENAME = "nsscatmods.json"

REQUIRED_KEYS_V1 = frozenset(
    {
        "version",
        "virtual_com",
        "physical_com",
        "baud_virtual",
        "baud_physical",
        "capture_messages",
        "message_log_n1mm_to_k3",
        "message_log_k3_to_n1mm",
        "capture_raw_od",
        "raw_log_n1mm_to_k3",
        "raw_log_k3_to_n1mm",
    }
)


@dataclass(frozen=True, slots=True)
class AppConfig:
    version: int
    virtual_com: str
    physical_com: str
    baud_virtual: int
    baud_physical: int
    capture_messages: bool
    message_log_n1mm_to_k3: str
    message_log_k3_to_n1mm: str
    capture_raw_od: bool
    raw_log_n1mm_to_k3: str
    raw_log_k3_to_n1mm: str


def load_config(path: Path) -> AppConfig:
    if not path.is_file():
        raise FileNotFoundError(f"Config not found: {path}")
    raw = path.read_text(encoding="utf-8")
    try:
        data: Mapping[str, Any] = json.loads(raw)
    except json.JSONDecodeError as e:
        raise ValueError(f"Invalid JSON in {path}: {e}") from e
    if not isinstance(data, dict):
        raise ValueError("Config root must be a JSON object")
    keys = frozenset(data.keys())
    if keys != REQUIRED_KEYS_V1:
        missing = sorted(REQUIRED_KEYS_V1 - keys)
        extra = sorted(keys - REQUIRED_KEYS_V1)
        parts = []
        if missing:
            parts.append(f"missing keys: {missing}")
        if extra:
            parts.append(f"unknown keys: {extra}")
        raise ValueError("Config key set mismatch for version 1: " + "; ".join(parts))
    if data["version"] != 1:
        raise ValueError(f"Unsupported config version: {data['version']!r} (expected 1)")
    for k in (
        "virtual_com",
        "physical_com",
        "message_log_n1mm_to_k3",
        "message_log_k3_to_n1mm",
        "raw_log_n1mm_to_k3",
        "raw_log_k3_to_n1mm",
    ):
        v = data[k]
        if not isinstance(v, str) or not v.strip():
            raise ValueError(f"Invalid non-empty string for {k!r}")
    for k in ("baud_virtual", "baud_physical"):
        v = data[k]
        if not isinstance(v, int) or v <= 0:
            raise ValueError(f"Invalid positive int for {k!r}")
    for k in ("capture_messages", "capture_raw_od"):
        if not isinstance(data[k], bool):
            raise ValueError(f"Invalid boolean for {k!r}")
    return AppConfig(
        version=1,
        virtual_com=str(data["virtual_com"]).strip(),
        physical_com=str(data["physical_com"]).strip(),
        baud_virtual=int(data["baud_virtual"]),
        baud_physical=int(data["baud_physical"]),
        capture_messages=bool(data["capture_messages"]),
        message_log_n1mm_to_k3=str(data["message_log_n1mm_to_k3"]).strip(),
        message_log_k3_to_n1mm=str(data["message_log_k3_to_n1mm"]).strip(),
        capture_raw_od=bool(data["capture_raw_od"]),
        raw_log_n1mm_to_k3=str(data["raw_log_n1mm_to_k3"]).strip(),
        raw_log_k3_to_n1mm=str(data["raw_log_k3_to_n1mm"]).strip(),
    )


def default_config_path(base_dir: Path) -> Path:
    return base_dir / CONFIG_FILENAME
