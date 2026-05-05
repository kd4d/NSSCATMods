# NSSCATMods — Installation and station integration guide

This document is the **installation and hardware-integration** guide: Python environment, **COM0COM**, **Windows Device Manager**, **N1MM Logger+**, **Elecraft K3** serial settings, and aligning those with **NSSCATMods** and its GUI.

Operational use (capture formats, GUI buttons, headless mode) remains in **`Docs/USERS_GUIDE.md`**.

---

## 1. What you are building

```
  N1MM  ──►  Virtual COM (COM0COM leg A)  ──►  NSSCATMods  ──►  Physical COM (USB–RS-232)  ──►  K3
              ◄──  paired null-modem  ◄──                    ◄──  same wire bytes ◄──
                         COM0COM leg B (unused by N1MM — do not open in another app)
```

- **N1MM** talks only to **one** end of a **COM0COM** virtual pair (treat it like a normal serial radio port).
- **NSSCATMods** opens that **same** COM port **exclusively**, and opens the **physical** COM port to the **K3**, relaying framed CAT in both directions. **N1MM → K3** is always **pass-through**; **K3 → N1MM** may apply **optional frequency substitution** when **`nsscatmods.json`** is **`version` 2** with **`substitution_enabled` true** (see **`Docs/USERS_GUIDE.md`** §4 and **`IMPLEMENTATION_PLAN.md`** §6).

If any other program opens the N1MM-side virtual COM while NSSCATMods is running, you will get **“port in use”** errors.

---

## 2. Install NSSCATMods (Python application)

1. **Clone or copy** this repository.
2. Use **Python 3.10+** in a dedicated environment (recommended: Miniforge conda env **`nsscatmods`**). On Windows, do **not** rely on the Microsoft Store **`python`** stub; use a full interpreter path (see **`AGENTS.md`** and **`.cursor/rules/miniforge-python.mdc`**).
3. From the repository root:

   ```powershell
   python -m pip install -r requirements.txt
   ```

4. Copy **`nsscatmods.json.example`** to **`nsscatmods.json`** in the directory from which you will run the program (normally the repo root). Edit COM names, bauds, and capture paths (see **`Docs/USERS_GUIDE.md`** §3–§4).

5. Start the GUI:

   ```powershell
   python -m nsscatmods
   ```

---

## 3. Install and configure COM0COM (reference only)

**NSSCATMods does not ship or install COM0COM.** Install it once on the contest PC, then treat **version and documentation** as **pinned to that install**.

### 3.1 Version and path — must match your installed tree

For this station workflow, **all COM0COM documentation and utilities you use MUST correspond to the same build** as the files installed under:

**`C:\Program Files (x86)\com0com`**

On your machine, treat that directory as the **source of truth**:

- Read **`ReadMe.txt`** there (install notes, **Setup Command Prompt** / **`setupc`** examples, `install`, `change`, `list`, `help`, etc.).
- Open **`com0com.inf`** and note the **`[Version]`** / **`DriverVer=`** line (for example this repo was checked against a tree whose INF contained `DriverVer = 01/25/2011,2.2.2.0` — **your** `DriverVer` may differ; what matters is that **you** record **your** values and do not mix instructions from a **different** COM0COM release).

Do **not** follow generic web articles or PDFs unless they match **your** installed `DriverVer` and file set. The public project page is still useful for context, but **commands and behavior** come from **your** `ReadMe.txt` + matching **UsingCom0com.pdf** revision:

- **Project index:** https://com0com.sourceforge.net/
- **Example PDF** (confirm it matches your install before relying on it):  
  https://com0com.sourceforge.net/doc/UsingCom0com.pdf  

If your COM0COM is installed elsewhere (e.g. `%ProgramFiles%\com0com` on some layouts), apply the **same rule**: use **`ReadMe.txt`** and **`com0com.inf`** **in that directory** as the authority.

### 3.2 Configuration with `setupc` (command set)

The stock **ReadMe.txt** describes **`setupc.exe`**, a command-line utility for creating and changing port pairs (and notes that **`setupg.exe`** is a GUI wrapper around **`setupc`**). It also documents the **Setup Command Prompt** shell where you type the same **`install` / `change` / `list` / `help`** verbs.

**This repository does not duplicate the `setupc` command reference** — use the **`setupc` command set** from:

- **`ReadMe.txt`** in **`C:\Program Files (x86)\com0com`**, and  
- The **UsingCom0com.pdf** (or other vendor docs) that matches **that** build,

to create a **paired** null-modem pair and (if you use them) **friendly `COMx` names** instead of only `CNCAx` / `CNCBx`.

### 3.3 Operational notes for NSSCATMods

- **N1MM** uses **one** end of the COM0COM pair (e.g. **`setupc` → `CNCA2 PortName=COM8`**). **`virtual_com`** in **`nsscatmods.json`** must be the **other** end of that **same** pair (e.g. **`CNCB2 PortName=COM9`**). **Never** set N1MM and NSSCATMods to the **same** `COMn` — each app holds a different leg of the virtual null-modem.
- **COM0COM + Windows:** If **`virtual_com`** fails with **Access denied** while N1MM already has the mate port open, NSSCATMods **retries once without** the pyserial **`exclusive`** lock and prints a one-line notice to **stderr** (common driver behavior). The physical K3 port still uses exclusive open when the OS allows it.
- **Line parameters** (baud, parity, data bits, stop bits) are applied by **each application** that opens a COM port. The pair passes **octets**; **N1MM**, **NSSCATMods** (`baud_virtual` / `baud_physical`), and the **K3 physical serial path** described in **this guide §6** (rear RS‑232 vs USB—**not** `IMPLEMENTATION_PLAN.md` §6) must use a **consistent** baud and framing end-to-end (typically **8N1** at the same baud).

**Windows 10 / 11 note:** Driver signing / test-signing / UAC issues are described in **your** `ReadMe.txt` for that era of COM0COM; follow **that** file, not this guide, for remediation steps.

---

## 4. Use Device Manager to identify COM ports

1. Open **Device Manager** (`devmgmt.msc`).
2. Expand **Ports (COM & LPT)**.
3. Identify:
   - **COM0COM** entries for the **virtual** pair ends (names depend on how you configured COM0COM with **`setupc`**).
   - The **physical** COM presented to Windows for the **K3** path. That may be:
     - **USB Serial Device** / **Prolific** / **FTDI** / etc. when you use a **USB–RS-232 adapter** cabled to the K3’s **rear RS-232** (DE-9) port, or  
     - A **different** USB–COM device name when the K3 is reached through a **USB interface** that enumerates as a virtual COM port (per **Elecraft** options and drivers for your hardware).

Write down the **COM numbers** exactly as shown (e.g. `COM5`, `COM12`). Use the same strings in **N1MM**, **`nsscatmods.json`**, and the **NSSCATMods GUI**.

**Windows device path:** NSSCATMods opens `COMn` ports via the `\\.\COMn` namespace internally (you still type `COM9` / `COM12` in JSON/GUI).

---

## 5. Configure N1MM Logger+ (reference only)

**NSSCATMods does not replace N1MM’s own documentation.** Use the current **N1MM Logger+** help for menu names and dialog layouts.

**Primary references:**

- **Configurer (ports, Hardware tab, “Set” dialogs):**  
  https://n1mmwp.hamdocs.com/setup/the-configurer/  
  especially the **Hardware tab** and **Radio control port** / **Set** button flow.

- **Serial / COM troubleshooting and general interfacing:**  
  https://n1mmwp.hamdocs.com/setup/interfacing/  
  including **“Troubleshooting Com Port In Use Errors”** if NSSCATMods or another program already holds the port.

**Workflow summary (verify against N1MM’s docs before each contest build):**

1. In the **Entry** window: **Config → Configure Ports, Mode Control, Audio, Other…** (opens the **Configurer**).
2. **Hardware** tab: choose the **COM port** used for **radio control** on the row that corresponds to your operating layout (SO1V / SO2V / SO2R per N1MM docs).
3. Select the **Radio** type appropriate to a **real Elecraft K3** on the wire (NSSCATMods does not change N1MM’s configured radio family; it relays K3 CAT).
4. Click **Set** for that radio port and configure **baud rate**, **parity**, **data bits**, and **stop bits** to match the **K3** and **NSSCATMods** settings (commonly **8 data bits, no parity, 1 stop bit** at **38400** or **9600** — use one rate consistently end-to-end).
5. Close the Configurer so settings are written to N1MM’s configuration files as described in N1MM’s documentation.

**Important:** N1MM’s **Configurer** may show an **asterisk** next to a COM port if the port could not be opened (another program has it open, or the device is unplugged). If NSSCATMods is running the bridge, N1MM must **not** be started until you have decided which program owns the port, or stop NSSCATMods before opening the Configurer, per N1MM’s guidance.

---

## 6. Elecraft K3 — physical serial: rear RS-232 vs USB (reference only)

NSSCATMods `physical_com` is always whatever **COM port Windows assigns** to the **path that carries K3 CAT bytes**. Two common station layouts:

### 6.1 Rear **RS-232** (DE-9) on the K3 + external USB–serial adapter

- The **K3** exposes a **classic serial port** on the rear panel.
- A **USB–RS-232 cable or box** (FTDI, Prolific, etc.) connects that port to the PC.
- **Device Manager** shows a **USB serial** class device with a **`COMn`** number — that is what you put in **`physical_com`** / **`baud_physical`**.
- Set the **K3’s CONFIG:RS232** (or equivalent per **Elecraft** owner’s manual for your firmware) to the **same baud** as **N1MM** and **`baud_physical`**. Parity/data/stop are almost always **8N1** unless you have a deliberate reason to differ.

### 6.2 **USB** interface on the K3 (virtual COM on the PC)

- Some K3 configurations use a **USB** connection that appears in Windows as a **virtual COM port** (vendor-specific name in Device Manager).
- **`physical_com`** is still that **`COMn`**, but the **baud** you set in Windows **may not map** to the on-air hardware the same way as a true UART — **Elecraft’s** USB / driver documentation for **your** interface option defines what to use.
- You still must keep **N1MM**, **`baud_virtual`**, **`baud_physical`**, and the **K3 / driver** expectations **aligned** per Elecraft.

### 6.3 Programmer’s reference (CAT and `BR`)

- **K3 / K3S family programmer’s reference** (CAT, **`BR`** baud command, etc.):  
  https://ftp.elecraft.com/K3S/Manuals%20Downloads/archive/K3S&K3&KX3%20Pgmrs%20Ref,%20F2.pdf  

### 6.4 Owner’s manual (menus and wiring)

- **K3 Owner’s Manual** (CONFIG menus, rear-panel wiring, USB vs RS-232 options):  
  https://ftp.elecraft.com/K3/Manuals%20Downloads/

### 6.5 Practical checklist

1. Decide **which physical path** you use (§6.1 or §6.2) and note the **`COMn`** from **Device Manager**.
2. Set the **K3** and any **adapter** per **Elecraft** for that path so that **CAT bytes** use the same **baud/framing** you will enter in **N1MM** and **`nsscatmods.json`**.
3. Confirm **8N1** (unless your station standard differs) consistently in **N1MM Set**, **NSSCATMods** `baud_virtual` / `baud_physical`, and the **K3** per manual.
4. If you change baud on the K3, update **both** `baud_*` fields in **`nsscatmods.json`** and N1MM’s port dialog, then restart the bridge.

---

## 7. Tie it together with NSSCATMods GUI / JSON

1. Complete **§3–§6** so you know **virtual** COM (N1MM side) and **physical** COM (K3 side) and a single **baud** plan.
2. Enter those values in **`nsscatmods.json`** or the **Tkinter GUI** (**virtual_com**, **physical_com**, **baud_virtual**, **baud_physical**).
3. Start **NSSCATMods** first, then **N1MM**, so COM numbers are free during bridge startup; if N1MM is already on **COM8**, NSSCATMods can still open **COM9** once the virtual leg retry succeeds (§3.3). If you see **Access denied**, confirm no other program holds **`virtual_com`** or **`physical_com`** (Resource Monitor → handles).
4. If **Start bridge** fails, read the error dialog and **stderr**; confirm in **Device Manager** that COM numbers did not change after a reboot or driver update. For **Access denied**, run **`python -m nsscatmods --probe-port COM9`** (see **`Docs/USERS_GUIDE.md`** §10.1) with N1MM off and on.

---

## 8. Questions this guide cannot answer for you

These depend on **your** PC, drivers, and contest workflow:

- **Exact N1MM row** (Radio 1 vs. Radio 2, SO2R, etc.) for your contest category.

**COM0COM** version, signing, and **`setupc`** syntax are **not** duplicated here — they come from **`C:\Program Files (x86)\com0com`** (§3). **K3** menu pages for **RS-232 vs USB** are **not** duplicated here — they come from **Elecraft** (§6).

---

## 9. See also

| Topic | Document |
| :--- | :--- |
| JSON keys, capture formats, GUI vs `--no-gui` | `Docs/USERS_GUIDE.md` |
| Bridge architecture, framing, K3→N1MM frequency substitution, reconnect | `Docs/IMPLEMENTATION_PLAN.md` |
| AI / Python path conventions | `AGENTS.md`, `.cursor/rules/` |
