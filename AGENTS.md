# Agent orientation (NSSCATMods)

Short guide for **AI coding agents** working in this repository. Authoritative product and behavior detail lives in **`Docs/IMPLEMENTATION_PLAN.md`**, **`Docs/Installation_Guide.md`**, **`Docs/USERS_GUIDE.md`**, and **`.cursor/rules/`**.

## Python

- **Do not** rely on bare `python` / `pip` on PATH on Windows (often the Store stub or wrong install).
- Use the **Miniforge** env **`nsscatmods`** by **full path** to `python.exe`, as documented in **`.cursor/rules/miniforge-python.mdc`**.
- Station integration (COM0COM, N1MM, K3, Device Manager): **`Docs/Installation_Guide.md`**.
- Conda env / `environment.yml`: not required for NSSCATMods yet; use **`requirements.txt`** and the Miniforge rule file until a project setup script is added.

## What this project is

- **NSSCATMods** is a **serial man-in-the-middle** between **N1MM** and an **Elecraft K3** (COM0COM virtual port on the N1MM side, USB–RS-232 on the rig side). **K3 only** — no second-radio profiles.
- **CAT reference:** Programmer’s Reference PDF linked in `Docs/IMPLEMENTATION_PLAN.md` §3.3.
- **Non‑negotiables:** two **independent** asyncio pipelines (no shared parse buffers or framing state), **strict JSON** config beside the executable, **no synthetic CAT replies**. **Phase 1** is pass-through + framing + capture; **Phase 2+** applies **K3→N1MM frequency substitution** per **`IMPLEMENTATION_PLAN.md` §6** (not N1MM-side drops or full “fiction” state).

## Cursor rules / doc index

- **`/.cursor/rules/documentation.mdc`** — topic → doc path table and **For AI agents** hints.
- **`/.cursor/rules/miniforge-python.mdc`** — full path to `python.exe` and example commands.
- **`/.cursor/rules/nsscatmods-core.mdc`** — architecture invariants (pipelines, framing, writes, lists).

## License

- **MPL-2.0** — new source files should carry appropriate license headers; keep `LICENSE` in sync when added.

## Development and provenance

- See **`README.md`** section **Development and provenance** and root **`NOTICE`** (do not duplicate full policy here).
