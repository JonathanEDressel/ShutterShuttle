"""Settings: a small card of animated toggle switches, plus theme and language pickers."""

from __future__ import annotations

import os
import tkinter as tk
from tkinter import messagebox

from . import __version__, config, i18n, theme, winextras
from .i18n import _

BG = CARD = INK = MUTED = ACCENT = ACCENT_DARK = OFF = OFF_DISABLED = CREAM = CREAM_HOVER = SOFT_EDGE = ""
ON_ACCENT = ""
theme.register(globals())

TEXT_WIDTH = 380     # description wrap width (logical px)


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
            self.c.itemconfigure(self.track, fill=OFF_DISABLED)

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


class Segmented:
    """A pill with a few choices; the highlight slides to the one you pick, then on_change runs."""

    def __init__(self, parent, app, options: list[tuple[str, str]], value: str, on_change):
        self.app, self.options, self.on_change = app, options, on_change
        p = app.p
        self.seg_w, self.h = 70, 28
        self.w = self.seg_w * len(options)
        self.c = c = tk.Canvas(parent, width=p(self.w), height=p(self.h), bg=CARD, highlightthickness=0, cursor="hand2")
        self._pill(0, 0, self.w, self.h, 14, CREAM)
        self.index = next((i for i, (k, _l) in enumerate(options) if k == value), 0)
        self.knob = self._pill(2, 2, self.seg_w - 2, self.h - 2, 12, ACCENT, tag="knob")
        c.move("knob", p(self.index * self.seg_w), 0)
        self.labels = []
        for i, (_k, label) in enumerate(options):
            self.labels.append(c.create_text(p(i * self.seg_w + self.seg_w / 2), p(self.h / 2), text=label,
                                             font=(app.font, 9, "bold")))
        self._paint()
        c.bind("<Button-1>", self._click)

    def _pill(self, x1, y1, x2, y2, r, fill, tag=""):
        p = self.app.p
        x1, y1, x2, y2, r = (p(v) for v in (x1, y1, x2, y2, r))
        pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2, x1, y2,
               x1, y2 - r, x1, y1 + r, x1, y1]
        return self.c.create_polygon(pts, smooth=True, fill=fill, outline="", tags=tag)

    def _paint(self) -> None:
        for i, item in enumerate(self.labels):
            self.c.itemconfigure(item, fill=ON_ACCENT if i == self.index else INK)

    def _click(self, e) -> None:
        i = min(len(self.options) - 1, max(0, int(e.x / self.app.p(self.seg_w))))
        if i == self.index:
            return
        start, self.index = self.index, i
        st = {"x": start * self.seg_w}

        def step(q: float) -> None:
            x = (start + (i - start) * q) * self.seg_w
            self.c.move("knob", self.app.p(x - st["x"]), 0)
            st["x"] = x
        self._paint()
        key = self.options[i][0]
        self.app.animate(0.22, step, lambda: self.app.root.after(60, lambda: self.on_change(key)))


class SettingsPanel:
    def __init__(self, app, fade: bool = True):
        self.app = app
        p = lambda n: round(app.p(n))  # noqa: E731
        win = self.win = tk.Toplevel(app.root, bg=BG, padx=p(22), pady=p(16))
        win.title(_("ShutterShuttle settings"))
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
        tk.Label(head, text=_(" Settings"), font=(font, 15, "bold"), fg=INK, bg=BG).pack(side="left")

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
            card = self._card(win, first=i == 0)
            text = tk.Frame(card, bg=CARD)
            text.pack(side="left", fill="x", expand=True)
            tk.Label(text, text=_(title), font=(font, 10, "bold"), fg=INK if enabled else MUTED, bg=CARD).pack(anchor="w")
            tk.Label(text, text=_(desc), font=(font, 8), fg=MUTED, bg=CARD, wraplength=p(TEXT_WIDTH),
                     justify="left").pack(anchor="w")
            sw = Switch(card, app, bool(value), change, enabled)
            sw.c.pack(side="right", padx=(p(10), 0))
            self.switches.append(sw)

        # Theme and language share one card
        looks = self._card(win)
        left = tk.Frame(looks, bg=CARD)
        left.pack(side="left", fill="x", expand=True)
        tk.Label(left, text=_("Theme"), font=(font, 10, "bold"), fg=INK, bg=CARD).pack(anchor="w", pady=(0, p(4)))
        self.theme_pick = Segmented(left, app, [("auto", _("Auto")), ("light", _("Light")), ("dark", _("Dark"))],
                                    cfg.get("theme", "auto"), app.set_theme)
        self.theme_pick.c.pack(anchor="w")
        right = tk.Frame(looks, bg=CARD)
        right.pack(side="right")
        tk.Label(right, text=_("Language"), font=(font, 10, "bold"), fg=INK, bg=CARD).pack(anchor="w", pady=(0, p(4)))
        self.lang_pick = self._language_menu(right, cfg.get("language", "auto"))
        self.lang_pick.pack(anchor="w", ipady=p(2))

        link = self._card(win)
        text = tk.Frame(link, bg=CARD)
        text.pack(side="left", fill="x", expand=True)
        tk.Label(text, text=_("Phone link"), font=(font, 10, "bold"), fg=INK, bg=CARD).pack(anchor="w")
        tk.Label(text, text=_("Phones keep working without rescanning. Make a new link to disconnect them all."),
                 font=(font, 8), fg=MUTED, bg=CARD, wraplength=p(TEXT_WIDTH - 40), justify="left").pack(anchor="w")
        self._button(link, _("New link"), self._new_link).pack(side="right", padx=(p(10), 0))

        foot = tk.Frame(win, bg=BG)
        foot.pack(fill="x", pady=(p(12), 0))
        tk.Label(foot, text=f"ShutterShuttle {__version__}", font=(font, 9), fg=MUTED, bg=BG).pack(side="left")
        self.check_btn = self._button(foot, _("Check for updates"), self._check)
        self.check_btn.pack(side="right")

        app.center(win)
        winextras.set_dark_titlebar(win, theme.dark)
        if fade:
            try:
                win.attributes("-alpha", 0.0)
                app.animate(0.22, lambda q: win.winfo_exists() and win.attributes("-alpha", q))
            except tk.TclError:
                pass

    def _card(self, parent, first: bool = False) -> tk.Frame:
        p = lambda n: round(self.app.p(n))  # noqa: E731
        card = tk.Frame(parent, bg=CARD, padx=p(14), pady=p(8), highlightthickness=1, highlightbackground=SOFT_EDGE)
        card.pack(fill="x", pady=(p(10) if first else p(6), 0))
        return card

    def _button(self, parent, text, command):
        p = lambda n: round(self.app.p(n))  # noqa: E731
        b = tk.Button(parent, text=text, command=command, relief="flat", borderwidth=0, cursor="hand2",
                      font=(self.app.font, 9, "bold"), bg=CREAM, fg=INK, activebackground=CREAM_HOVER,
                      activeforeground=INK, disabledforeground=MUTED, padx=p(12), pady=p(4))
        b.bind("<Enter>", lambda _e: b.configure(bg=CREAM_HOVER))
        b.bind("<Leave>", lambda _e: b.configure(bg=CREAM))
        return b

    def _language_menu(self, parent, value: str) -> tk.Button:
        """A drop-down button: "🌐 Français ▾" that opens a list of every language, each in its own name."""
        p = lambda n: round(self.app.p(n))  # noqa: E731
        system = i18n.LANGUAGES.get(i18n.system_choice(), "English")
        label = (lambda v: f"🌐  {_('Auto')} ({system})  ▾" if v == "auto" else f"🌐  {i18n.LANGUAGES.get(v, v)}  ▾")
        btn = self._button(parent, label(value), None)
        btn.configure(font=(self.app.font, 9, "bold"), padx=p(12), width=0, anchor="w")
        choice = tk.StringVar(value=value)
        menu = tk.Menu(btn, tearoff=0, font=(self.app.font, 10), bg=CARD, fg=INK, activebackground=CREAM,
                       activeforeground=INK, selectcolor=ACCENT_DARK, relief="flat", borderwidth=1)

        def pick() -> None:
            v = choice.get()
            btn.configure(text=label(v))
            self.app.root.after(10, lambda: self.app.set_language(v))
        menu.add_radiobutton(label=f"{_('Auto')} ({system})", variable=choice, value="auto", command=pick)
        menu.add_separator()
        for code, name in i18n.LANGUAGES.items():
            menu.add_radiobutton(label=name, variable=choice, value=code, command=pick)

        def open_menu() -> None:
            menu.tk_popup(btn.winfo_rootx(), btn.winfo_rooty() + btn.winfo_height())
            try:
                menu.grab_release()
            except tk.TclError:
                pass
        btn.configure(command=open_menu)
        self.lang_menu = menu
        return btn

    def _new_link(self) -> None:
        if messagebox.askyesno(config.APP_NAME, _("Make a new phone link?\n\nPhones that saved the old link (or "
                                                  "added it to their Home Screen) will need to scan the new QR code."),
                               parent=self.win):
            self.app.new_link()

    def _check(self) -> None:
        self.check_btn.configure(text=_("Checking…"), state="disabled")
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
