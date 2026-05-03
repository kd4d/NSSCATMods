# NSSCATMods — Implementation Plan

This document captures the agreed design from requirements discussions. It is the authoritative checklist for implementation until superseded.

---

## 1. Purpose and context

- **Goal:** Participate in the **Armed Forces Day Cross-Band Communications Test** with the **physical radio** on **split** (transmit outside amateur allocations, receive inside them), while **N1MM** remains configured as if it were talking to that radio normally.
- **N1MM limitation:** N1MM refuses or fights operation when it believes transmit is outside amateur bands.
- **Approach:** A **serial man-in-the-middle** between N1MM and the rig. N1MM uses a **COM0COM virtual port**; NSSCATMods bridges that leg to the **real USB–RS-232 COM port**. The **radio is configured on the front panel** (including memories). CAT is **not** used to set cross-band split or military TX frequency through this bridge.
- **NSSCATMods role:** (a) **Drop or alter** selected **N1MM → radio** messages so the rig is not driven by N1MM into forbidden states; (b) **Rewrite** selected **radio → N1MM** messages so N1MM sees **fiction**: non-split, VFO-A-centric, **in-band** frequency for its band logic, with **mode** matching **actual transmit mode** on the rig.

---

## 2. License and distribution

- **License:** Mozilla Public License 2.0 (MPL-2.0), with `LICENSE` file and per-file headers as required by MPL.
- **Distribution:** No installer for now; runnable from source or a future frozen build. **Configuration file** lives beside the executable (see §7).

---

## 3. Architecture

### 3.1 Process and concurrency

- **One OS process.**
- **Two independent asyncio pipelines:**
  - **Pipeline A:** N1MM (virtual COM) → parse/buffer → classify → drop or forward → write radio (physical COM).
  - **Pipeline B:** Radio (physical COM) → parse/buffer → classify → fiction rewrite or forward or drop → write N1MM (virtual COM).
- **No shared mutable state** between pipelines except deliberately shared **code** and process-wide services (e.g. minimal metadata logging, optional capture file handles opened once).
- **Do not** share **parse buffers**, parser state machines, or framing state between the two pipelines.
- **Bad pattern (explicitly rejected):** one global parser, one shared buffer, or a coarse lock that blocks one direction while handling the other.

### 3.2 Serial I/O

- **Non-blocking / asyncio** reads on both ports; **never** block the event loop on indefinite blocking reads.
- **Buffer** incoming bytes until a **complete** message is recognized, or until **drop + resync** rules fire (K3-specific).
- **Writes:** emit **one complete message at a time** per serial TX stream; finish writing **all bytes** of that message before starting the next message on that same stream.
- **Duplex:** Full duplex at 9600 / 38400 (or configured baud). N1MM may send while responses are arriving; pipelines stay independent.

### 3.3 Framing (K3, first release)

- Message definition and framing are **radio-dependent** (K3 first). Follow the **Elecraft Programmer’s Reference** (K3/K3S family), e.g.:  
  `https://ftp.elecraft.com/K3S/Manuals%20Downloads/archive/K3S&K3&KX3%20Pgmrs%20Ref,%20F2.pdf`
- **Terminator in the manual:** The reference defines SET/GET/RSP syntax with a **terminating semicolon (`;`)** as part of the command/response (e.g. “SET commands use … a terminating semicolon”). That **`;` is the CAT-level message terminator** for framing in this project.
- **Extraneous bytes (not part of Elecraft message grammar):** Any octet that **does not** belong to the **in-progress or completed** K3 message under the parser’s rules (including **`\\r`**, **`\\n`**, or any other junk **outside** a valid message) is **swallowed**: **discarded** from message assembly and **does not** appear in **message-oriented** logs (§8.2.1). Treat these as **likely line/link errors** unless proven otherwise. **Do not** assume particular extra bytes exist in real traffic — use **raw** capture (§8.2.2) to see whether they occur. Maintain a **running count** of swallowed bytes **per serial leg** (N1MM→K3 parser vs K3→N1MM parser) for §8.1.
- **Raw capture:** The **`od`-style** stream logs **every octet** as received on the wire **before** the parser removes extraneous bytes from the CAT message path, so swallowed bytes are still visible in hex.
- **Complete messages only** toward classification and fiction logic.
- **Partial message** then **new valid start** or **malformed** data: **drop** consumed bytes and **resync** to the next **valid** message (radio-specific rules).
- **Phase 1** must include **working framing** before any capture that claims to be “per message.”

---

## 4. Configuration (strict JSON)

### 4.1 Location and strictness

- **Path:** Fixed filename in the **executable directory** (directory containing the runnable: script root when running from source, or frozen app directory when packaged).
- **Strict JSON:** Required keys and `version` must match what this build supports. **No silent defaults** for required operational fields (ports, bauds, capture options, flags). Missing key, wrong type, incompatible `version`, or invalid value → **log error to CLI and exit** (non-zero).
- **Unknown keys:** Reject (fail load) unless a future version explicitly allows forward compatibility.

### 4.2 Ports and exclusivity

- JSON specifies **virtual COM** (N1MM side) and **physical COM** (radio side), and **baud rates** for each (do **not** read baud from OS).
- Program requires **exclusive** access to both ports. If either port cannot be opened exclusively → **error to CLI and exit** (no startup retry for “in use”).

### 4.3 Configurable message lists (stable identifiers)

- **From Phase 2 onward:** two lists (or equivalent structure), **maintainable without code changes** where possible:
  - **N1MM → radio:** identifiers for messages to **drop** or **modify** (initially: split-related, frequency change, mode set, VFO select — exact Elecraft command types from PDF + project table).
  - **Radio → N1MM:** identifiers for messages to **modify** (fiction) or **drop** under narrow rules (see §6.3).
- Use **stable string identifiers** aligned with CAT types (`IF`, `FA`, `FB`, `MD`, `SP`, …), not ad-hoc regex as the primary key.
- **Phase 1** does not apply these lists; traffic is **pass-through** only (see §10).

---

## 5. Runtime modes: GUI and CLI

- **GUI:** **Tkinter** — **COM0COM virtual port** (N1MM side), **physical COM** (K3 side), **baud rate for each port** (independently configurable; often the same value), save/load strict JSON beside executable, **start/stop** bridge.
- **CLI:** Argument(s) to **skip GUI** and run from JSON only (may land in the same phase as strict headless operation or immediately after Phase 1 — see §10).
- **Operator model:** Normal use from a **Windows console** session when not using GUI-only flows: metadata logging, **Ctrl+C** to abort. **Not** a Windows service / fully headless design.

---

## 6. Behavioral rules (K3 only; from Phase 2 onward)

**Phase 1** runs a **transparent** bridge (no drops, no fiction). The rules in §6.1–§6.4 apply once drop/fiction handling is implemented.

### 6.1 N1MM → radio

- Messages matching the **drop/modify list** (e.g. enter/configure **split**, change **TX/RX frequency**, set **mode**, **VFO select**) are **not forwarded** to the radio (exact set maintained in JSON + code validation).
- All other **complete, valid** messages are **forwarded unchanged**.
- **No synthetic replies** to N1MM for dropped commands (N1MM owns timeouts / retry behavior).

### 6.2 Radio → N1MM — fiction

- **Goal:** N1MM always sees the rig **not in split**, **VFO A** as the logical carrier for both TX and RX for its checks, and a **frequency inside** the amateur segments below. **Mode** in fiction matches **actual transmit mode** on the rig (see §6.4).
- **Fiction frequency source (dynamic, not from JSON):**
  - Parse **actual** VFO frequencies from **radio-sourced** traffic (before fiction), using **FA** / **FB** and **`IF`** field `[f]` per PDF definitions as applicable.
  - Define **“in ham band”** as frequency in the **fully inclusive** unions of CW + SSB segments (Region 2–style per operator specification):

| Band | CW (kHz) | SSB (kHz) | Union for “in band” (Hz) |
|------|-----------|-----------|---------------------------|
| 80 | 3500–3600 | 3600–4000 | 3_500_000 – 4_000_000 |
| 40 | 7000–7125 | 7125–7300 | 7_000_000 – 7_300_000 |
| 20 | 14000–14150 | 14150–14350 | 14_000_000 – 14_350_000 |
| 15 | 21000–21200 | 21200–21450 | 21_000_000 – 21_450_000 |

  - **60 m:** **Out of scope** for this program (no special handling required).
  - Choose the frequency for fiction: if **VFO A** is in the union, use **A**; else if **VFO B** is in the union, use **B**; if **both** in union, use **VFO A**.
  - Rewrite listed **radio → N1MM** message types so N1MM sees that frequency on **VFO A**, **not split**, consistent fields across related responses (`IF`, `FA`, `FB`, etc. — per list).

### 6.3 Radio → N1MM — when to drop

- **Recommendation (adopted):** Drop **only** message types that **carry fiction frequency** (types on the **radio → N1MM** modify list that include frequency for N1MM’s purposes, e.g. `IF`, `FA`, `FB`, …) when **no** VFO frequency lies in the **in-band union** above.
- **Do not** drop unrelated traffic (e.g. identifiers that do not carry that fiction), so N1MM still receives `ID`, metering, etc., when possible.

### 6.4 Transmit mode for fiction (K3)

- **IF** response format (from Programmer’s Reference):  
  `IF[f]*****+yyyyrx*00tmvspbd1*;`  
  where **`m`** = operating mode (MD encoding), **`t`** = TX vs RX, **`p`** = split, **`v`** = RX VFO select, **`[f]`** = 11-digit operating frequency (RIT/XIT excluded).
- **`IF.m` alone is insufficient** in all split/RX states; derive **transmit mode** for fiction as:
  - Maintain a **cache** updated from **parsed radio-sourced** messages: **`MD` / `MD$`** (VFO A vs B mode), **`FT` / `FR`** (or their responses) for **which VFO transmits**, **`SP` / `IF.p`** for split.
  - **Split off:** use **`MD`** (single-VFO path); **`IF.m`** should align in practice — optional cross-check during development.
  - **Split on:** **TX mode = `MD` if TX VFO is A, else `MD$` if TX VFO is B`**. If still unknown, use **`IF.m` while `IF.t == 1`** (on-air) as fallback; otherwise **last known TX mode** or align with drop policy for fiction-bearing types only.
- Apply derived mode when rewriting fiction fields in **`IF`** and any other listed types that expose mode to N1MM.

### 6.5 Reference: Elecraft `IF` fields (implementation detail)

- `[f]` — 11-digit frequency; spaces as specified; RIT/XIT sign and offset; `r`, `x`; **`t`** TX/RX; **`m`** mode; **`v`** RX VFO A/B; **`s`** scan; **`p`** split; extended `b`, `d`; trailing compatibility fields per PDF.

---

## 7. Reconnect and lifecycle

- **Physical COM drops:** **Close** the N1MM (virtual) side; **keep NSSCATMods running**; **retry** opening the physical port as N1MM reconnects on the virtual side.
- **N1MM closes virtual port:** Log to CLI and **exit** cleanly.
- **Startup port failure:** Exit with error (§4.2).

---

## 8. Logging and capture

### 8.1 CLI metadata

- **Windows console:** Human-oriented **metadata only** (state changes, errors, connect/disconnect). **No** full payload logging to console by default.
- **Swallowed-byte summary (normal exit only):** On **controlled session shutdown**, print **one metadata line** to the CLI reporting the **counts of extraneous bytes swallowed** during that session (e.g. separate totals for the **N1MM→K3** leg and the **K3→N1MM** leg). **Controlled shutdown** includes: operator **Ctrl+C** (`SIGINT`), **Stop** from the Tkinter GUI, and other **orderly application exit** after the bridge has run (including exit after **N1MM closes the virtual port** per §7 when the process exits cleanly). **Not required** on every failure path (e.g. immediate **startup/config/port-open** failure, **unhandled exceptions**, **`SIGKILL`**, or other abrupt termination): do not burden those paths with emitting this summary unless trivially free.

### 8.2 Session capture

Capture is **two independent requirements** (different purposes, different formatting rules). **Neither** uses wall-clock timestamps.

#### 8.2.1 Message-oriented capture (complete K3 CAT messages)

- **When:** After **K3 framing** (§3.3), **Phase 1** and later as needed.
- **What:** One **logical record per complete message** in each direction (N1MM→K3 **commands**, K3→N1MM **status/responses**), plus a **direction** discriminator (exact line format fixed in code).
- **Encoding rules (not the same as `od`-style hex dumps):** Each record is the **accepted message byte sequence only** (extraneous wire bytes were removed by the parser per §3.3 and are **not** duplicated here).
  - **Printable ASCII** includes **space (`0x20`)** — emit the literal character.
  - Any byte **inside that accepted sequence** that is **not** printable ASCII is written as **`0x`** + **two lowercase** hex digits (`0-9a-f`). **Do not** insert **ASCII spaces** (or other separators) **between** successive `0xhh` escapes in the same record — e.g. avoid `0x1b 0x1b` (two tokens separated by a space); use `0x1b0x1b` instead so a line cannot be misread as “how many spaces between hex groups?” **Underscores** are **not** part of the specified output format. This rule is about **message-log encoding only**; it is unrelated to Elecraft’s **`;`** terminator (which already ends the CAT message on the wire).
- **Purpose:** Corpus for choosing **stable identifiers** and field-level edits (§4.3 / §6).

#### 8.2.2 Raw binary capture (`od`-style; all octets on the wire)

- **When:** Optional flag (CLI/GUI); **two files** (one per **direction** through the bridge: bytes from N1MM toward K3, bytes from K3 toward N1MM).
- **What:** **Every octet** read from the serial driver on that leg is appended to the dump — **before** the parser drops extraneous bytes from the CAT path. So **`;`**, spaces inside real traffic, **and any swallowed junk** (e.g. `\\r` / `\\n` if they appear) all show up here. This is the **continuous raw stream** for that direction. **Wire fidelity:** the dump’s **payload** is **all bytes from the wire, nothing else** — **no** invented octets and **no** characters (including **`_`**) presented **as if** they were received from serial when they were not. Each fixed-width **hex pair** in the data columns maps **1:1** to one received byte.
- **Format:** **`od`-style** human-readable dump: offset from **start of that file**, fixed-width **hex** for each byte (leading zeros), and a **translation column** of printable characters (classic `od -Ax -tx1 -c` spirit). Offsets, column gaps, and **line breaks** are **file layout only** — they are **not** serial bytes. **Note:** In typical `od -c` output, **space** may be shown differently from how the **message log** (§8.2.1) shows a literal space inside CAT text — that is acceptable; the **hex columns are authoritative** for raw files.
- **Post–Phase 1:** If fiction is enabled, define whether raw logs are **pre-fiction**, **post-fiction**, or both on the N1MM-bound leg; Phase 1 is pass-through, so raw bytes **toward N1MM** are exactly what the K3 sent.

### 8.3 Purpose of capture

- **Phase 1:** Build a **corpus** of real N1MM↔K3 exchanges to lock **stable identifiers** and field-level edits for §4.3 / §6.
- **Later:** Regression and parser tuning when drop/fiction lists change.

---

## 9. Radio scope

- **Supported radio:** **Elecraft K3** only. Command and response formats follow the **Elecraft Programmer’s Reference** (PDF URL in §3.3). No second-radio profiles or alternate framing stacks in this repository unless the product direction changes.

---

## 10. Implementation phases

### Phase 1 (first deliverable — connect, GUI, frame, pass-through, capture)

Goal: run between **N1MM (COM0COM virtual port)** and the **K3 (physical USB–RS-232)**, with operator-friendly setup and **representative CAT traffic** recorded for later message-level design.

1. **Project skeleton:** Python package layout, `requirements.txt`, MPL `LICENSE`, entrypoint, basic metadata logging to the console.
2. **Tkinter configuration GUI:** Choose **virtual COM** (COM0COM side used by N1MM), **physical COM** (K3), **baud rate for each port**; **save/load** strict JSON beside the executable (fixed filename); **Start / Stop** the bridge.
3. **Asyncio dual serial bridge:** **Exclusive** opens on both ports; failure → error and exit (§4.2). **Two independent pipelines** (§3.1); **no shared** parse buffers between them.
4. **K3 framing (required in Phase 1):** Buffer incoming bytes on each leg; recognize **complete K3 CAT messages**; **drop + resync** on malformed / partial-then-new-start per §3.3. **Writes:** one complete message at a time per TX stream (§3.2).
5. **Transparent pass-through:** Forward every **valid complete** message unchanged in both directions (no §6 drop/fiction yet).
6. **Capture for analysis:**
   - **Message capture (required):** per **§8.2.1** — each **complete command** (N1MM→K3) and **complete response/status** (K3→N1MM), with non-printables as **`0xhh`** (lowercase, **no** space-delimited hex inside a record).
   - **Raw `od`-style capture (optional):** per **§8.2.2** — CLI or GUI flag enables **two** files logging **all octets** on each leg.
7. **CLI (minimal for Phase 1):** Enough to run with a known JSON path if desired (e.g. for testing without clicking Tk); full **`--no-gui`** parity with GUI can ship in Phase 1 or at the start of Phase 2.

### Phase 2 and beyond

- **Strict config + headless path:** Finalize CLI (`--no-gui`, capture toggles), reconnect behavior (§7) if not already done.
- **N1MM → radio:** Apply **drop** list by stable identifiers (§4.3, §6.1); metadata log drops only.
- **Radio-side cache:** Parse and cache `FA` / `FB` / `IF` / `MD` / `MD$` / `FR` / `FT` / `SP` (as present) for fiction and TX mode (§6.4).
- **Radio → N1MM:** Apply **fiction** (§6.2) and **targeted drops** (§6.3).
- **Docs:** COM0COM wiring, N1MM port setup, JSON schema, identifier tables, Elecraft PDF link.

---

## 11. Out of scope

- **Non-K3 radios** (no alternate CAT stacks in-repo).
- 60-meter band logic (fiction band unions).
- Windows installer / MSI.
- Synthetic ACKs or full radio emulation.
- Changing N1MM’s configured radio “family” away from the physical K3 protocol.

---

## 12. Open items for later revisions

- **Optional:** K3 **radio emulator** or scripted fixture for automated tests.
- **Capture rotation / size limits** if sessions become unwieldy.

---

## 13. Document history

- Aggregates requirements and decisions from NSSCATMods planning threads through the agreed “drop only fiction-frequency-bearing types when no ham VFO” rule and K3 `IF` / TX-mode approach.
- **Revision:** K3-only scope; **Phase 1** redefined as GUI + dual COM + K3 framing + pass-through + **message-level capture** (plus optional `od`-style raw) for protocol corpus collection before drop/fiction work.
- **Revision:** §8.2 split into **message-oriented** vs **`od`-style raw** requirements; raw logs **all bytes**; message log uses **`0xhh`** (lowercase, not space-delimited) for non-printables inside accepted messages.
- **Revision:** §3.3 / §8.2 — **extraneous** wire bytes **swallowed** by the parser (not part of Elecraft message structure); they appear **only** in raw dumps, not message logs. **Do not** assume specific junk bytes exist until raw captures show them.
- **Revision:** §8.1 — on **normal exit**, emit **swallowed-byte counts** per leg to CLI; omit on most error/abort paths (not exhaustive).
