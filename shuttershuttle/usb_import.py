"""Import a phone's whole camera roll over a USB cable: every photo and video, no selecting.

Windows shows a plugged-in iPhone or Android phone (and cameras, SD cards) in File Explorer with a DCIM folder.
We walk that folder through the Windows Shell, the same way Explorer does, copy each file into a hidden staging
folder next to the photos, and hand it to the server's normal pipeline: duplicates are skipped, date folders and
HEIC to JPG apply, and History records it. Re-running only copies what's new. Nothing on the phone is changed.
"""

from __future__ import annotations

import ctypes
import os
import queue
import shutil
import sys
import threading
import time
import tkinter as tk
import traceback

from . import config, theme, winextras
from .server import safe_filename
from .i18n import _, plural

BG = CARD = CREAM = CREAM_HOVER = INK = MUTED = ACCENT = ACCENT_DARK = OK = BAD = TRACK = SOFT_EDGE = ON_ACCENT = ""
theme.register(globals())

MEDIA_EXTS = {".jpg", ".jpeg", ".heic", ".heif", ".png", ".gif", ".webp", ".dng", ".tif", ".tiff",
              ".mov", ".mp4", ".m4v", ".3gp", ".avi", ".mkv"}
COPY_FLAGS = 4 | 16 | 512 | 1024        # no progress UI, yes to all, no "create folder?" prompts, no error UI
SUPPORTED = sys.platform == "win32"


def _log(msg: str) -> None:
    try:
        with open(config.LOG_PATH, "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S  ") + msg + "\n")
    except OSError:
        pass


class UsbImporter:
    """Owns one background thread. Windows Shell (COM) objects must stay on the thread that made them,
    so device scanning and copying both happen there. `report(dict)` is called from that thread."""

    def __init__(self, server, report):
        self.server = server
        self.report = report
        self.cmds: queue.Queue = queue.Queue()
        self.watching = False          # look for devices every couple of seconds (while the window is open)
        self.busy = False
        self.stop_flag = False
        self.devices: list[str] = []
        self.state: dict = {"phase": "idle"}
        if SUPPORTED:
            threading.Thread(target=self._run, daemon=True, name="usb-import").start()

    # ---- called from the Tk thread ------------------------------------------------------------
    def watch(self, on: bool) -> None:
        self.watching = on
        if on:
            self.cmds.put(("scan",))

    def start(self, device: str) -> None:
        if not self.busy:
            self.stop_flag = False
            self.busy = True
            self.cmds.put(("import", device))

    def stop(self) -> None:
        self.stop_flag = True

    # ---- the worker thread --------------------------------------------------------------------
    def _run(self) -> None:
        try:
            import comtypes
            import comtypes.client
            comtypes.CoInitialize()
            self.shell = comtypes.client.CreateObject("Shell.Application", dynamic=True)
        except Exception:  # noqa: BLE001
            _log("USB import unavailable:\n" + traceback.format_exc())
            self._send(phase="unavailable")
            return
        while True:
            try:
                cmd = self.cmds.get(timeout=2)
            except queue.Empty:
                cmd = ("scan",) if self.watching else None
            if cmd is None:
                continue
            try:
                if cmd[0] == "scan":
                    names = [name for name, _folder in self._find()]
                    if names != self.devices:
                        self.devices = names
                        self._send(devices=names)
                elif cmd[0] == "import":
                    self._import(cmd[1])
            except Exception:  # noqa: BLE001
                _log("USB import error:\n" + traceback.format_exc())
                self.busy = False
                self._send(phase="lost")

    def _send(self, **update) -> None:
        self.state.update(update)
        self.report(dict(update))

    @staticmethod
    def _items(folder):
        items = folder.Items()
        for i in range(items.Count):
            yield items.Item(i)

    def _find(self) -> list[tuple[str, object]]:
        """Phones, cameras and memory cards that have a DCIM folder: [(name, DCIM shell folder)]."""
        found = []
        for item in self._items(self.shell.NameSpace(17)):            # 17 = This PC
            try:
                if item.IsFileSystem:
                    path = str(item.Path)
                    # memory cards and cameras that show up as a removable drive letter
                    if len(path) <= 3 and ctypes.windll.kernel32.GetDriveTypeW(path) == 2 \
                            and os.path.isdir(os.path.join(path, "DCIM")):
                        found.append((str(item.Name), self.shell.NameSpace(os.path.join(path, "DCIM"))))
                    continue
                if not item.IsFolder:
                    continue
                for storage in self._items(item.GetFolder):              # e.g. "Internal Storage"
                    if not storage.IsFolder:
                        continue
                    for sub in self._items(storage.GetFolder):
                        if sub.IsFolder and str(sub.Name).upper() == "DCIM":
                            found.append((str(item.Name), sub.GetFolder))
            except Exception:  # noqa: BLE001 - a device that's locked or mid-connect: try again next scan
                continue
        return found

    def _walk(self, folder, out: list) -> None:
        for item in self._items(folder):
            if self.stop_flag:
                return
            if item.IsFolder:
                self._walk(item.GetFolder, out)
                continue
            name = str(item.ExtendedProperty("System.FileName") or item.Name)
            if os.path.splitext(name)[1].lower() not in MEDIA_EXTS:
                continue
            try:
                size = int(item.ExtendedProperty("System.Size") or item.Size or 0)
            except (TypeError, ValueError):
                size = 0
            try:
                mtime = item.ModifyDate.timestamp()
            except Exception:  # noqa: BLE001
                mtime = 0
            out.append((item, name, size, mtime))
            if len(out) % 250 == 0:
                self._send(phase="scanning", found=len(out))

    def _import(self, device: str) -> None:
        match = [folder for name, folder in self._find() if name == device]
        if not match:
            self.busy = False
            self._send(phase="lost")
            return
        self._send(phase="scanning", found=0, device=device, new=0, dup=0, bad=0, done=0, total=0, current="")
        files: list = []
        self._walk(match[0], files)
        files.sort(key=lambda f: f[3])                     # oldest first, like the camera roll
        total = len(files)
        self._send(phase="copying", total=total)

        staging = os.path.join(self.server.folder, ".shuttershuttle-import")
        os.makedirs(staging, exist_ok=True)
        try:
            ctypes.windll.kernel32.SetFileAttributesW(staging, 0x2)          # hidden
        except Exception:  # noqa: BLE001
            pass
        dest = self.shell.NameSpace(os.path.abspath(staging))
        new = dup = bad = skipped_note = 0
        failures_in_a_row = 0
        last_report = 0.0
        for i, (item, name, size, mtime) in enumerate(files, start=1):
            if self.stop_flag:
                break
            if size and self.server.already_have(safe_filename(name), size):
                dup += 1
                skipped_note += 1
            else:
                self._clear(staging)
                try:
                    dest.CopyHere(item, COPY_FLAGS)
                    copied = self._wait_for_copy(staging, size)
                    if not copied:
                        raise OSError("the copy didn't finish")
                    _path, was_dup = self.server.ingest(copied, name, mtime, device)
                    dup += was_dup
                    new += not was_dup
                    failures_in_a_row = 0
                except Exception as exc:  # noqa: BLE001
                    bad += 1
                    failures_in_a_row += 1
                    _log(f"USB import: {name}: {exc}")
                    if failures_in_a_row >= 5:              # phone unplugged or locked
                        self._clear(staging)
                        self.busy = False
                        self._send(phase="lost", new=new, dup=dup, bad=bad, done=i)
                        return
            now = time.monotonic()
            if now - last_report > 0.15 or i == total:
                last_report = now
                self._send(done=i, new=new, dup=dup, bad=bad, current=name)
            if skipped_note >= 500:
                self.server.emit("skipped", count=skipped_note)
                skipped_note = 0
        if skipped_note:
            self.server.emit("skipped", count=skipped_note)
        self._clear(staging)
        try:
            os.rmdir(staging)
        except OSError:
            pass
        self.busy = False
        self._send(phase="stopped" if self.stop_flag else "done", new=new, dup=dup, bad=bad)

    @staticmethod
    def _clear(staging: str) -> None:
        for leftover in os.listdir(staging):
            p = os.path.join(staging, leftover)
            try:
                shutil.rmtree(p) if os.path.isdir(p) else os.remove(p)
            except OSError:
                pass

    def _wait_for_copy(self, staging: str, size: int) -> str | None:
        """The Shell copies in the background: wait until the file is there, complete, and closed."""
        deadline = time.monotonic() + 60 + size / 2_000_000
        last_size, stable_since = -1, time.monotonic()
        while time.monotonic() < deadline:
            if self.stop_flag:
                return None
            names = [n for n in os.listdir(staging) if not n.startswith("~")]
            if names:
                path = os.path.join(staging, names[0])
                try:
                    now_size = os.path.getsize(path)
                except OSError:
                    now_size = -1
                if now_size != last_size:
                    last_size, stable_since = now_size, time.monotonic()
                complete = (size and now_size == size) or (now_size > 0 and time.monotonic() - stable_since > 2)
                if complete:
                    try:
                        os.rename(path, path)          # fails while the copy still has the file open
                        return path
                    except OSError:
                        pass
            time.sleep(0.03)
        return None


def list_devices() -> list[str]:
    """For troubleshooting (ShutterShuttle.exe --list-devices): the phones and cards the importer can see."""
    import comtypes
    import comtypes.client
    comtypes.CoInitialize()
    imp = UsbImporter.__new__(UsbImporter)
    imp.shell = comtypes.client.CreateObject("Shell.Application", dynamic=True)
    return [name for name, _folder in imp._find()]


class ImportWindow:
    """A small window: which phone is plugged in, one big button, and a progress bar."""

    def __init__(self, app):
        self.app = app
        imp = app.usb
        p = lambda n: round(app.p(n))  # noqa: E731
        self.px = p
        font = app.font
        win = self.win = tk.Toplevel(app.root, bg=BG, padx=p(22), pady=p(18))
        win.title(_("Import from phone (USB)"))
        win.resizable(False, False)
        win.transient(app.root)
        try:
            win.iconbitmap(os.path.join(app.assets, "icon.ico"))
        except tk.TclError:
            pass

        head = tk.Frame(win, bg=BG)
        head.pack(fill="x")
        tk.Label(head, text="🔌", font=(font, 17), fg=ACCENT_DARK, bg=BG).pack(side="left")
        tk.Label(head, text=" " + _("Import from phone (USB)"), font=(font, 15, "bold"), fg=INK, bg=BG).pack(side="left")
        tk.Label(win, text=_("Copies every photo and video from a phone plugged into this PC. Nothing on the phone "
                             "is changed, and photos already here are skipped."),
                 font=(font, 9), fg=MUTED, bg=BG, wraplength=p(420), justify="left").pack(anchor="w", pady=(p(4), p(12)))

        card = self.card = tk.Frame(win, bg=CARD, padx=p(16), pady=p(14), highlightthickness=1,
                                    highlightbackground=SOFT_EDGE)
        card.pack(fill="x")
        self.device_line = tk.Label(card, text="", font=(font, 11, "bold"), fg=INK, bg=CARD, anchor="w",
                                    justify="left", wraplength=p(400))
        self.device_line.pack(fill="x")
        self.help = tk.Label(card, text="", font=(font, 9), fg=MUTED, bg=CARD, anchor="w", justify="left",
                             wraplength=p(400))
        self.help.pack(fill="x", pady=(p(4), 0))
        self.choice = tk.StringVar(value="")
        self.picker = tk.Frame(card, bg=CARD)

        self.bar = tk.Canvas(card, height=p(12), bg=CARD, highlightthickness=0)
        self.status = tk.Label(card, text="", font=(font, 9), fg=INK, bg=CARD, anchor="w")
        self.counts = tk.Label(card, text="", font=(font, 9, "bold"), fg=MUTED, bg=CARD, anchor="w")

        row = tk.Frame(win, bg=BG)
        row.pack(fill="x", pady=(p(14), 0))
        self.go = tk.Button(row, text=_("Import everything"), command=self._go, relief="flat", borderwidth=0,
                            cursor="hand2", font=(font, 11, "bold"), bg=ACCENT, fg=ON_ACCENT,
                            activebackground=ACCENT_DARK, activeforeground=ON_ACCENT, disabledforeground=CREAM_HOVER,
                            padx=p(18), pady=p(7))
        self.go.pack(side="left")
        self.open_btn = tk.Button(row, text=_("Open folder"), command=lambda: app.open_folder(), relief="flat",
                                  borderwidth=0, cursor="hand2", font=(font, 9, "bold"), bg=CREAM, fg=INK,
                                  activebackground=CREAM_HOVER, activeforeground=INK, padx=p(12), pady=p(6))
        self.open_btn.pack(side="right")
        tk.Label(win, text=_("iPhone tip: Settings → Photos → Transfer to Mac or PC → Keep Originals makes this "
                             "faster and keeps HEIC photos as they are."),
                 font=(font, 8), fg=MUTED, bg=BG, wraplength=p(420), justify="left").pack(anchor="w", pady=(p(12), 0))

        win.protocol("WM_DELETE_WINDOW", self.close)
        win.bind("<Escape>", lambda _e: self.close())
        imp.watch(True)
        self.render(imp.state, imp.devices)
        app.center(win)
        winextras.set_dark_titlebar(win, theme.dark)
        try:
            win.attributes("-alpha", 0.0)
            app.animate(0.22, lambda q: win.winfo_exists() and win.attributes("-alpha", q))
        except tk.TclError:
            pass

    def exists(self) -> bool:
        try:
            return bool(self.win.winfo_exists())
        except tk.TclError:
            return False

    def lift(self) -> None:
        self.win.deiconify()
        self.win.lift()
        self.win.focus_force()

    def close(self) -> None:
        """Closing the window doesn't stop an import: it carries on, and the main window shows it arriving."""
        if not self.app.usb.busy:
            self.app.usb.watch(False)
        self.win.destroy()

    def _go(self) -> None:
        imp = self.app.usb
        if imp.busy:
            imp.stop()
            self.go.configure(text=_("Stopping…"), state="disabled")
            return
        device = self.choice.get() or (imp.devices[0] if imp.devices else "")
        if device:
            imp.start(device)
            self.render({"phase": "scanning", "found": 0, "device": device}, imp.devices)

    # ---- show the importer's state ------------------------------------------------------------
    def render(self, state: dict, devices: list[str]) -> None:
        if not self.exists():
            return
        p = self.px
        phase = state.get("phase", "idle")
        busy = self.app.usb.busy
        if not SUPPORTED or phase == "unavailable":
            self.device_line.configure(text=_("USB import works on Windows."))
            self.help.configure(text="")
            self.go.configure(state="disabled")
            return

        # device picker (only when more than one thing with photos is plugged in)
        for w in self.picker.winfo_children():
            w.destroy()
        if devices and self.choice.get() not in devices:
            self.choice.set(devices[0])
        if len(devices) > 1 and not busy:
            for name in devices:
                tk.Radiobutton(self.picker, text=name, variable=self.choice, value=name, bg=CARD, fg=INK,
                               activebackground=CARD, selectcolor=CARD, font=(self.app.font, 9),
                               highlightthickness=0).pack(anchor="w")
            self.picker.pack(fill="x", pady=(p(6), 0), after=self.help)
        else:
            self.picker.pack_forget()

        if busy or phase in ("done", "stopped", "lost") and state.get("total"):
            self.bar.pack(fill="x", pady=(p(12), p(6)))
            self.status.pack(fill="x")
            self.counts.pack(fill="x", pady=(p(2), 0))
        else:
            for w in (self.bar, self.status, self.counts):
                w.pack_forget()

        device = state.get("device") or (devices[0] if devices else "")
        if busy:
            self.device_line.configure(text="📱  " + device)
            self.help.configure(text=_("Keep the phone plugged in and unlocked until it's done."))
            self.go.configure(text=_("Stop"), state="normal", bg=CREAM, fg=INK, activebackground=CREAM_HOVER)
        elif devices:
            self.device_line.configure(text="📱  " + (self.choice.get() or devices[0]))
            self.help.configure(text=_("Ready. Everything in its camera roll will be copied to your photos folder."))
            self.go.configure(text=_("Import everything"), state="normal", bg=ACCENT, fg=ON_ACCENT,
                              activebackground=ACCENT_DARK)
        else:
            self.device_line.configure(text=_("Plug in your phone with a USB cable"))
            self.help.configure(text=_("Unlock it. On an iPhone, tap Trust. On Android, pick File transfer in the "
                                       "USB notification. It shows up here by itself."))
            self.go.configure(text=_("Import everything"), state="disabled", bg=ACCENT, fg=ON_ACCENT)

        total, done = state.get("total", 0), state.get("done", 0)
        if phase == "scanning":
            self.status.configure(text=_("Looking through the phone… {n} found", n=f"{state.get('found', 0):,}"))
            frac = 0.0
        elif phase == "copying":
            self.status.configure(text=_("Copying {done} of {total}", done=f"{done:,}", total=f"{total:,}")
                                  + (f"  ·  {state.get('current', '')}" if state.get("current") else ""))
            frac = done / total if total else 1.0
        elif phase == "done":
            self.status.configure(text=_("Done! 🎉") if not state.get("bad") else _("Done, with a few problems"))
            frac = 1.0
        elif phase == "stopped":
            self.status.configure(text=_("Stopped. Press Import everything to carry on where it left off."))
            frac = done / total if total else 0
        elif phase == "lost":
            self.status.configure(text=_("Lost the phone. Unlock it, check the cable and press Import everything: "
                                         "it carries on where it left off."))
            frac = done / total if total else 0
        else:
            frac = 0.0
        self.counts.configure(text="  ·  ".join(filter(None, [
            plural(state.get("new", 0), "✓ 1 new", "✓ {n} new"),
            plural(state.get("dup", 0), "↺ 1 already here", "↺ {n} already here") if state.get("dup") else "",
            plural(state.get("bad", 0), "✗ 1 failed", "✗ {n} failed") if state.get("bad") else ""])))
        self._draw_bar(frac)

    def _draw_bar(self, frac: float) -> None:
        c, p = self.bar, self.px
        c.update_idletasks()
        w = max(c.winfo_width(), p(380))
        h = p(12)
        c.delete("all")
        r = h / 2
        c.create_oval(0, 0, h, h, fill=TRACK, outline="")
        c.create_oval(w - h, 0, w, h, fill=TRACK, outline="")
        c.create_rectangle(r, 0, w - r, h, fill=TRACK, outline="")
        fw = max(h, w * min(1.0, frac))
        if frac > 0:
            c.create_oval(0, 0, h, h, fill=OK, outline="")
            c.create_oval(fw - h, 0, fw, h, fill=OK, outline="")
            c.create_rectangle(r, 0, fw - r, h, fill=OK, outline="")
