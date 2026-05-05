# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

# Copyright (c) 2026 Mark Bailey

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Sequence, Tuple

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
        "capture_k3_before_sub",
        "message_log_k3_before_sub",
        "capture_raw_od",
        "raw_log_n1mm_to_k3",
        "raw_log_k3_to_n1mm",
    }
)

REQUIRED_KEYS_V2 = REQUIRED_KEYS_V1 | {
    "substitution_enabled",
    "ham_bands",
    "nominal_tx_anchors",
    "anchor_match_half_width_hz",
    "mode_to_low_edge",
    "mode_to_high_edge",
    "physical_reconnect",
    "physical_reconnect_initial_s",
    "physical_reconnect_max_s",
}


@dataclass(frozen=True, slots=True)
class HamBand:
    id: str
    low_hz: int
    high_hz: int


@dataclass(frozen=True, slots=True)
class NominalAnchor:
    anchor_hz: int
    band_id: str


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
    capture_k3_before_sub: bool
    message_log_k3_before_sub: str
    capture_raw_od: bool
    raw_log_n1mm_to_k3: str
    raw_log_k3_to_n1mm: str
    # v2 / substitution + reconnect (defaults for v1 loads)
    substitution_enabled: bool = False
    ham_bands: Tuple[HamBand, ...] = ()
    nominal_tx_anchors: Tuple[NominalAnchor, ...] = ()
    anchor_match_half_width_hz: int = 3000
    mode_to_low_edge: Tuple[str, ...] = ()
    mode_to_high_edge: Tuple[str, ...] = ()
    physical_reconnect: bool = True
    physical_reconnect_initial_s: float = 1.0
    physical_reconnect_max_s: float = 30.0


def _parse_ham_bands(raw: Sequence[Any]) -> Tuple[HamBand, ...]:
    out: list[HamBand] = []
    if not isinstance(raw, list):
        raise ValueError("ham_bands must be a JSON array")
    for i, row in enumerate(raw):
        if not isinstance(row, dict):
            raise ValueError(f"ham_bands[{i}] must be an object")
        if not isinstance(row.get("id"), str) or not row["id"].strip():
            raise ValueError(f"ham_bands[{i}].id must be a non-empty string")
        low = row.get("low_hz")
        high = row.get("high_hz")
        if not isinstance(low, int) or not isinstance(high, int) or low > high:
            raise ValueError(f"ham_bands[{i}] low_hz/high_hz must be ints with low_hz <= high_hz")
        out.append(HamBand(id=row["id"].strip(), low_hz=low, high_hz=high))
    return tuple(out)


def _parse_anchors(raw: Sequence[Any]) -> Tuple[NominalAnchor, ...]:
    out: list[NominalAnchor] = []
    if not isinstance(raw, list):
        raise ValueError("nominal_tx_anchors must be a JSON array")
    for i, row in enumerate(raw):
        if not isinstance(row, dict):
            raise ValueError(f"nominal_tx_anchors[{i}] must be an object")
        hz = row.get("anchor_hz")
        bid = row.get("band_id")
        if not isinstance(hz, int) or not isinstance(bid, str) or not bid.strip():
            raise ValueError(f"nominal_tx_anchors[{i}] needs int anchor_hz and string band_id")
        out.append(NominalAnchor(anchor_hz=hz, band_id=bid.strip()))
    return tuple(out)


def _parse_mode_list(raw: Any, name: str) -> Tuple[str, ...]:
    if not isinstance(raw, list):
        raise ValueError(f"{name} must be a JSON array of strings")
    out: list[str] = []
    for i, x in enumerate(raw):
        if not isinstance(x, str) or len(x) != 1 or not x.isdigit():
            raise ValueError(f"{name}[{i}] must be a single ASCII mode digit string")
        out.append(x)
    return tuple(out)


def load_config(path: Path) -> AppConfig:
    if not path.is_file():
        raise FileNotFoundError(f"Config not found: {path}")
    raw_txt = path.read_text(encoding="utf-8")
    try:
        data: Mapping[str, Any] = json.loads(raw_txt)
    except json.JSONDecodeError as e:
        raise ValueError(f"Invalid JSON in {path}: {e}") from e
    if not isinstance(data, dict):
        raise ValueError("Config root must be a JSON object")
    keys = frozenset(data.keys())
    ver = data.get("version")
    if ver == 1:
        if keys != REQUIRED_KEYS_V1:
            missing = sorted(REQUIRED_KEYS_V1 - keys)
            extra = sorted(keys - REQUIRED_KEYS_V1)
            parts = []
            if missing:
                parts.append(f"missing keys: {missing}")
            if extra:
                parts.append(f"unknown keys: {extra}")
            raise ValueError("Config key set mismatch for version 1: " + "; ".join(parts))
    elif ver == 2:
        if keys != REQUIRED_KEYS_V2:
            missing = sorted(REQUIRED_KEYS_V2 - keys)
            extra = sorted(keys - REQUIRED_KEYS_V2)
            parts = []
            if missing:
                parts.append(f"missing keys: {missing}")
            if extra:
                parts.append(f"unknown keys: {extra}")
            raise ValueError("Config key set mismatch for version 2: " + "; ".join(parts))
    else:
        raise ValueError(f"Unsupported config version: {ver!r} (expected 1 or 2)")

    for k in (
        "virtual_com",
        "physical_com",
        "message_log_n1mm_to_k3",
        "message_log_k3_to_n1mm",
        "message_log_k3_before_sub",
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
    for k in ("capture_messages", "capture_k3_before_sub", "capture_raw_od"):
        if not isinstance(data[k], bool):
            raise ValueError(f"Invalid boolean for {k!r}")

    base = dict(
        version=int(ver),
        virtual_com=str(data["virtual_com"]).strip(),
        physical_com=str(data["physical_com"]).strip(),
        baud_virtual=int(data["baud_virtual"]),
        baud_physical=int(data["baud_physical"]),
        capture_messages=bool(data["capture_messages"]),
        message_log_n1mm_to_k3=str(data["message_log_n1mm_to_k3"]).strip(),
        message_log_k3_to_n1mm=str(data["message_log_k3_to_n1mm"]).strip(),
        capture_k3_before_sub=bool(data["capture_k3_before_sub"]),
        message_log_k3_before_sub=str(data["message_log_k3_before_sub"]).strip(),
        capture_raw_od=bool(data["capture_raw_od"]),
        raw_log_n1mm_to_k3=str(data["raw_log_n1mm_to_k3"]).strip(),
        raw_log_k3_to_n1mm=str(data["raw_log_k3_to_n1mm"]).strip(),
    )

    if ver == 1:
        return AppConfig(**base)

    # version 2
    if not isinstance(data["substitution_enabled"], bool):
        raise ValueError("substitution_enabled must be a boolean")
    hb = _parse_ham_bands(data["ham_bands"])
    if not hb:
        raise ValueError("ham_bands must contain at least one band")
    na = _parse_anchors(data["nominal_tx_anchors"])
    am = data["anchor_match_half_width_hz"]
    if not isinstance(am, int) or am < 0:
        raise ValueError("anchor_match_half_width_hz must be a non-negative int")
    low_e = _parse_mode_list(data["mode_to_low_edge"], "mode_to_low_edge")
    high_e = _parse_mode_list(data["mode_to_high_edge"], "mode_to_high_edge")
    if not low_e and not high_e:
        raise ValueError("at least one of mode_to_low_edge / mode_to_high_edge must be non-empty")
    if not isinstance(data["physical_reconnect"], bool):
        raise ValueError("physical_reconnect must be a boolean")
    ri = data["physical_reconnect_initial_s"]
    rm = data["physical_reconnect_max_s"]
    if not isinstance(ri, (int, float)) or ri <= 0:
        raise ValueError("physical_reconnect_initial_s must be a positive number")
    if not isinstance(rm, (int, float)) or rm < ri:
        raise ValueError("physical_reconnect_max_s must be >= physical_reconnect_initial_s")

    return AppConfig(
        **base,
        substitution_enabled=bool(data["substitution_enabled"]),
        ham_bands=hb,
        nominal_tx_anchors=na,
        anchor_match_half_width_hz=int(am),
        mode_to_low_edge=low_e,
        mode_to_high_edge=high_e,
        physical_reconnect=bool(data["physical_reconnect"]),
        physical_reconnect_initial_s=float(ri),
        physical_reconnect_max_s=float(rm),
    )


def default_config_path(base_dir: Path) -> Path:
    return base_dir / CONFIG_FILENAME
