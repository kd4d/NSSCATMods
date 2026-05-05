# NSSCATMods

Serial **man-in-the-middle** between **N1MM** (via a **COM0COM** virtual COM port) and an **Elecraft K3** on a **physical USB–RS-232** port. The bridge **relays K3-framed CAT** in both directions, with optional **message-oriented** logs, optional **`od`-style raw** captures, and a **Tkinter** configuration GUI.

**Optional (JSON `version` 2):** **K3 → N1MM frequency substitution** so N1MM sees in-band transmit frequencies for band checks, while **N1MM → K3** remains full **pass-through** (split and real TX frequency still reach the radio). **Physical COM reconnect** keeps the virtual leg open and retries the K3 port after a drop when enabled.

## Operational context

Some stations transmit under an **authorization other than the amateur radio service** (for example **United States Navy operating permission** for a specific exercise or frequency plan). **N1MM Logger+** uses CAT-reported frequencies to enforce **amateur** band limits and reduce illegal **amateur** out-of-band transmissions. When the transmitter is **not** operating under amateur rules, those checks can **block or warn incorrectly**.

With **substitution** enabled, NSSCATMods **alters only the K3→N1MM CAT data N1MM sees** so the logger’s **amateur in-band assumptions** are satisfied; the **N1MM→K3** leg is still **pass-through** to the radio. **Actual RF**, station paperwork, and compliance are the operator’s responsibility and must match the **authorization in force**, not the substituted numbers on the N1MM display.

**CAT authority:** K3 command/response structure and field meanings follow **only** the **Elecraft Programmer’s Reference** (PDF below). Other docs describe wiring and project policy, not K3 byte semantics.

Licensed under the **Mozilla Public License 2.0** — see `LICENSE`.

## Development and provenance

X-Project-AI-Assistance: substantial; human-review=validated

This project was developed with substantial assistance from AI coding tools, with human review, integration, and testing.

Verification of AI-generated logic was performed by the maintainer through manual code review and through functional testing, to the extent the maintainer performed them, toward alignment with project goals and applicable technical standards.

## Documentation

| Document | Purpose |
| :--- | :--- |
| `NOTICE` | Development / provenance (plain text; matches this README **Development and provenance**, including **`X-Project-AI-Assistance:`** line) |
| `Docs/IMPLEMENTATION_PLAN.md` | Full technical spec, framing, capture rules, substitution, reconnect |
| `Docs/Installation_Guide.md` | Python install, COM0COM (refs), Device Manager, N1MM + K3 serial alignment |
| `Docs/USERS_GUIDE.md` | JSON (v1 / v2), GUI/CLI usage, capture formats, day-to-day operation |
| `AGENTS.md` | AI / contributor orientation (Miniforge env, rules index) |

## Requirements

- **Windows** (primary target; COM names are Windows-style).
- **Python 3.10+**
- **Miniforge** (or another Python) — on Windows, avoid relying on the Microsoft Store `python` stub; use a known `python.exe` path (see `.cursor/rules/miniforge-python.mdc` and `AGENTS.md`).
- Python packages: `pyserial`, `pyserial-asyncio` (see `requirements.txt`).

## Quick start

1. Create a conda env (recommended name `nsscatmods`) or a venv, then:

   ```powershell
   cd path\to\NSSCATMods
   python -m pip install -r requirements.txt
   ```

2. Copy `nsscatmods.json.example` to **`nsscatmods.json`** in the directory from which you will run the app (typically the repo root — this is the “executable directory” for a source checkout). The example file is **`version` 2**; you may use **`version` 1** with only the core keys if you do not need substitution or explicit reconnect tuning (see **`Docs/USERS_GUIDE.md`** §4).

3. Wire COM0COM, N1MM, and the K3 per **`Docs/Installation_Guide.md`**, then edit `nsscatmods.json`. **Relative** log paths are resolved from the **directory that contains the active `nsscatmods.json`** (see **`Docs/USERS_GUIDE.md`** §3).

4. Run the GUI (default):

   ```powershell
   python -m nsscatmods
   ```

   Or headless from JSON in the current directory:

   ```powershell
   python -m nsscatmods --no-gui
   ```

   Or headless with an explicit config path:

   ```powershell
   python -m nsscatmods --no-gui --config D:\configs\nsscatmods.json
   ```

   Use `Ctrl+C` in the console to stop the headless bridge; stderr prints a **swallowed-byte summary** on normal shutdown after both COM ports opened successfully.

On **Windows**, the bridge requests **exclusive** access to each COM port when the installed **pyserial** build supports it (see **`Docs/Installation_Guide.md`** §7).

## Project layout

```
nsscatmods/           # Python package
  __main__.py         # CLI / launcher
  config.py           # Strict JSON (version 1 and 2)
  framing.py          # K3 semicolon framing + swallow counts
  substitution.py     # Radio cache + K3→N1MM frequency substitution
  capture.py          # Message logs + od-style raw writer
  bridge.py           # Asyncio dual relay + optional reconnect
  gui.py              # Tkinter UI
  serial_util.py      # Windows COM → ``\\.\`` device path
Docs/
  IMPLEMENTATION_PLAN.md
  USERS_GUIDE.md
  Installation_Guide.md
nsscatmods.json.example
requirements.txt
LICENSE                 # MPL-2.0 full text
NOTICE                  # Development / provenance (plain text; Layer C disclosure)
```

## Status

Implemented: **dual-leg asyncio bridge**, **K3 framing**, **pass-through**, **optional capture**, **swallowed-byte summary** on orderly exit, **CLI `--no-gui` / `--config` / `--probe-port`**, **JSON version 1** (COM + capture only) and **version 2** (adds **`ham_bands`**, anchors, mode lists, **`substitution_enabled`**, **`physical_reconnect`**, etc.). **K3→N1MM:** with substitution on, **`SB1`** + **`FA`** out of band + **`FB`** in band mirrors **`FB`** Hz onto **`FA`** / matching leading **`IF`** (no change if **`FA`** is in band; **`FB`** never rewritten; no mode-based band edges). **Physical reconnect** follows **`Docs/IMPLEMENTATION_PLAN.md`** §7. **N1MM→K3** remains pass-through. After a physical-leg drop, the bridge **discards** partial parse buffers and the substitution **cache**.

## Reference

Elecraft K3 / K3 family programmer’s reference (CAT syntax):  
https://ftp.elecraft.com/K3S/Manuals%20Downloads/archive/K3S&K3&KX3%20Pgmrs%20Ref,%20F2.pdf
