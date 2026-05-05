# Agent orientation (NSSCATMods)

Short guide for **AI coding agents** working in this repository. Authoritative product and behavior detail lives in **`Docs/IMPLEMENTATION_PLAN.md`**, **`Docs/Installation_Guide.md`**, **`Docs/USERS_GUIDE.md`**, and **`.cursor/rules/`**.

**K3 CAT bytes and field meanings:** **only** the **Elecraft Programmer’s Reference** (PDF URL in `IMPLEMENTATION_PLAN.md` §3.3). The plan’s **§3.4** summarizes split vs **`SB`**, **`FT`**, **`FR`**, **`MD$`**, etc., for project contributors — it does not replace the PDF.

## Python

- **Do not** rely on bare `python` / `pip` on PATH on Windows (often the Store stub or wrong install).
- Use the **Miniforge** env **`nsscatmods`** by **full path** to `python.exe`, as documented in **`.cursor/rules/miniforge-python.mdc`**.
- Station integration (COM0COM, N1MM, K3, Device Manager): **`Docs/Installation_Guide.md`**.
- Conda env / `environment.yml`: not required for NSSCATMods yet; use **`requirements.txt`** and the Miniforge rule file until a project setup script is added.

## What this project is

- **NSSCATMods** is a **serial man-in-the-middle** between **N1MM** and an **Elecraft K3** (COM0COM virtual port on the N1MM side, USB–RS-232 on the rig side). **K3 only** — no second-radio profiles.
- **Non‑negotiables:** two **independent** asyncio pipelines (no shared parse buffers or framing state), **strict JSON** config beside the executable, **no synthetic CAT replies**.
- **N1MM → K3:** **pass-through** of framed messages (no policy drops).
- **K3 → N1MM:** optional substitution when **`substitution_enabled`**: with **`SB1`**, **`FA`** out of `ham_bands`, **`FB`** in-band, and **`FT`** not forcing TX on B, **`FA`** / leading **`IF`** `[f]` mirror **`FB`** Hz; **no** change if **`FA`** is in-band; **`FB`** never rewritten. **No** mode-based band edges (anchors/mode lists still required in v2 JSON for the loader).
- **Physical COM drop:** with **`physical_reconnect`** (v2, default **true** on v2 loads), the bridge **closes the physical session**, **keeps the virtual port open**, backoff, and **retries** opening the K3 COM. **Virtual EOF** still **exits** the process. On any physical session end, **partial framers and substitution cache are cleared** — no queued CAT re-send (see **`IMPLEMENTATION_PLAN.md` §7**).

## Cursor rules / doc index

- **`/.cursor/rules/documentation.mdc`** — topic → doc path table and **For AI agents** hints.
- **`/.cursor/rules/miniforge-python.mdc`** — full path to `python.exe` and example commands.
- **`/.cursor/rules/nsscatmods-core.mdc`** — architecture invariants (pipelines, framing, writes, reconnect, no cross-session CAT buffer).

## License

- **MPL-2.0** — new source files should carry appropriate license headers; keep `LICENSE` in sync when added.

## Development and provenance

- See **`README.md`** section **Development and provenance** and root **`NOTICE`** (do not duplicate full policy here).
