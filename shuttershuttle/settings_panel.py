"""Settings: a small card of animated toggle switches."""

from __future__ import annotations

import os
import tkinter as tk
from tkinter import messagebox

from . import __version__, config, winextras

BG = "#FFF8EE"
CARD = "#FFFFFF"
INK = "#1F2937"
MUTED = "#8A8F98"
ACCENT = "#F59E0B"
ACCENT_DARK = "#D97706"
OFF = "#D9D2C5"
CREAM = "#FBEEDA"
CREAM_HOVER = "#F5E0C0"


class Switch:
    """An iOS-style toggle drawn on a canvas; the knob slides and the colour fades."""

    def __init__(self, parent, app, value: bool, on_change, enabled: bool = True):
        self.app, self.value, self.on_change, self.enabled = app, value, on_change, enabled
        p = app.p
        self.w, self.h = 46, 26
        self.c = tk.Canvas(parent, width=p(self.w), height=p(self.h), bg=CARD, highlightthickness=0,
                           cursor="hand2" if enabled else "")
        self.track = self._pill(0, 0, self.w, self.h, self.h / 2, ACCENT if value else OFF)
        x = self._knob_x(value)
        self.knob = self.c.create_oval(p(x - 10), p(3), p(x + 10), p(23), fill="#FFFFFF", outline="")
        self.pos = 1.0 if value else 0.0
        if enabled:
            self.c.bind("<Button-1>", lambda _e: self.toggle())
        else:
            self.c.itemconfigure(self.track, fill="#EEE8DE")

    def _pill(self, x1, y1, x2, y2, r, fill):
        p = self.app.p
        x1, y1, x2, y2, r = (p(v) for v in (x1, y1, x2, y2, r))
        pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2, x1, y2,
               x1, y2 - r, x1, y1 + r, x1, y1]
        return self.c.create_polygon(pts, smooth=True, fill=fill, outline="")

    def _knob_x(self, on: bool | float) -> float:
        return 13 + (self.w - 26) * float(on)

    def set(self, value: bool, animate: bool = True) -> None:
        self.value = value
        start = self.pos
        end = 1.0 if value else 0.0
        p, c = self.app.p, self.c

        def step(q: float) -> None:
            self.pos = start + (end - start) * q
            x = self._knob_x(self.pos)
            squash = 3 * (1 - abs(2 * q - 1))               # the knob stretches mid-slide
            c.coords(self.knob, p(x - 10 - squash), p(3), p(x + 10 + squash), p(23))
            c.itemconfigure(self.track, fill=self.app.mix(OFF, ACCENT, self.pos))
        if animate:
            self.app.animate(0.28, step)
        else:
            step(1.0)

    def toggle(self) -> None:
        new = not self.value
        if self.on_change(new) is False:     # the change was refused (e.g. registry error)
            return
        self.set(new)


class SettingsPanel:
    def __init__(self, app):
        self.app = app
        p = lambda n: round(app.p(n))  # noqa: E731
        win = self.win = tk.Toplevel(app.root, bg=BG, padx=p(22), pady=p(18))
        win.title("ShutterShuttle settings")
        win.resizable(False, False)
        win.transient(app.root)
        try:
            win.iconbitmap(os.path.join(app.assets, "icon.ico"))
        except tk.TclError:
            pass
        font = app.font

        head = tk.Frame(win, bg=BG)
        head.pack(fill="x")
        tk.Label(head, text="⚙", font=(font, 18), fg=ACCENT_DARK, bg=BG).pack(side="left")
        tk.Label(head, text=" Settings", font=(font, 15, "bold"), fg=INK, bg=BG).pack(side="left")

        cfg = app.cfg
        rows = [
            ("Sort into date folders", "Photos land in Year → Month folders, by the date they were taken.",
             cfg.get("sort_by_date", False), lambda v: app.set_option("sort_by_date", v), True),
            ("Convert HEIC to JPG", "iPhone photos open in any app. The date and location are kept.",
             cfg.get("heic_to_jpg", False), lambda v: app.set_option("heic_to_jpg", v), True),
            ("A folder for each phone", "Each phone gets its own subfolder, named after the phone.",
             cfg.get("folder_per_phone", False), lambda v: app.set_option("folder_per_phone", v), True),
            ("Start with Windows", "Starts quietly in the tray when you sign in, ready for your phone."
             if winextras.autostart_supported() else "Available in the installed ShutterShuttle.exe.",
             winextras.autostart_enabled(), app.set_autostart, winextras.autostart_supported()),
            ("Keep running in the tray", "Closing the window keeps ShutterShuttle ready in the tray.",
             cfg.get("close_to_tray", True), lambda v: app.set_option("close_to_tray", v), app.tray_ok),
        ]
        self.switches = []
        for i, (title, desc, value, change, enabled) in enumerate(rows):
            card = tk.Frame(win, bg=CARD, padx=p(14), pady=p(10), highlightthickness=1, highlightbackground="#F0E2CC")
            card.pack(fill="x", pady=(p(10) if i == 0 else p(6), 0))
            text = tk.Frame(card, bg=CARD)
            text.pack(side="left", fill="x", expand=True)
            tk.Label(text, text=title, font=(font, 10, "bold"), fg=INK if enabled else MUTED, bg=CARD).pack(anchor="w")
            tk.Label(text, text=desc, font=(font, 8), fg=MUTED, bg=CARD, wraplength=p(290),
                     justify="left").pack(anchor="w")
            sw = Switch(card, app, bool(value), change, enabled)
            sw.c.pack(side="right", padx=(p(10), 0))
            self.switches.append(sw)

        link = tk.Frame(win, bg=CARD, padx=p(14), pady=p(10), highlightthickness=1, highlightbackground="#F0E2CC")
        link.pack(fill="x", pady=(p(6), 0))
        text = tk.Frame(link, bg=CARD)
        text.pack(side="left", fill="x", expand=True)
        tk.Label(text, text="Phone link", font=(font, 10, "bold"), fg=INK, bg=CARD).pack(anchor="w")
        tk.Label(text, text="Phones keep working without rescanning. Make a new link to disconnect them all.",
                 font=(font, 8), fg=MUTED, bg=CARD, wraplength=p(260), justify="left").pack(anchor="w")
        self._button(link, "New link", self._new_link).pack(side="right", padx=(p(10), 0))

        foot = tk.Frame(win, bg=BG)
        foot.pack(fill="x", pady=(p(14), 0))
        tk.Label(foot, text=f"ShutterShuttle {__version__}", font=(font, 9), fg=MUTED, bg=BG).pack(side="left")
        self.check_btn = self._button(foot, "Check for updates", self._check)
        self.check_btn.pack(side="right")

        app.center(win)
        try:
            win.attributes("-alpha", 0.0)
            app.animate(0.22, lambda q: win.winfo_exists() and win.attributes("-alpha", q))
        except tk.TclError:
            pass

    def _button(self, parent, text, command):
        p = lambda n: round(self.app.p(n))  # noqa: E731
        b = tk.Button(parent, text=text, command=command, relief="flat", borderwidth=0, cursor="hand2",
                      font=(self.app.font, 9, "bold"), bg=CREAM, fg="#1c1917", activebackground=CREAM_HOVER,
                      padx=p(12), pady=p(4))
        b.bind("<Enter>", lambda _e: b.configure(bg=CREAM_HOVER))
        b.bind("<Leave>", lambda _e: b.configure(bg=CREAM))
        return b

    def _new_link(self) -> None:
        if messagebox.askyesno(config.APP_NAME, "Make a new phone link?\n\nPhones that saved the old link (or "
                               "added it to their Home Screen) will need to scan the new QR code.", parent=self.win):
            self.app.new_link()

    def _check(self) -> None:
        self.check_btn.configure(text="Checking…", state="disabled")
        self.app.check_for_update_now(lambda msg: self.win.winfo_exists() and self.check_btn.configure(
            text=msg, state="normal"))

    def exists(self) -> bool:
        try:
            return bool(self.win.winfo_exists())
        except tk.TclError:
            return False

    def lift(self) -> None:
        self.win.deiconify()
        self.win.lift()
        self.win.focus_force()
