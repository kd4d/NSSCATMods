# NSSCATMods — User’s Guide

This guide covers **installing**, **configuring**, and **running** NSSCATMods: transparent **dual-COM bridge**, optional **logging**, optional **K3→N1MM frequency substitution** and **physical reconnect** (JSON **`version` 2**). Full design detail is in **`Docs/IMPLEMENTATION_PLAN.md`**.

## Operational context

Some stations transmit under an **authorization other than the amateur radio service** (for example **United States Navy operating permission** for a specific exercise or frequency plan). **N1MM Logger+** uses CAT-reported frequencies to enforce **amateur** band limits and reduce illegal **amateur** out-of-band transmissions. When the transmitter is **not** operating under amateur rules, those checks can **block or warn incorrectly**.

With **substitution** enabled, NSSCATMods **alters only the K3→N1MM CAT data N1MM sees** so the logger’s **amateur in-band assumptions** are satisfied; the **N1MM→K3** leg is still **pass-through** to the radio. **Actual RF**, station paperwork, and compliance are the operator’s responsibility and must match the **authorization in force**, not the substituted numbers on the N1MM display.

**Station wiring (COM0COM, Device Manager, N1MM, K3 serial):** see **`Docs/Installation_Guide.md`**.

---

## 1. What you need

- **Windows** PC with two COM devices visible in Device Manager:
  - One **COM0COM virtual port** (or equivalent) used by **N1MM** as if it were the radio.
  - One **USB–RS-232** (or built-in) port connected to the **Elecraft K3** CAT jack.
- **Python 3.10+** and the packages in `requirements.txt` (`pyserial`, `pyserial-asyncio`).
- A copy of **`nsscatmods.json`** in the **current working directory** when you start the app, unless you pass **`--config`** (see §3).

---

## 2. Installation

For **Python / pip**, **COM0COM**, **Device Manager**, **N1MM**, and **K3 RS-232** alignment, follow **`Docs/Installation_Guide.md`**.

Minimal application install:

1. Clone or copy this repository to your machine.
2. Open **PowerShell** or **cmd**, `cd` into the repository root (the folder that contains `nsscatmods\` and `requirements.txt`).
3. Activate your Python environment (for example Miniforge env `nsscatmods`), then:

   ```powershell
   python -m pip install -r requirements.txt
   ```

4. Copy `nsscatmods.json.example` to **`nsscatmods.json`** in the **same directory you will run from** (normally the repo root). Edit values as in §4.

---

## 3. Where `nsscatmods.json` lives

- **Source runs:** NSSCATMods looks for **`nsscatmods.json` in the current working directory** (`Path.cwd()`), i.e. the folder your shell is in when you start `python -m nsscatmods`.
- **Frozen build (future):** the plan is to load from the directory containing the `.exe`.

You may pass an explicit path:

```powershell
python -m nsscatmods --config D:\configs\nsscatmods.json --no-gui
```

**Capture paths:** `message_log_*` and `raw_log_*` strings that are **relative** are resolved against the **directory containing the active config file** (the parent of the path you passed to `--config`, or the cwd for the default `nsscatmods.json`). Use an **absolute** path if you want logs elsewhere.

The Tkinter GUI **Save** button writes to the currently loaded JSON path; **Start bridge** uses that file’s directory for relative log names.

---

## 4. Configuration file (`nsscatmods.json`)

The file must be **valid JSON**. **`version`** must be **`1`** or **`2`**. The key set must match **exactly** what that version allows — **no extra keys**, **no missing keys** — or the loader exits with an error.

### 4.1 Version 1 (bridge + capture only)

Use **`"version": 1`** and **only** the keys in the table below. **Frequency substitution** is **off**. **Physical reconnect** uses internal defaults if you later migrate the file; a v1 file does not list those keys.

| Key | Type | Meaning |
| :--- | :--- | :--- |
| `version` | integer | Must be `1` |
| `virtual_com` | string | COM name for the **COM0COM / N1MM** side (e.g. `COM5`) |
| `physical_com` | string | COM name for the **K3** USB–serial port |
| `baud_virtual` | integer | Baud for the virtual leg (e.g. `38400`) |
| `baud_physical` | integer | Baud for the K3 leg (often the same as virtual) |
| `capture_messages` | boolean | If `true`, write **message-oriented** logs (see §6) |
| `message_log_n1mm_to_k3` | string | Filename for **N1MM → K3** messages (relative to **config file directory**, or absolute) |
| `message_log_k3_to_n1mm` | string | Filename for **K3 → N1MM** messages **after** any substitution (same path rule) |
| `capture_k3_before_sub` | boolean | If `true`, write **K3 → N1MM** complete messages **before** substitution to `message_log_k3_before_sub` |
| `message_log_k3_before_sub` | string | Filename for **pre-substitution** K3→N1MM framed messages (same path rule) |
| `capture_raw_od` | boolean | If `true`, write **`od`-style raw** dumps (see §7) |
| `raw_log_n1mm_to_k3` | string | Raw dump for bytes **N1MM → K3** (relative to config dir or absolute) |
| `raw_log_k3_to_n1mm` | string | Raw dump **K3 → N1MM** (same rule) |

### 4.2 Version 2 (substitution + reconnect)

Use **`"version": 2`**. Include **all** version **1** keys **plus** the keys below (same strict key set as `nsscatmods.json.example`).

| Key | Type | Meaning |
| :--- | :--- | :--- |
| `substitution_enabled` | boolean | If `true`, apply **K3→N1MM** mirror rule below (still requires full v2 key set) |
| `ham_bands` | array | Objects `{ "id", "low_hz", "high_hz" }` — **in-band** test for **VFO A** (`FA`) and **VFO B** (`FB`); no band-edge rewrite |
| `nominal_tx_anchors` | array | Required by the loader (plan §4.5); **not** used by the current mirror-only substitution |
| `anchor_match_half_width_hz` | integer | Required by the loader; **not** used by mirror-only substitution |
| `mode_to_low_edge` | array | Required by the loader; **not** used (no mode-based band edges) |
| `mode_to_high_edge` | array | Required by the loader; **not** used |
| `physical_reconnect` | boolean | If `true`, after **physical** read EOF the bridge **closes only the K3 session**, keeps the **virtual** COM open, and **retries** opening the physical port with backoff |
| `physical_reconnect_initial_s` | number | First backoff delay (seconds); must be **> 0** |
| `physical_reconnect_max_s` | number | Maximum backoff cap; must be **≥** `physical_reconnect_initial_s` |

At least one of **`mode_to_low_edge`** / **`mode_to_high_edge`** must be non-empty (schema). **`ham_bands`** must contain at least one band.

**Substitution (current):** When **`SB1`**, **`FA`** is **outside** any `ham_bands` interval, **`FB`** is **inside** one, and **`FT`** does not report TX on VFO B, **`FA`** and the leading **`IF`** `[f]` (when it matches **`FA`**) are rewritten to **`FB`’s Hz** (listening frequency). If **`FA`** is already in-band, **nothing** is changed. **`FB`** is never rewritten.

**After a physical COM drop (reconnect path):** partial **framing** buffers and the substitution **cache** are **cleared**. Incomplete CAT is **not** flushed later; only **new** bytes read after reopen are relayed.

**Windows:** the program opens `COMn` ports using the `\\.\COMn` device path internally (you still enter `COM5`, `COM9`, etc. in JSON).

### 4.3 Tkinter GUI and version 2

The GUI edits **COM names, bauds, capture toggles, and log paths** (the version **1** field set). If you **load** a **`version` 2** file, **Start bridge** runs it as-is (substitution and reconnect per JSON). **Save JSON** will **not** overwrite a v2 file from Tk fields — it shows a notice to **edit v2 files in a text editor** so substitution/reconnect keys are not stripped.

---

## 5. COM0COM and N1MM wiring (summary)

End-to-end wiring, **COM0COM** install/configure, **N1MM Configurer** steps, **K3** serial menus, and **Device Manager** identification are in **`Docs/Installation_Guide.md`**.

In short: N1MM and NSSCATMods must use the **same** virtual COM leg; NSSCATMods uses the **other** COM for the **USB–RS-232** path to the K3; baud and framing must match the chain.

---

## 6. Message-oriented capture

When `capture_messages` is `true`, each **complete** K3-style message (bytes from a leading letter through the terminating **`;`**) is written as **one line**:

- **Wall-clock timestamp** (ISO 8601 with local offset, millisecond resolution), tab, a **direction** token, tab, then the message encoding.
- **Printable ASCII** including **space (`0x20`)** is written literally.
- Other bytes **inside** the accepted message are written as **`0xhh`** (lowercase hex), **concatenated without spaces** between escapes (see `IMPLEMENTATION_PLAN.md` §8.2.1).

Example direction labels: `N1MM>K3`, `K3>N1MM`.

When **`capture_k3_before_sub`** is `true`, **`message_log_k3_before_sub`** uses direction **`K3>N1MM(raw)`** for the same framed bytes **before** optional substitution; **`message_log_k3_to_n1mm`** remains **post-substitution** when substitution is on.

On the **K3 → N1MM** leg, when **substitution** is enabled, **`message_log_k3_to_n1mm`** records the **post-substitution** bytes N1MM sees. **Raw** dumps (§7) remain **pre-parser / wire-side** for that leg.

Bytes the parser **swallows** as extraneous (not part of a valid message, e.g. stray `CR`/`LF` between messages) **do not** appear in these logs; they appear only in **raw** dumps (§7).

**N1MM shows “radio not connected” but `messages_n1mm_to_k3.log` is busy:** N1MM is sending CAT, but it needs **replies** on the **K3 → N1MM** leg. Open **`messages_k3_to_n1mm.log`**. If it stays **empty** while the N1MM→K3 log fills, the PC is not receiving bytes from **`physical_com`** (wrong COM, cable, K3 CONFIG:RS232 baud ≠ `baud_physical`, or K3 CAT path disabled). Turn on **`capture_raw_od`** to confirm whether **any** octets arrive from the K3 leg.

---

## 7. Raw `od`-style capture

When `capture_raw_od` is `true`, each direction’s **raw byte stream** (everything read from the driver **before** swallowing) is written in an **`od`-style** text format:

- Leading **file offset** (hex), then **space-separated** `xx` hex pairs for each byte, then an ASCII **translation column** (non-printables shown as `.`).
- Offsets, spaces between hex pairs, and line breaks are **file layout only** — they are **not** bytes from the serial line. Only the **hex values** represent on-wire octets.

---

## 8. Swallowed-byte summary

When the bridge stops in a **controlled** way (GUI **Stop**, orderly end of relay tasks, or **`Ctrl+C`** / `SIGINT` while running `--no-gui`), the program prints **one line to stderr** with the counts of **swallowed extraneous bytes** on each leg—**only if both COM ports had opened successfully** (no summary if startup failed before the second port opened). It is **not** printed for every possible failure mode (see `IMPLEMENTATION_PLAN.md` §8.1).

---

## 9. Tkinter GUI

1. Start: `python -m nsscatmods` (no arguments).
2. Fill in **virtual** and **physical** COM names and **baud** values.
3. Choose capture options and log filenames.
4. **Save JSON** writes to the **currently loaded** path (default `nsscatmods.json` in the GUI’s startup directory, or the file chosen with **Load JSON…**), for **`version` 1** files only (see §4.3 for v2).
5. **Start bridge** opens both ports and begins relaying (loads full JSON including v2-only keys).
6. **Stop bridge** signals an orderly shutdown, closes ports and logs, and prints the swallowed-byte summary to **stderr** when both ports had been open (visible if you launched Python from a console).

If the bridge fails to open a port, an error dialog explains the failure.

If **Start bridge** times out waiting for the asyncio loop (for example `asyncio.run` fails before the worker publishes `(loop, stop)`), a **“Bridge did not start”** dialog appears after the worker thread is joined.

**Physical COM drop:** if **`physical_reconnect`** is **`true`** (typical v2 default), stderr logs a short reconnect notice; the **virtual** port stays open. If **`physical_reconnect`** is **`false`**, physical EOF **ends** the bridge session (virtual leg is closed in shutdown).

**N1MM closes the virtual port:** the bridge **exits** after logging (see **`IMPLEMENTATION_PLAN.md` §7**).

---

## 10. Headless mode (`--no-gui`)

```powershell
python -m nsscatmods --no-gui
```

Loads **`nsscatmods.json` from the current working directory** unless you add **`--config`** `path\to\nsscatmods.json`. Runs until **Ctrl+C** or an error. The swallowed-byte summary is printed on **stderr** when the session ends in an orderly way **after both COM ports opened successfully**.

### 10.1 COM port diagnostic (`--probe-port`)

Does **not** read `nsscatmods.json`. Tries several Windows open styles on the name you pass (e.g. `COM9`, or `CNCB2` from `setupc list`):

```powershell
python -m nsscatmods --probe-port COM9
```

Use this when the bridge reports **Access denied** to see whether **any** open succeeds (try with N1MM **closed**, then with N1MM **running**).

---

## 11. Framing

The parser accepts messages matching: **1–3 ASCII letters**, then **printable ASCII / space**, ending with **`;`**, per the **Elecraft Programmer’s Reference** message style. Extremely unusual traffic outside that pattern may be treated as garbage and counted as **swallowed** or dropped during resync — use **raw** logs to diagnose.

---

## 12. Support files

- `nsscatmods.json.example` — **version 2** template (substitution + reconnect).
- `Docs/IMPLEMENTATION_PLAN.md` — full design including **§6** substitution and **§7** reconnect.
