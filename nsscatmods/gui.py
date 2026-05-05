# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

# Copyright (c) 2026 Mark Bailey

"""Tkinter configuration UI and bridge start/stop."""

from __future__ import annotations

import asyncio
import json
import queue
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import Any, Optional, Tuple

from nsscatmods.config import CONFIG_FILENAME, REQUIRED_KEYS_V1, default_config_path, load_config
from nsscatmods.bridge import interrupt_bridge, run_bridge

BridgeQueueItem = Tuple[asyncio.AbstractEventLoop, asyncio.Event, list]


class LoopPublishTimeout(RuntimeError):
    """The bridge thread did not enqueue (loop, stop) before the GUI deadline."""


def _config_dict_from_vars(
    virtual_com: tk.StringVar,
    physical_com: tk.StringVar,
    baud_v: tk.StringVar,
    baud_p: tk.StringVar,
    cap_msg: tk.BooleanVar,
    cap_k3_pre: tk.BooleanVar,
    cap_raw: tk.BooleanVar,
    path_n: tk.StringVar,
    path_k: tk.StringVar,
    path_k_pre: tk.StringVar,
    raw_n: tk.StringVar,
    raw_k: tk.StringVar,
) -> dict[str, Any]:
    return {
        "version": 1,
        "virtual_com": virtual_com.get().strip(),
        "physical_com": physical_com.get().strip(),
        "baud_virtual": int(baud_v.get().strip()),
        "baud_physical": int(baud_p.get().strip()),
        "capture_messages": bool(cap_msg.get()),
        "message_log_n1mm_to_k3": path_n.get().strip(),
        "message_log_k3_to_n1mm": path_k.get().strip(),
        "capture_k3_before_sub": bool(cap_k3_pre.get()),
        "message_log_k3_before_sub": path_k_pre.get().strip(),
        "capture_raw_od": bool(cap_raw.get()),
        "raw_log_n1mm_to_k3": raw_n.get().strip(),
        "raw_log_k3_to_n1mm": raw_k.get().strip(),
    }


def _save_json(path: Path, data: dict[str, Any]) -> None:
    keys = frozenset(data.keys())
    if keys != REQUIRED_KEYS_V1:
        raise ValueError("internal: bad key set for save")
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


class MainWindow:
    def __init__(self, base_dir: Path) -> None:
        self._base_dir = base_dir
        self._cfg_path = default_config_path(base_dir)
        self._root = tk.Tk()
        self._root.title("NSSCATMods — K3 bridge")
        self._root.minsize(520, 420)

        self._virtual = tk.StringVar(value="COM5")
        self._physical = tk.StringVar(value="COM3")
        self._baud_v = tk.StringVar(value="38400")
        self._baud_p = tk.StringVar(value="38400")
        self._cap_msg = tk.BooleanVar(value=True)
        self._cap_k3_pre = tk.BooleanVar(value=False)
        self._cap_raw = tk.BooleanVar(value=False)
        self._path_n = tk.StringVar(value="messages_n1mm_to_k3.log")
        self._path_k = tk.StringVar(value="messages_k3_to_n1mm.log")
        self._path_k_pre = tk.StringVar(value="messages_k3_before_sub.log")
        self._raw_n = tk.StringVar(value="raw_n1mm_to_k3.od")
        self._raw_k = tk.StringVar(value="raw_k3_to_n1mm.od")

        self._bridge_thread: Optional[threading.Thread] = None
        self._bridge_queue: queue.Queue[BridgeQueueItem] = queue.Queue(maxsize=1)
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._stop: Optional[asyncio.Event] = None
        self._writers_interrupt: Optional[list] = None
        self._config_file_version: int = 1

        self._build()
        self._try_load_default_config()

    def _build(self) -> None:
        f = ttk.Frame(self._root, padding=10)
        f.grid(row=0, column=0, sticky="nsew")
        self._root.columnconfigure(0, weight=1)
        self._root.rowconfigure(0, weight=1)
        r = 0

        ttk.Label(f, text=f"Config directory (JSON {CONFIG_FILENAME}):").grid(row=r, column=0, columnspan=3, sticky="w")
        r += 1
        ttk.Label(f, text=str(self._base_dir)).grid(row=r, column=0, columnspan=3, sticky="w")
        r += 1

        ttk.Label(f, text="Virtual COM (N1MM / COM0COM leg):").grid(row=r, column=0, sticky="w")
        ttk.Entry(f, textvariable=self._virtual, width=14).grid(row=r, column=1, sticky="w")
        r += 1
        ttk.Label(f, text="Physical COM (K3):").grid(row=r, column=0, sticky="w")
        ttk.Entry(f, textvariable=self._physical, width=14).grid(row=r, column=1, sticky="w")
        r += 1
        ttk.Label(f, text="Baud virtual:").grid(row=r, column=0, sticky="w")
        ttk.Entry(f, textvariable=self._baud_v, width=10).grid(row=r, column=1, sticky="w")
        r += 1
        ttk.Label(f, text="Baud physical:").grid(row=r, column=0, sticky="w")
        ttk.Entry(f, textvariable=self._baud_p, width=10).grid(row=r, column=1, sticky="w")
        r += 1

        ttk.Checkbutton(f, text="Capture framed messages (two log paths below)", variable=self._cap_msg).grid(
            row=r, column=0, columnspan=2, sticky="w"
        )
        r += 1
        ttk.Label(f, text="message_log_n1mm_to_k3:").grid(row=r, column=0, sticky="w")
        ttk.Entry(f, textvariable=self._path_n, width=40).grid(row=r, column=1, columnspan=2, sticky="ew")
        r += 1
        ttk.Label(f, text="message_log_k3_to_n1mm:").grid(row=r, column=0, sticky="w")
        ttk.Entry(f, textvariable=self._path_k, width=40).grid(row=r, column=1, columnspan=2, sticky="ew")
        r += 1
        ttk.Checkbutton(
            f,
            text="Log K3→N1MM messages before substitution (path below; timestamps on all message logs)",
            variable=self._cap_k3_pre,
        ).grid(row=r, column=0, columnspan=2, sticky="w")
        r += 1
        ttk.Label(f, text="message_log_k3_before_sub:").grid(row=r, column=0, sticky="w")
        ttk.Entry(f, textvariable=self._path_k_pre, width=40).grid(row=r, column=1, columnspan=2, sticky="ew")
        r += 1

        ttk.Checkbutton(f, text="Capture raw od-style (two paths below)", variable=self._cap_raw).grid(
            row=r, column=0, columnspan=2, sticky="w"
        )
        r += 1
        ttk.Label(f, text="raw_log_n1mm_to_k3:").grid(row=r, column=0, sticky="w")
        ttk.Entry(f, textvariable=self._raw_n, width=40).grid(row=r, column=1, columnspan=2, sticky="ew")
        r += 1
        ttk.Label(f, text="raw_log_k3_to_n1mm:").grid(row=r, column=0, sticky="w")
        ttk.Entry(f, textvariable=self._raw_k, width=40).grid(row=r, column=1, columnspan=2, sticky="ew")
        r += 1

        bf = ttk.Frame(f)
        bf.grid(row=r, column=0, columnspan=3, sticky="ew", pady=8)
        ttk.Button(bf, text="Load JSON…", command=self._on_load).pack(side="left", padx=4)
        ttk.Button(bf, text="Save JSON", command=self._on_save).pack(side="left", padx=4)
        ttk.Button(bf, text="Start bridge", command=self._on_start).pack(side="left", padx=4)
        self._btn_stop = ttk.Button(bf, text="Stop bridge", command=self._on_stop, state="disabled")
        self._btn_stop.pack(side="left", padx=4)
        r += 1

        self._status = tk.StringVar(value="Idle.")
        ttk.Label(f, textvariable=self._status, foreground="#333").grid(row=r, column=0, columnspan=3, sticky="w")
        f.columnconfigure(1, weight=1)

    def _try_load_default_config(self) -> None:
        if self._cfg_path.is_file():
            try:
                self._apply_config(load_config(self._cfg_path))
                self._status.set(f"Loaded {self._cfg_path.name}")
            except Exception as e:
                self._status.set(f"Could not load {self._cfg_path.name}: {e}")

    def _apply_config(self, cfg: Any) -> None:
        self._config_file_version = int(getattr(cfg, "version", 1))
        self._virtual.set(cfg.virtual_com)
        self._physical.set(cfg.physical_com)
        self._baud_v.set(str(cfg.baud_virtual))
        self._baud_p.set(str(cfg.baud_physical))
        self._cap_msg.set(cfg.capture_messages)
        self._cap_k3_pre.set(cfg.capture_k3_before_sub)
        self._cap_raw.set(cfg.capture_raw_od)
        self._path_n.set(cfg.message_log_n1mm_to_k3)
        self._path_k.set(cfg.message_log_k3_to_n1mm)
        self._path_k_pre.set(cfg.message_log_k3_before_sub)
        self._raw_n.set(cfg.raw_log_n1mm_to_k3)
        self._raw_k.set(cfg.raw_log_k3_to_n1mm)

    def _on_load(self) -> None:
        p = filedialog.askopenfilename(
            title="Load nsscatmods.json",
            initialdir=str(self._base_dir),
            filetypes=[("JSON", "*.json"), ("All", "*.*")],
        )
        if not p:
            return
        path = Path(p)
        try:
            self._apply_config(load_config(path))
            self._cfg_path = path
            self._status.set(f"Loaded {path}")
        except Exception as e:
            messagebox.showerror("Load error", str(e))

    def _on_save(self) -> None:
        if self._config_file_version >= 2:
            messagebox.showinfo(
                "Version 2 config",
                "This file is nsscatmods.json version 2. Edit it in a text editor; "
                "the GUI Save button only writes version 1 fields.",
            )
            return
        try:
            data = _config_dict_from_vars(
                self._virtual,
                self._physical,
                self._baud_v,
                self._baud_p,
                self._cap_msg,
                self._cap_k3_pre,
                self._cap_raw,
                self._path_n,
                self._path_k,
                self._path_k_pre,
                self._raw_n,
                self._raw_k,
            )
            _save_json(self._cfg_path, data)
            self._status.set(f"Saved {self._cfg_path}")
        except Exception as e:
            messagebox.showerror("Save error", str(e))

    def _finalize_bridge_ui(
        self,
        exc: Optional[BaseException],
        *,
        from_worker: bool = False,
    ) -> None:
        """Reset bridge UI state; optionally show an error. *from_worker* must be True when called from the worker's ``after`` callback (do not join the worker thread)."""
        self._loop = None
        self._stop = None
        self._writers_interrupt = None
        if not from_worker:
            t = self._bridge_thread
            if t is not None and t.is_alive():
                t.join(timeout=60.0)
            self._bridge_thread = None
        else:
            self._bridge_thread = None
        try:
            self._btn_stop.state(["disabled"])
        except tk.TclError:
            pass

        if exc is None:
            self._status.set("Stopped.")
            return
        if isinstance(exc, (SystemExit, KeyboardInterrupt)):
            self._status.set("Stopped.")
            return
        if isinstance(exc, LoopPublishTimeout):
            messagebox.showerror("Bridge did not start", str(exc))
            self._status.set("Bridge start timed out or asyncio.run failed before startup.")
        else:
            messagebox.showerror("Bridge error", str(exc))
            self._status.set(f"Bridge failed: {exc}")

    def _on_start(self) -> None:
        if self._bridge_thread and self._bridge_thread.is_alive():
            return
        try:
            if self._cfg_path.is_file():
                raw = json.loads(self._cfg_path.read_text(encoding="utf-8"))
                file_ver = int(raw.get("version", 1))
            else:
                file_ver = 1
            if file_ver >= 2:
                cfg = load_config(self._cfg_path)
            else:
                data = _config_dict_from_vars(
                    self._virtual,
                    self._physical,
                    self._baud_v,
                    self._baud_p,
                    self._cap_msg,
                    self._cap_k3_pre,
                    self._cap_raw,
                    self._path_n,
                    self._path_k,
                    self._path_k_pre,
                    self._raw_n,
                    self._raw_k,
                )
                _save_json(self._cfg_path, data)
                cfg = load_config(self._cfg_path)
            self._config_file_version = cfg.version
        except Exception as e:
            messagebox.showerror("Config error", str(e))
            return

        self._bridge_queue = queue.Queue(maxsize=1)

        def thread_main() -> None:
            exc_out: list[Optional[BaseException]] = [None]

            async def entry() -> None:
                loop = asyncio.get_running_loop()
                stop = asyncio.Event()
                writers_interrupt: list = [None, None]
                self._bridge_queue.put_nowait((loop, stop, writers_interrupt))
                await run_bridge(cfg, self._cfg_path.resolve().parent, stop, writers_interrupt)

            try:
                asyncio.run(entry())
            except BaseException as e:
                if not isinstance(e, (SystemExit, KeyboardInterrupt)):
                    exc_out[0] = e
            finally:
                def _done() -> None:
                    try:
                        self._finalize_bridge_ui(exc_out[0], from_worker=True)
                    except tk.TclError:
                        pass

                self._root.after(0, _done)

        self._bridge_thread = threading.Thread(target=thread_main, name="nsscatmods-bridge", daemon=True)
        self._bridge_thread.start()
        try:
            self._loop, self._stop, self._writers_interrupt = self._bridge_queue.get(timeout=5.0)
        except queue.Empty:
            if self._bridge_thread is not None and self._bridge_thread.is_alive():
                self._bridge_thread.join(timeout=60.0)
            self._finalize_bridge_ui(
                LoopPublishTimeout(
                    "The bridge thread did not publish the asyncio loop within 5 seconds. "
                    "asyncio.run may have failed before the first await, or the worker is hung."
                ),
                from_worker=False,
            )
            return
        sub = "on" if cfg.substitution_enabled else "off (need version 2 JSON + substitution_enabled true)"
        self._status.set(
            f"Bridge running — K3→N1MM substitution {sub}. "
            "Stop closes ports; stderr shows swallowed-byte summary when applicable."
        )
        self._btn_stop.state(["!disabled"])

    def _on_stop(self) -> None:
        if self._loop and self._stop:
            self._loop.call_soon_threadsafe(interrupt_bridge, self._stop, self._writers_interrupt)
        if self._bridge_thread is not None:
            self._bridge_thread.join(timeout=60.0)
        # Process the worker thread's ``after`` callback (UI reset, optional error dialog).
        try:
            self._root.update()
        except tk.TclError:
            pass

    def run(self) -> None:
        self._root.mainloop()


def run_gui(base_dir: Path) -> None:
    MainWindow(base_dir).run()
