# NSSCATMods — Implementation Plan

This document captures the agreed design from requirements discussions. It is the authoritative checklist for implementation until superseded.

---

## 1. Purpose and context

### 1.1 Goal

- **Operational goal:** Support **cross-band / split** operation (e.g. **Armed Forces Day Cross-Band Test**) where the **physical K3** may **transmit** outside U.S. amateur allocations while **receiving** inside them, with **N1MM Logger+** on a **COM0COM virtual serial** path behaving as if it were connected to a normal in-band K3 for **band-gating** purposes.

### 1.2 N1MM limitation (problem)

- **N1MM** applies its own **band checks** before it will key the radio. If it believes **transmit frequency** is outside **amateur bands**, it may **refuse to start transmission** even when the operator and station have legally configured the rig for the event.

### 1.3 Approach (bridge)

- **Serial MITM:** N1MM ↔ **virtual COM** ↔ **NSSCATMods** ↔ **physical COM** ↔ **K3**.
- **N1MM → K3:** **Transparent pass-through** of every **valid, complete** CAT message (split, frequency, mode, VFO, etc.). **CAT may** configure **split** and **TX frequency** on the radio through the bridge when the operator and regulations allow it.
- **K3 → N1MM:** **Parse** radio-originated CAT. For fields **listed in §6.6** that carry **transmit frequency** or the **frequency of the VFO currently used for transmit**, if the numeric frequency is **outside** the **union** of configured **amateur band intervals** (§4.4), **replace** it with a substitute **inside** that union (§6.3). **No** extra synthetic responses are added—only bytes on **existing** messages are changed.
- **Mode display:** **Do not** rewrite **`MD`**, **`IF.m`**, or any other **mode** field in outgoing traffic. **Mode** from the radio is used **only** to choose **low vs high band edge** for substitution (§6.3), via **JSON** mapping of Elecraft mode codes.

### 1.4 Design rationale (why requirements changed)

| Earlier plan | Change and reason |
|--------------|-------------------|
| **Drop** selected **N1MM → K3** messages | Operators need **full CAT** from N1MM to the K3 (split, TX/RX frequency, mode, VFO). Dropping those commands removed essential logger control. |
| **“Fiction”**: non-split, **VFO-A-centric**, consistent rewrites across `IF` / `FA` / `FB`, implied **mode** alignment for N1MM | We only need to satisfy **N1MM’s transmit band check**, not a full alternate radio state. **Mode rewriting** was dropped to avoid misrepresenting the rig to N1MM. |
| **In-band** = union of **separate CW and SSB sub-segments** per band | Replaced by **one inclusive `[low_hz, high_hz]` per band** in JSON. **No** “CW allocation vs phone allocation” logic—only **inside vs outside** the configured hull. **Which band** supplies substitution edges when `f` is out-of-band uses **`nominal_tx_anchors`** with **±3 kHz** matching (§4.5), so **CW vs phone nominal TX** (small kHz offset, same channel) both map to the **same** `band_id`. |
| **60 m out of scope** | **60 m is in scope:** **5_332_000 … 5_405_000 Hz** (5332–5405 kHz), same pattern as other bands (values live in JSON). |
| **Rewrite every possible frequency field** | **Only** fields in **§6.6** (normative) plus **PDF-backed** conditions. Undocumented or speculative fields are **not** modified. |
| **Corpus-first discovery** of message types | **Spec-first:** this document + **Elecraft Programmer’s Reference** define what to touch; captures (§8) support **verification**, not ad-hoc guessing. |

### 1.5 NSSCATMods role (concise)

- **Pipeline A:** N1MM → parse/buffer → **forward** → K3 (no policy drops).
- **Pipeline B:** K3 → parse/buffer → update **cache** → **frequency substitution** (§6) → N1MM.

---

## 2. License and distribution

- **License:** Mozilla Public License 2.0 (MPL-2.0), with `LICENSE` file and per-file headers as required by MPL.
- **Distribution:** No installer for now; runnable from source or a future frozen build. **Configuration file** lives beside the executable (see §7).

---

## 3. Architecture

### 3.1 Process and concurrency

- **One OS process.**
- **Two independent asyncio pipelines:**
  - **Pipeline A:** N1MM (virtual COM) → parse/buffer → forward → write radio (physical COM).
  - **Pipeline B:** Radio (physical COM) → parse/buffer → classify → frequency substitution or forward → write N1MM (virtual COM).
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
- **Complete messages only** toward classification and **K3→N1MM frequency substitution** (Phase 2+).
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

### 4.3 Frequency substitution (Phase 2+)

- **Normative field list:** Which CAT types and subfields may be rewritten is fixed in **§6.6** and the **Elecraft Programmer’s Reference**; code must match the spec, not ad-hoc regex as the authority.
- **N1MM → K3:** No separate “drop list.” **Pass-through** only.

### 4.4 Amateur band hulls (JSON; no magic numbers in code)

- **Bands in use for this product:** **80 m, 60 m, 40 m, 20 m** only (no 15 m / WARC / etc. unless the spec and JSON are extended later).
- **Each band** is exactly **one** inclusive interval `[low_hz, high_hz]`, stored in **`nsscatmods.json`** (or a JSON fragment included by reference—same strictness rules as §4.1).
- **60 m default** (overridable in JSON): **5_332_000 Hz** through **5_405_000 Hz** (5332–5405 kHz).
- **80 / 40 / 20 m** limits are **operator-supplied** in JSON for the station’s **license class and region**; the implementation **must not** hard-code those numbers.
- **“In band”** for substitution decisions: frequency `f` is in-band iff it lies in **any** configured interval (closed bounds as defined in JSON schema).
- **Phase 1** ignores this section; traffic is pass-through (see §10).

### 4.5 Nominal transmit frequency → band association (JSON)

**Why:** Cross-band **nominal transmit** frequencies (CW vs LSB/USB) may differ by a **small offset** (order of **1–2 kHz**) while still belonging to the **same operating channel** (conceptually **≤ 3 kHz wide**). The bridge must map a live TX frequency `f` to the correct **80 / 60 / 40 / 20** band for **which `ham_bands` row** supplies `low_hz` / `high_hz` when substituting—not by guessing from generic ITU tables alone.

**Configuration (all numeric values in JSON, not hard-coded in source):**

- **`nominal_tx_anchors`:** array of objects `{ "anchor_hz": <integer>, "band_id": <string> }`. Each **`anchor_hz`** is a **known nominal transmit frequency** (Hz) for this event or station plan. **`band_id`** must match one **`ham_bands[].id`**. Multiple anchors per band are expected (e.g. separate CW and phone nominal frequencies a few kHz apart on the same band).
- **`anchor_match_half_width_hz`:** integer half-width of the association window (default **3000** meaning **±3 kHz** from each anchor unless the operator overrides).

**Association rule:** For a frequency `f` needing band context (see §6.3), collect every anchor `a` such that `|f - a.anchor_hz| ≤ anchor_match_half_width_hz`.  

- If **one** band_id remains after grouping matches → use that band’s **`ham_bands`** row for edge substitution.  
- If **several** anchors match **different** `band_id`s: choose the match with **minimum** `|f - a.anchor_hz|`; **ties** → first matching entry wins **in JSON array order** (operator orders anchors deliberately).  
- If **no** anchor matches within half-width: **fallback** — use the **`ham_bands`** interval whose **numeric distance** from `f` to the **nearest point in that interval** is minimum (same tie order **80 → 60 → 40 → 20** as listed in config). Log once to metadata when fallback is used.

**Example anchors** (operator must copy into JSON for their deployment; not normative limits):

| Nominal TX (from operator table) | Hz | Band id (example) |
|----------------------------------|-----|---------------------|
| 4040.0 kHz CW | 4_040_000 | `80` |
| 4041.5 kHz LSB | 4_041_500 | `80` |
| 5214.0 kHz USB | 5_214_000 | `60` |
| 5215.0 kHz CW | 5_215_000 | `60` |
| 7535.0 kHz CW | 7_535_000 | `40` |
| 7536.5 kHz LSB | 7_536_500 | `40` |
| 13,993.0 kHz USB | 13_993_000 | `20` |
| 13,994.0 kHz CW | 13_994_000 | `20` |

---

## 5. Runtime modes: GUI and CLI

- **GUI:** **Tkinter** — **COM0COM virtual port** (N1MM side), **physical COM** (K3 side), **baud rate for each port** (independently configurable; often the same value), save/load strict JSON beside executable, **start/stop** bridge.
- **CLI:** Argument(s) to **skip GUI** and run from JSON only (may land in the same phase as strict headless operation or immediately after Phase 1 — see §10).
- **Operator model:** Normal use from a **Windows console** session when not using GUI-only flows: metadata logging, **Ctrl+C** to abort. **Not** a Windows service / fully headless design.

---

## 6. Behavioral rules (K3 only; from Phase 2 onward)

**Phase 1** is **transparent** (no substitution). The rules in §6.1–§6.6 apply when Phase 2+ frequency substitution is implemented.

### 6.1 N1MM → radio

- **Forward** every **complete, valid** K3-framed message **unchanged** to the physical port.
- **No** policy-based drops on this leg. **No** synthetic replies to N1MM.

### 6.2 Radio-side cache (before substitution)

- Maintain a **cache** from **radio-sourced** (K3→bridge) **parsed** traffic only, updated before rewriting outbound text:
  - **VFO frequencies:** `FA`, `FB` as applicable.
  - **Which VFO is TX:** `FR`, `FT`, `SP`, `IF` split / VFO-related fields per **Programmer’s Reference** (exact field meanings are PDF-normative).
  - **Operating mode for edge choice:** `MD` / `MD$` and any **status** fields the PDF defines as reporting the mode used for **transmit** (do **not** rewrite these strings outbound—**read only**).
- **Until the transmit VFO (A or B) is known** from the cache, **perform no frequency substitution** on any message that depends on that knowledge (see §6.6). Forward unchanged.
- **Digital modes** are **out of scope** for this project; if they appear, behavior follows JSON mapping (e.g. treat like a listed phone mode) or documented default.

### 6.3 Substitution rule (frequency only)

- For each **eligible field** (§6.6), let `f` be the decoded **Hz** value currently in that field **as sent by the radio** (before substitution).
- If `f` is **inside** the **union** of the four configured **§4.4** intervals → **leave the field unchanged**.
- If `f` is **outside** all intervals → replace `f` with a substitute frequency `f'` **inside** the union:
  - **Which `ham_bands` row:** Use **§4.5** — match `f` to **`nominal_tx_anchors`** within **`±anchor_match_half_width_hz`** (default **±3000 Hz**) to obtain **`band_id`**, then use that id’s **`[low_hz, high_hz]`**. If no anchor matches, use the **§4.5 fallback** (closest `ham_bands` interval to `f`).
  - **Edge choice:** Using the **current transmit mode** from the cache (Elecraft **`MD` / `MD$`** encoding as applicable), map mode → **`low_hz`** or **`high_hz`** of **that** band row via **JSON** (`mode_to_low_edge`, `mode_to_high_edge` lists of mode codes, or equivalent). **Do not** infer CW vs phone from frequency—**only** from radio-reported mode + JSON.
  - **Unlisted mode** for edge mapping: behavior defined in JSON (e.g. default edge, or **no substitution** and metadata log)—no silent guess in code beyond that default.
- **RIT / XIT:** **Never** modify RIT/XIT sub-fields inside `IF` (or elsewhere). **Only** the **`[f]`** 11-digit operating frequency sub-field when §6.6 says it is eligible **and** it represents **TX carrier** per PDF for the current `FR`/`FT`/`SP` state.

### 6.4 `IF` message (Programmer’s Reference)

- **Format** (illustrative): `IF[f]*****+yyyyrx*00tmvspbd1*;` where **`[f]`** = 11-digit operating frequency, **`t`** TX/RX, **`m`** mode, **`p`** split, **`v`** RX VFO select, RIT/XIT in `r`/`x` per PDF.
- **Rewrite `IF`’s `[f]`** only when §6.6 marks the field as **TX operating frequency** for the **current** radio state. **Do not** change **`m`**, **`t`**, **`p`**, **`v`**, RIT/XIT, or other sub-fields for substitution purposes.

### 6.5 Reference: Elecraft `IF` fields (implementation detail)

- `[f]` — 11-digit frequency; spaces as specified; RIT/XIT sign and offset; `r`, `x`; **`t`** TX/RX; **`m`** mode; **`v`** RX VFO A/B; **`s`** scan; **`p`** split; extended `b`, `d`; trailing compatibility fields per PDF.

### 6.6 Normative table — K3 → N1MM fields eligible for frequency substitution

Only the following **message prefixes / fields** may have **frequency digits** rewritten. All other traffic is **forwarded unchanged**. Rows **must** stay aligned with the **Elecraft Programmer’s Reference**; extend this table (and the parser) together when new fields are proven necessary for N1MM band gating.

| CAT prefix | Field | Eligible for substitution when | Notes |
|------------|-------|----------------------------------|--------|
| `FA` | 11-digit VFO A frequency | **TX VFO is A** (per §6.2 cache) **and** frequency outside §4.4 union | `FA` reports VFO A only. |
| `FB` | 11-digit VFO B frequency | **TX VFO is B** **and** frequency outside §4.4 union | `FB` reports VFO B only. |
| `IF` | **`[f]` only** | PDF defines `[f]` as **transmit carrier** for the current `FR`/`FT`/`SP`/split state **and** value outside §4.4 union | **Never** alter `m`, RIT/XIT, or other `IF` sub-fields. |
| *(extend)* | — | Same rules: TX or TX-VFO frequency only, PDF + this table | Add a row before implementation touches a new message type. |

**Fields not listed:** **do not** modify, even if a frequency-like number appears (no speculative rewrites).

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
- **Purpose:** **Regression** and verification of framing and **§6.6** field handling; **not** the authority for which fields to rewrite (the spec + PDF are).

#### 8.2.2 Raw binary capture (`od`-style; all octets on the wire)

- **When:** Optional flag (CLI/GUI); **two files** (one per **direction** through the bridge: bytes from N1MM toward K3, bytes from K3 toward N1MM).
- **What:** **Every octet** read from the serial driver on that leg is appended to the dump — **before** the parser drops extraneous bytes from the CAT path. So **`;`**, spaces inside real traffic, **and any swallowed junk** (e.g. `\\r` / `\\n` if they appear) all show up here. This is the **continuous raw stream** for that direction. **Wire fidelity:** the dump’s **payload** is **all bytes from the wire, nothing else** — **no** invented octets and **no** characters (including **`_`**) presented **as if** they were received from serial when they were not. Each fixed-width **hex pair** in the data columns maps **1:1** to one received byte.
- **Format:** **`od`-style** human-readable dump: offset from **start of that file**, fixed-width **hex** for each byte (leading zeros), and a **translation column** of printable characters (classic `od -Ax -tx1 -c` spirit). Offsets, column gaps, and **line breaks** are **file layout only** — they are **not** serial bytes. **Note:** In typical `od -c` output, **space** may be shown differently from how the **message log** (§8.2.1) shows a literal space inside CAT text — that is acceptable; the **hex columns are authoritative** for raw files.
- **Post–Phase 1:** On the **K3 → N1MM** leg, **message-oriented** logs (§8.2.1) should record **post-substitution** accepted messages (what N1MM sees). **Raw** dumps (§8.2.2) remain **wire-faithful** (pre-parser / pre-substitution octets as read from the driver). Phase 1 pass-through: raw toward N1MM equals what the K3 sent.

### 8.3 Purpose of capture

- **Phase 1:** Record real N1MM↔K3 exchanges for **debugging** and **parser** validation.
- **Phase 2+:** **Regression** when extending **§6.6** or JSON band/mode maps.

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
5. **Transparent pass-through:** Forward every **valid complete** message unchanged in both directions (no §6 substitution yet).
6. **Capture for analysis:**
   - **Message capture (required):** per **§8.2.1** — each **complete command** (N1MM→K3) and **complete response/status** (K3→N1MM), with non-printables as **`0xhh`** (lowercase, **no** space-delimited hex inside a record).
   - **Raw `od`-style capture (optional):** per **§8.2.2** — CLI or GUI flag enables **two** files logging **all octets** on each leg.
7. **CLI (minimal for Phase 1):** Enough to run with a known JSON path if desired (e.g. for testing without clicking Tk); full **`--no-gui`** parity with GUI can ship in Phase 1 or at the start of Phase 2.

### Phase 2 and beyond

- **Strict config + headless path:** Finalize CLI (`--no-gui`, capture toggles), reconnect behavior (§7) if not already done.
- **JSON schema bump:** Add **`ham_bands`**, **`nominal_tx_anchors`**, **`anchor_match_half_width_hz`** (§4.4–4.5), **`mode_edge_map`** (or equivalent), and defaults for **unlisted modes** (§6.3). **No** band or anchor numbers as literals in source except schema examples in docs.
- **N1MM → radio:** Remains **pass-through** (§6.1).
- **Radio-side cache:** Implement §6.2 (`FA` / `FB` / `IF` / `MD` / `MD$` / `FR` / `FT` / `SP` as present).
- **Radio → N1MM:** Implement **§6.3** substitution on **§6.6** fields only; extend §6.6 + parser only with PDF-backed rows.
- **Docs / example JSON:** Update **`nsscatmods.json.example`**, **`USERS_GUIDE.md`**, COM0COM wiring, Elecraft PDF link.

---

## 11. Out of scope

- **Non-K3 radios** (no alternate CAT stacks in-repo).
- **Amateur bands other than 80 / 60 / 40 / 20 m** in the default product configuration (may be added later via JSON + spec extension).
- **Digital modes** as a first-class contest feature (no special CAT beyond JSON mode mapping).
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
- **Revision (2026):** **Major requirements change** — §1 / §6 / §4 / §10 / §11. **N1MM→K3** is **full pass-through** (CAT may set split / out-of-band TX). **K3→N1MM** applies **frequency-only substitution** on **§6.6** fields when outside **JSON `ham_bands`** (80/60/40/20); **mode** from radio selects **low vs high edge** via JSON; **no `MD` / `IF.m` rewrites**; **RIT/XIT untouched**; **no** N1MM-side drops; **60 m** included; **normative field table** added (**§6.6**). Rationale in **§1.4**.
- **Revision (2026):** **§4.5** — **`nominal_tx_anchors`** + **±3 kHz** (configurable half-width) maps live TX frequency to **`band_id`** for substitution edges; accounts for **small CW vs phone nominal offsets** within one channel. **§6.3** updated to use anchors before **ham_bands** distance fallback.
