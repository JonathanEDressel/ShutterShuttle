"""The "new version" dialog: a rounded card with a flying logo, twinkling stars, a version hop and a striped
progress bar. All drawing happens on one canvas and is driven by the app's animation loop."""

from __future__ import annotations

import math
import os
import random
import sys
import tkinter as tk

from . import __version__, theme
from .i18n import _

KEY = "#FF00FE"              # painted areas in this colour are see-through (gives the card rounded corners)
BG = CARD_EDGE = DLG_SHADOW = INK = MUTED = ACCENT = ACCENT_DARK = DEEP = OK = BAD = ""
CHIP_BG = OK_SOFT = TRACK = CREAM_HOVER = ON_ACCENT = ""
theme.register(globals())
CONFETTI = ["#F59E0B", "#EA580C", "#16A34A", "#3B82F6", "#EC4899", "#A855F7"]
DW, DH = 460, 452            # logical size
BANNER_H = 168


def _ease_back(p: float) -> float:
    c = 1.7
    return 1 + (c + 1) * (p - 1) ** 3 + c * (p - 1) ** 2


class UpdateDialog:
    def __init__(self, app, info: dict, on_update, on_later, on_page):
        self.app, self.info = app, info
        self.on_update, self.on_later, self.on_page = on_update, on_later, on_page
        self.p = app.p
        self.font = app.font
        self.state = "ask"
        self.closed = False
        self.t0 = app.now()
        self.pct = 0.0
        self.shown_pct = 0.0

        win = self.win = tk.Toplevel(app.root)
        win.withdraw()
        win.title("ShutterShuttle update")
        win.resizable(False, False)
        rounded = sys.platform == "win32"
        if rounded:
            win.overrideredirect(True)
            win.attributes("-transparentcolor", KEY)
            win.attributes("-topmost", True)   # borderless, no taskbar button: never let it hide behind
        try:
            win.iconbitmap(os.path.join(app.assets, "icon.ico"))
        except tk.TclError:
            pass
        win.transient(app.root)
        c = self.c = tk.Canvas(win, width=self.p(DW), height=self.p(DH), bg=KEY if rounded else BG,
                               highlightthickness=0)
        c.pack()
        self._draw()
        self._place()
        win.deiconify()
        win.lift()
        win.focus_force()
        win.bind("<Escape>", lambda _e: self.later())
        win.bind("<Return>", lambda _e: self.state == "ask" and self.update())
        app.frame_hooks.append(self._frame)
        self._enter()

    # ---- drawing helpers -------------------------------------------------------------------
    def rr(self, x1, y1, x2, y2, r, **kw):
        p = self.p
        x1, y1, x2, y2, r = (p(v) for v in (x1, y1, x2, y2, r))
        pts = [x1 + r, y1, x1 + r, y1, x2 - r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y1 + r, x2, y2 - r,
               x2, y2 - r, x2, y2, x2 - r, y2, x2 - r, y2, x1 + r, y2, x1 + r, y2, x1, y2, x1, y2 - r,
               x1, y2 - r, x1, y1 + r, x1, y1 + r, x1, y1]
        return self.c.create_polygon(pts, smooth=True, **kw)

    def text(self, x, y, text, size=10, weight="normal", fill=None, **kw):
        return self.c.create_text(self.p(x), self.p(y), text=text, font=(self.font, size, weight), fill=fill or INK,
                                  **kw)

    def button(self, x1, y1, x2, y2, label, command, primary=True, tag=None):
        tag = tag or f"b{random.randrange(1 << 30)}"
        fill, hover, ink = (ACCENT, ACCENT_DARK, ON_ACCENT) if primary else (BG, CREAM_HOVER, MUTED)
        if primary:
            self.rr(x1, y1 + 5, x2, y2 + 5, (y2 - y1) / 2, fill=ACCENT_DARK, outline="", tags=(tag, "btns"))
        bg = self.rr(x1, y1, x2, y2, (y2 - y1) / 2, fill=fill, outline="", tags=(tag, "btns"))
        self.text((x1 + x2) / 2, (y1 + y2) / 2, label, 11, "bold", ink, tags=(tag, "btns"))
        c = self.c
        c.tag_bind(tag, "<Enter>", lambda _e: (c.itemconfigure(bg, fill=hover), c.configure(cursor="hand2")))
        c.tag_bind(tag, "<Leave>", lambda _e: (c.itemconfigure(bg, fill=fill), c.configure(cursor="")))
        c.tag_bind(tag, "<Button-1>", lambda _e: command())
        return tag

    # ---- layout ----------------------------------------------------------------------------
    def _draw(self) -> None:
        c, p = self.c, self.p
        self.rr(12, 16, DW - 2, DH - 2, 28, fill=DLG_SHADOW, outline="", tags="card")                  # shadow
        self.rr(4, 4, DW - 10, DH - 10, 28, fill=BG, outline=CARD_EDGE, width=p(2), tags="card")
        # Banner: rounded top, square bottom, warm circles and twinkling stars
        self.rr(4, 4, DW - 10, BANNER_H, 28, fill=ACCENT, outline="", tags=("card", "banner"))
        c.create_rectangle(p(4), p(BANNER_H - 30), p(DW - 10), p(BANNER_H), fill=ACCENT, outline="", tags=("card", "banner"))
        for cx, cy, r, col in ((70, 60, 46, "#FBB13C"), (DW - 80, 118, 60, "#F28C0F"), (DW - 150, 30, 22, "#FBBF24")):
            c.create_oval(p(cx - r), p(cy - r), p(cx + r), p(cy + r), fill=col, outline="", tags=("card", "banner"))
        self.stars = []
        rnd = random.Random(7)
        for _i in range(14):
            x, y = rnd.uniform(24, DW - 30), rnd.uniform(18, BANNER_H - 20)
            if abs(x - DW / 2) < 70 and 40 < y < 135:
                continue
            item = c.create_oval(0, 0, 0, 0, fill="#FFF7E0", outline="", tags=("card", "banner"))
            self.stars.append((item, x, y, rnd.uniform(1.4, 3.2), rnd.uniform(0, math.tau)))
        self.speed = [c.create_line(0, 0, 0, 0, fill="#FFF3D6", width=p(4), capstyle="round", tags=("card", "banner"))
                      for _i in range(3)]
        shrink = max(1, round(256 / (92 * self.app.scale)))
        self.logo_img = tk.PhotoImage(file=os.path.join(self.app.assets, "logo-256.png")).subsample(shrink)
        self.logo = c.create_image(p(DW / 2 - 3), p(86), image=self.logo_img, tags=("card", "banner"))
        # close (later)
        close = "close"
        c.create_oval(p(DW - 48), p(18), p(DW - 22), p(44), fill="#F7B24A", outline="", tags=("card", close))
        c.create_text(p(DW - 35), p(31), text="✕", font=(self.font, 10, "bold"), fill="#FFF8EE", tags=("card", close))
        c.tag_bind(close, "<Button-1>", lambda _e: self.later())
        c.tag_bind(close, "<Enter>", lambda _e: c.configure(cursor="hand2"))
        c.tag_bind(close, "<Leave>", lambda _e: c.configure(cursor=""))
        for tag in ("banner",):
            c.tag_bind(tag, "<ButtonPress-1>", self._drag_start)
            c.tag_bind(tag, "<B1-Motion>", self._drag_move)

        # Title + version hop
        self.title = self.text(DW / 2 - 3, 200, _("A fresh version is here!"), 17, "bold", tags="card")
        old, new = f"v{__version__}", f"v{self.info['version']}"
        self.rr(DW / 2 - 118, 224, DW / 2 - 40, 250, 13, fill=CHIP_BG, outline="", tags="card")
        self.text(DW / 2 - 79, 237, old, 10, "bold", MUTED, tags="card")
        self.arrow = self.text(DW / 2 - 3, 237, "➜", 14, "bold", ACCENT, tags="card")
        self.new_chip = self.rr(DW / 2 + 34, 224, DW / 2 + 112, 250, 13, fill=OK, outline="", tags="card")
        self.text(DW / 2 + 73, 237, new, 10, "bold", "#FFFFFF", tags="card")

        # What's new
        lines = [ln.strip() for ln in (self.info.get("notes") or "").splitlines()]
        bullets = [ln for ln in lines if ln.startswith(("- ", "* "))] or [ln for ln in lines if ln]
        notes = []
        for ln in bullets:
            ln = ln.strip("-*# ").replace("**", "").replace("`", "")
            head, _sep, rest = ln.partition(":")
            notes.append(head if rest and len(head) < 40 else ln)
        notes = [n if len(n) <= 52 else n[:51] + "…" for n in notes][:4] or [_("Fixes and improvements")]
        self.note_items = []
        y = 280
        for n in notes:
            dot = c.create_oval(p(64), p(y - 9), p(82), p(y + 9), fill=OK_SOFT, outline="", tags="card")
            tick = c.create_text(p(73), p(y), text="✓", font=(self.font, 9, "bold"), fill=OK, tags="card")
            label = c.create_text(p(92), p(y), text=n, anchor="w", font=(self.font, 10), fill=BG, tags="card")
            self.note_items.append((dot, tick, label))
            y += 25
        self.notes_bottom = y

        # Buttons / progress area
        self.status = self.text(DW / 2 - 3, 376, "", 10, "bold", INK, tags="card")
        self.substatus = self.text(DW / 2 - 3, 418, "", 9, "normal", MUTED, tags="card")
        self._ask_buttons()

    def _ask_buttons(self) -> None:
        self.c.delete("btns")
        self.c.itemconfigure(self.status, text="")
        self.c.itemconfigure(self.substatus, text=_("It only takes a few seconds, then ShutterShuttle restarts."))
        self.pulse = self.rr(DW / 2 - 140, 370, DW / 2 + 20, 410, 20, fill="", outline=ACCENT, width=self.p(2),
                             tags=("card", "btns"))
        self.button(DW / 2 - 140, 370, DW / 2 + 20, 410, _("Update now"), self.update, True, tag="upd")
        self.button(DW / 2 + 34, 370, DW / 2 + 134, 410, _("Later"), self.later, False, tag="later")
        self.c.tag_raise("upd")

    def _place(self) -> None:
        root = self.app.root
        self.win.update_idletasks()
        w, h = self.p(DW), self.p(DH)
        if root.winfo_viewable():
            x = root.winfo_rootx() + (root.winfo_width() - w) // 2
            y = root.winfo_rooty() + (root.winfo_height() - h) // 2
        else:
            x = (self.win.winfo_screenwidth() - w) // 2
            y = (self.win.winfo_screenheight() - h) // 2
        self.win.geometry(f"+{int(max(0, x))}+{int(max(0, y))}")

    def _drag_start(self, e) -> None:
        self._drag = (e.x_root - self.win.winfo_x(), e.y_root - self.win.winfo_y())

    def _drag_move(self, e) -> None:
        dx, dy = self._drag
        self.win.geometry(f"+{e.x_root - dx}+{e.y_root - dy}")

    # ---- animation -------------------------------------------------------------------------
    def _enter(self) -> None:
        c, p = self.c, self.p
        state = {"y": 26.0}
        c.move("card", 0, p(26))
        try:
            self.win.attributes("-alpha", 0.0)
        except tk.TclError:
            pass

        def step(q: float) -> None:
            y = 26 * (1 - _ease_back(q))
            c.move("card", 0, p(y - state["y"]))
            state["y"] = y
            try:
                self.win.attributes("-alpha", min(1.0, q * 1.6))
            except tk.TclError:
                pass
        self.app.animate(0.45, step, ease=lambda q: q)
        for i, (dot, tick, label) in enumerate(self.note_items):    # what's-new lines slide in one by one
            def slide(q, label=label, dot=dot, tick=tick, st={"x": 24.0}):
                x = 24 * (1 - q)
                for it in (dot, tick, label):
                    c.move(it, p(x - st["x"]), 0)
                st["x"] = x
                c.itemconfigure(label, fill=self.app.mix(BG, INK, q))
            for it in (dot, tick, label):
                c.move(it, p(24), 0)
            self.app.root.after(350 + 110 * i, lambda s=slide: self.app.animate(0.4, s))

    def _frame(self) -> None:
        if self.closed or not self.win.winfo_exists():
            return
        c, p = self.c, self.p
        t = self.app.now() - self.t0
        busy = self.state in ("download", "install")
        for item, x, y, r, ph in self.stars:                      # twinkle
            s = r * (0.55 + 0.45 * math.sin(t * 2.6 + ph))
            c.coords(item, p(x - s), p(y - s), p(x + s), p(y + s))
        bob = math.sin(t * (7 if busy else 2.4)) * (2 if busy else 5)
        wob = math.sin(t * 22) * 2.2 if busy else 0
        lx, ly = DW / 2 - 3 + wob, 86 + bob - (6 if busy else 0) + (0 if self.state != "done" else -12)
        c.coords(self.logo, p(lx), p(ly))
        for i, line in enumerate(self.speed):                      # speed lines streaming behind the logo
            speed = 3.2 if busy else 1.2
            phase = (t * speed + i / 3) % 1
            yy = ly - 18 + i * 18
            x2 = lx - 58 - phase * 46
            c.coords(line, p(x2), p(yy), p(x2 - 22 + 8 * i), p(yy))
            c.itemconfigure(line, fill=self.app.mix("#FFF3D6", ACCENT, phase))
        c.coords(self.arrow, p(DW / 2 - 3 + 4 * math.sin(t * 5)), p(237))
        if self.state == "ask" and c.type(self.pulse):              # the Update button breathes
            k = (t % 1.6) / 1.6
            g = 8 * k
            c.coords(self.pulse, *self._rr_points(DW / 2 - 140 - g, 370 - g, DW / 2 + 20 + g, 410 + g, 20 + g))
            c.itemconfigure(self.pulse, outline=self.app.mix(ACCENT, BG, k))
        if self.state == "download":
            self.shown_pct += (self.pct - self.shown_pct) * 0.18
            x2 = 70 + (DW - 160) * self.shown_pct / 100
            c.coords(self.fill, *self._rr_points(70, 392, max(x2, 84), 408, 8))
            c.coords(self.stripes, p(76), p(400), p(max(x2 - 6, 78)), p(400))
            c.itemconfigure(self.stripes, dashoffset=int(-t * 40) % 16)

    def _rr_points(self, x1, y1, x2, y2, r):
        p = self.p
        x1, y1, x2, y2, r = (p(v) for v in (x1, y1, x2, y2, r))
        return [x1 + r, y1, x1 + r, y1, x2 - r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y1 + r, x2, y2 - r,
                x2, y2 - r, x2, y2, x2 - r, y2, x2 - r, y2, x1 + r, y2, x1 + r, y2, x1, y2, x1, y2 - r,
                x1, y2 - r, x1, y1 + r, x1, y1 + r, x1, y1]

    # ---- states ------------------------------------------------------------------------------
    def update(self) -> None:
        if self.state != "ask" and self.state != "error":
            return
        self.state = "download"
        self.pct = self.shown_pct = 0
        c = self.c
        c.delete("btns")
        self.rr(70, 392, DW - 90, 408, 8, fill=TRACK, outline="", tags=("card", "prog"))
        self.fill = self.rr(70, 392, 84, 408, 8, fill=ACCENT, outline="", tags=("card", "prog"))
        self.stripes = c.create_line(0, 0, 0, 0, fill="#FCD34D", width=self.p(10), dash=(8, 8), tags=("card", "prog"))
        c.itemconfigure(self.status, text=_("Downloading…"), fill=INK)
        c.coords(self.status, self.p(DW / 2 - 3), self.p(372))
        c.itemconfigure(self.substatus, text="")
        self.on_update()

    def progress(self, got: int, total: int) -> None:
        if self.closed or self.state != "download":
            return
        self.pct = 100 * got / total if total else 0
        self.c.itemconfigure(self.status, text=_("Downloading…  {pct}%", pct=int(self.pct)))
        self.c.itemconfigure(self.substatus, text=_("{got} of {total} MB", got=f"{got / 1048576:.1f}",
                                                         total=f"{total / 1048576:.1f}"))

    def ready(self, then) -> None:
        """Download finished: celebrate, then hand over to the installer."""
        if self.closed:
            return then()
        self.state = "done"
        self.pct = 100
        c = self.c
        c.itemconfigure(self.fill, fill=OK)
        c.itemconfigure(self.stripes, fill="#86EFAC")
        c.itemconfigure(self.status, text=_("All set! Restarting on the new version…"), fill=OK)
        c.itemconfigure(self.substatus, text="")
        self._confetti()
        self.app.root.after(1300, then)

    def error(self, message: str) -> None:
        if self.closed:
            return
        self.state = "error"
        c = self.c
        c.delete("prog")
        c.itemconfigure(self.status, text=_("The update didn't work"), fill=BAD)
        c.coords(self.status, self.p(DW / 2 - 3), self.p(348))
        msg = message if len(message) < 70 else message[:69] + "…"
        c.itemconfigure(self.substatus, text=msg)
        c.coords(self.substatus, self.p(DW / 2 - 3), self.p(420))
        self.button(DW / 2 - 150, 366, DW / 2 - 10, 404, _("Try again"), self.update, True)
        self.button(DW / 2 + 4, 366, DW / 2 + 144, 404, _("Get it on GitHub"), self.on_page, False)
        self.app.shake(self.c, "card", self.win)

    def _confetti(self) -> None:
        c, p = self.c, self.p
        bits = []
        for _i in range(60):
            size = random.uniform(4, 8)
            x, y = DW / 2, 360
            item = c.create_rectangle(p(x), p(y), p(x + size), p(y + size * random.uniform(.6, 1.4)),
                                      fill=random.choice(CONFETTI), outline="")
            bits.append([item, random.uniform(-220, 220), random.uniform(-420, -200), 0.0, 0.0])
        dur = 1.3

        def step(q: float) -> None:
            tt = q * dur
            for b in bits:
                item, vx, vy, ox, oy = b
                nx, ny = vx * tt, vy * tt + 0.5 * 700 * tt * tt
                c.move(item, p(nx - ox), p(ny - oy))
                b[3], b[4] = nx, ny
        self.app.animate(dur, step, lambda: [c.delete(b[0]) for b in bits], ease=lambda q: q)

    def later(self) -> None:
        if self.state in ("download", "done"):
            return
        self.close()
        self.on_later()

    def close(self) -> None:
        if self.closed:
            return
        self.closed = True
        if self._frame in self.app.frame_hooks:
            self.app.frame_hooks.remove(self._frame)
        try:
            self.win.destroy()
        except tk.TclError:
            pass
