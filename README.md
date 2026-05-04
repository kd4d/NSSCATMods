# NSSCATMods

Serial **man-in-the-middle** between **N1MM** (via a **COM0COM** virtual COM port) and an **Elecraft K3** on a **physical USB–RS-232** port. **Phase 1** behavior: **transparent pass-through** of framed K3 CAT traffic, optional **message-oriented** logs, optional **`od`-style raw** captures, and a **Tkinter** configuration GUI.

Licensed under the **Mozilla Public License 2.0** — see `LICENSE`.

## Development and provenance

X-Project-AI-Assistance: substantial; human-review=validated

This project was developed with substantial assistance from AI coding tools, with human review, integration, and testing.

Verification of AI-generated logic was performed by the maintainer through manual code review and through functional testing, to the extent the maintainer performed them, toward alignment with project goals and applicable technical standards.

## Documentation

| Document | Purpose |
| :--- | :--- |
| `NOTICE` | Development / provenance (plain text; matches this README **Development and provenance**, including **`X-Project-AI-Assistance:`** line) |
| `Docs/IMPLEMENTATION_PLAN.md` | Full technical spec, framing, capture rules, phases |
| `Docs/Installation_Guide.md` | Python install, COM0COM (refs), Device Manager, N1MM + K3 serial alignment |
| `Docs/USERS_GUIDE.md` | JSON, GUI/CLI usage, capture formats, day-to-day operation |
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

2. Copy `nsscatmods.json.example` to **`nsscatmods.json`** in the directory from which you will run the app (typically the repo root — this is the “executable directory” for a source checkout).

3. Wire COM0COM, N1MM, and the K3 per **`Docs/Installation_Guide.md`**, then edit `nsscatmods.json`: set `virtual_com`, `physical_com`, baud rates, capture flags, and log filenames (all keys are **required**; see `Docs/USERS_GUIDE.md`). **Relative** log paths are resolved from the **directory that contains the active `nsscatmods.json`** (see **`Docs/USERS_GUIDE.md`** §3).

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
  config.py           # Strict JSON schema (version 1)
  framing.py          # K3 semicolon framing + swallow counts
  capture.py          # Message logs + od-style raw writer
  bridge.py           # Asyncio dual relay
  gui.py              # Tkinter UI
  serial_util.py      # Windows COM → ``\\.\`` device path
Docs/
  IMPLEMENTATION_PLAN.md
  USERS_GUIDE.md
nsscatmods.json.example
requirements.txt
LICENSE                 # MPL-2.0 full text
NOTICE                  # Development / provenance (plain text; Layer C disclosure)
```

## Status

**Phase 1** is implemented: connect, GUI, framing, pass-through, capture, swallowed-byte summary on orderly exit. **K3→N1MM frequency substitution** (in-band display for N1MM, JSON band hulls, **§6.6** field table) is specified in `Docs/IMPLEMENTATION_PLAN.md` for later phases; **N1MM→K3** remains pass-through.

## Reference

Elecraft K3 / K3 family programmer’s reference (CAT syntax):  
https://ftp.elecraft.com/K3S/Manuals%20Downloads/archive/K3S&K3&KX3%20Pgmrs%20Ref,%20F2.pdf
