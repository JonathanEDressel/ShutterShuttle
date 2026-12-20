"""Desktop window: one compact, animated screen. Scan the code, watch photos fly into the folder."""

from __future__ import annotations

import faulthandler
import itertools
import math
import os
import queue
import random
import socket
import subprocess
import sys
import threading
import time
import tkinter as tk
import traceback
import webbrowser
from tkinter import filedialog, messagebox

import qrcode

from . import config, media, support, updater, winextras
from .server import ShuttleServer
from .settings_panel import SettingsPanel
from .tray import Tray
from .update_dialog import UpdateDialog

ASSETS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")

BG = "#FFF8EE"
CARD = "#FFFFFF"
CREAM = "#FBEEDA"
CREAM_HOVER = "#F5E0C0"
INK = "#1F2937"
MUTED = "#8A8F98"
ACCENT = "#F59E0B"
ACCENT_DARK = "#D97706"
DEEP = "#EA580C"
OK = "#16A34A"
BAD = "#DC2626"
PINK = "#EC4899"
CONFETTI = ["#F59E0B", "#EA580C", "#16A34A", "#3B82F6", "#EC4899", "#A855F7"]
FONT = "Segoe UI" if sys.platform == "win32" else "Helvetica"

W, H = 720, 540                 # window size in logical (96-dpi) pixels
FOLDER = (500, 150)             # folder icon centre
FLIGHT_FROM = (284, 226)        # right edge of the QR card
FLIGHT_VIA = (392, 30)          # arc control point
STATUS_Y = 300                  # live status line (waiting / receiving / total)
FEED_Y = (324, 346, 368)        # three lines of recent arrivals
GALLERY = (24, 432, 700, 532)   # thumbnail strip of recent arrivals
THUMB, THUMB_STEP = 64, 74
GAL_LEFT, GAL_RIGHT = 38, 686   # visible area inside the strip
UPDATE_EVERY_MS = 15 * 60 * 1000


# ---- small helpers -------------------------------------------------------------------------
def ease_out(p: float) -> float:
    return 1 - (1 - p) ** 3


def ease_in_out(p: float) -> float:
    return 4 * p ** 3 if p < 0.5 else 1 - (-2 * p + 2) ** 3 / 2


def linear(p: float) -> float:
    return p


def mix(a: str, b: str, t: float) -> str:
    ra, ga, ba = (int(a[i:i + 2], 16) for i in (1, 3, 5))
    rb, gb, bb = (int(b[i:i + 2], 16) for i in (1, 3, 5))
    return "#%02x%02x%02x" % (round(ra + (rb - ra) * t), round(ga + (gb - ga) * t), round(ba + (bb - ba) * t))


def lan_addresses() -> list[str]:
    """IPv4 addresses a phone on the same network could reach, best guess first."""
    found: list[str] = []
    try:
        # Connecting a UDP socket sends nothing; it just asks the OS which interface it would route through.
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))
            found.append(s.getsockname()[0])
    except OSError:
        pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            found.append(info[4][0])
    except OSError:
        pass
    usable: list[str] = []
    for ip in found:
        if ip not in usable and not ip.startswith(("127.", "169.254.", "0.")):
            usable.append(ip)
    return usable or ["127.0.0.1"]


def human_size(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} GB"


def shorten(text: str, limit: int, keep_end: bool = False) -> str:
    if len(text) <= limit:
        return text
    return "…" + text[-(limit - 1):] if keep_end else text[: limit - 1] + "…"


def reveal(path: str, select: bool = False) -> None:
    """Open a folder, or show a file selected in its folder."""
    if sys.platform == "win32":
        if select:
            subprocess.Popen(f'explorer /select,"{os.path.normpath(path)}"')
        else:
            os.startfile(path)  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.Popen(["open", "-R", path] if select else ["open", path])
    else:
        subprocess.Popen(["xdg-open", os.path.dirname(path) if select else path])


screen_locked = winextras.screen_locked


def log(text: str) -> None:
    try:
        with open(config.LOG_PATH, "a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')}  {text.rstrip()}\n")
    except OSError:
        pass


# ---- the app ----------------------------------------------------------------------------------
class App:
    assets = ASSETS
    font = FONT
    mix = staticmethod(mix)

    def __init__(self, root: tk.Tk, start_hidden: bool = False):
        self.root = root
        self.scale = root.winfo_fpixels("1i") / 96
        self.cfg = config.load()
        self.events: queue.Queue[dict] = queue.Queue()
        self.tweens: list[list] = []
        self.ids = itertools.count()
        self.t0 = time.perf_counter()
        self.flights = 0
        self.last_flight = 0.0
        self.last_confetti = 0.0
        self.active: dict[int, list] = {}   # upload id -> [name, size, received]
        self.total_bytes = 0
        self.heart_size = 0
        self.ants = 0
        self.count = 0
        self.sent_count = 0
        self.feed: list[int] = []
        self.hidden = False
        self.hidden_checked = 0.0
        self.update_info: dict | None = None
        self.update_dialog: UpdateDialog | None = None
        self.declined: set[str] = set()          # versions the user said "Later" to (this session)
        self.update_cb = None                    # Settings' "Check for updates" wants to hear the result
        self.frame_hooks: list = []              # per-frame callbacks (e.g. the update dialog's animations)
        self.phones: dict[str, str] = {}
        self.settings_win: SettingsPanel | None = None
        self.menu_open = False
        self.thumbs: list[dict] = []             # gallery tiles, newest first
        self.gal_offset = 0.0
        self.thumb_jobs: queue.Queue[str] = queue.Queue()
        self.note = {"count": 0, "bytes": 0, "phones": set(), "due": False}

        folder = self.cfg["folder"]
        try:
            os.makedirs(folder, exist_ok=True)
        except OSError:
            folder = config.default_folder()
            os.makedirs(folder, exist_ok=True)
        self.cfg["folder"] = folder

        self.addresses = lan_addresses()
        self.addr_index = 0
        self.ssl_context = None
        try:   # HTTPS lets the iPhone "Save to Photos"; without it everything else still works
            from . import tls
            self.ssl_context = tls.server_context(self.addresses)
        except Exception:  # noqa: BLE001
            log("HTTPS unavailable:\n" + traceback.format_exc())

        if not self.cfg.get("token"):              # one link per PC, so phones don't need to rescan
            self.cfg["token"] = ShuttleServer.new_token()
            config.save(self.cfg)
        self.server = ShuttleServer(folder, self.events.put, token=self.cfg["token"], settings=self.cfg)
        try:
            self.server.start(int(self.cfg.get("port", 8765)), ssl_context=self.ssl_context)
        except OSError as exc:
            messagebox.showerror(config.APP_NAME, f"Couldn't start the receiver:\n{exc}")
            raise SystemExit(1)

        self._setup_window()
        self._draw_scene()
        self._refresh_qr()
        self.tray = Tray(os.path.join(ASSETS, "logo-256.png"), lambda a: self.events.put({"type": "ui", "action": a}))
        self.tray_ok = self.tray.start()
        root.protocol("WM_DELETE_WINDOW", self._close_window)
        root.bind("<Control-v>", lambda _e: self._send_clipboard())
        root.bind("<Escape>", lambda _e: self._close_menu())
        self._build_context_menu()
        self.c.bind("<Button-3>", self._show_context_menu)          # right-click anywhere in the window
        root.bind("<Shift-F10>", self._show_context_menu)           # keyboard equivalent
        for keysym in ("<App>", "<Menu>"):                          # the keyboard's menu key (name varies by OS)
            try:
                root.bind(keysym, self._show_context_menu)
            except tk.TclError:
                pass
        self.drop = winextras.FileDrop(self.c, lambda paths: self.events.put({"type": "ui", "action": "drop",
                                                                               "paths": paths}))
        threading.Thread(target=self._thumb_worker, name="thumbs", daemon=True).start()
        if start_hidden and self.tray_ok:
            root.withdraw()
        root.after(100, self._poll)
        root.after(16, self._tick)
        updater.cleanup_after_update()
        root.after(15000, updater.cleanup_after_update)   # in case the old copy was still closing
        root.after(4000, self._schedule_update_check)

    # ---- small shared helpers (also used by the settings panel and update dialog) ------------
    def now(self) -> float:
        return time.perf_counter()

    def center(self, win: tk.Toplevel) -> None:
        win.update_idletasks()
        x = self.root.winfo_rootx() + (self.root.winfo_width() - win.winfo_width()) // 2
        y = self.root.winfo_rooty() + max(0, (self.root.winfo_height() - win.winfo_height()) // 2)
        win.geometry(f"+{max(0, x)}+{max(0, y)}")

    def shake(self, canvas, tag, _win=None) -> None:
        state = {"x": 0.0}

        def step(q: float) -> None:
            x = 10 * math.sin(q * 6 * math.pi) * (1 - q)
            canvas.move(tag, self.p(x - state["x"]), 0)
            state["x"] = x
        self.animate(0.5, step, ease=linear)

    @property
    def url(self) -> str:
        return f"http://{self.addresses[self.addr_index]}:{self.server.port}/?k={self.server.token}"

    def p(self, n: float) -> float:
        return n * self.scale

    # ---- drawing primitives --------------------------------------------------------------
    def _rr(self, x1, y1, x2, y2, r, **kw) -> int:
        """Rounded rectangle in logical coordinates."""
        x1, y1, x2, y2, r = (self.p(v) for v in (x1, y1, x2, y2, r))
        pts = [x1 + r, y1, x1 + r, y1, x2 - r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y1 + r, x2, y2 - r,
               x2, y2 - r, x2, y2, x2 - r, y2, x2 - r, y2, x1 + r, y2, x1 + r, y2, x1, y2, x1, y2 - r,
               x1, y2 - r, x1, y1 + r, x1, y1 + r, x1, y1]
        return self.c.create_polygon(pts, smooth=True, **kw)

    def _clickable(self, tag: str, command) -> None:
        self.c.tag_bind(tag, "<Enter>", lambda _e: self.c.configure(cursor="hand2"))
        self.c.tag_bind(tag, "<Leave>", lambda _e: self.c.configure(cursor=""))
        self.c.tag_bind(tag, "<Button-1>", lambda _e: command())

    def _pill_button(self, x1, y1, x2, y2, text, command, primary=False) -> None:
        tag = f"btn{next(self.ids)}"
        fill, hover = (ACCENT, ACCENT_DARK) if primary else (CARD, CREAM_HOVER)
        bg = self._rr(x1, y1, x2, y2, (y2 - y1) / 2, fill=fill, outline="", tags=tag)
        self.c.create_text(self.p((x1 + x2) / 2), self.p((y1 + y2) / 2), text=text, tags=tag,
                           font=(FONT, 9, "bold"), fill="#1c1917")
        self._clickable(tag, command)
        self.c.tag_bind(tag, "<Enter>", lambda _e: self.c.itemconfigure(bg, fill=hover), add="+")
        self.c.tag_bind(tag, "<Leave>", lambda _e: self.c.itemconfigure(bg, fill=fill), add="+")

    # ---- scene -----------------------------------------------------------------------------
    def _setup_window(self) -> None:
        r = self.root
        r.title(config.APP_NAME)
        r.configure(bg=BG)
        r.resizable(False, False)
        try:
            if sys.platform == "win32":
                r.iconbitmap(default=os.path.join(ASSETS, "icon.ico"))
            else:
                r.iconphoto(True, tk.PhotoImage(file=os.path.join(ASSETS, "logo-256.png")))
        except tk.TclError:
            pass
        self.c = tk.Canvas(r, width=self.p(W), height=self.p(H), bg=BG, highlightthickness=0)
        self.c.pack()

    def _draw_scene(self) -> None:
        c, p = self.c, self.p

        # Header: bobbing logo + name
        shrink = max(1, round(256 / (52 * self.scale)))
        self.logo_img = tk.PhotoImage(file=os.path.join(ASSETS, "logo-256.png")).subsample(shrink)
        self.logo = c.create_image(p(52), p(48), image=self.logo_img)
        c.create_text(p(90), p(34), text="ShutterShuttle", anchor="w", font=(FONT, 20, "bold"), fill=INK)
        c.create_text(p(91), p(62), text="Phone photos, straight to this PC.", anchor="w",
                      font=(FONT, 10), fill=MUTED)

        # Update pill (appears when a new version is waiting) and the settings gear
        self._rr(318, 32, 410, 60, 14, fill="#FDE7F1", outline=PINK, width=p(1.5), tags=("updpill", "updpill_bg"))
        self.upd_text = c.create_text(p(364), p(46), text="★ Update", font=(FONT, 9, "bold"), fill=PINK, tags="updpill")
        c.itemconfigure("updpill", state="hidden")
        self._clickable("updpill", lambda: self._open_update_dialog(force=True))
        gear_bg = c.create_oval(p(420), p(30), p(452), p(62), fill=CARD, outline="#F8DDB0", width=p(1.5), tags="gear")
        self.gear = c.create_text(p(436), p(46), text="⚙", font=(FONT, 14), fill=ACCENT_DARK, tags="gear")
        self._clickable("gear", self._open_settings)
        c.tag_bind("gear", "<Enter>", lambda _e: c.itemconfigure(gear_bg, fill=CREAM), add="+")
        c.tag_bind("gear", "<Leave>", lambda _e: c.itemconfigure(gear_bg, fill=CARD), add="+")

        # Send to phone: pick files on the PC, they show up on the phone page
        send_bg = self._rr(462, 30, 592, 62, 16, fill=ACCENT, outline="", tags="send")
        self._rr(478, 38, 490, 55, 3, fill="", outline="#1c1917", width=p(1.6), tags="send")   # little phone
        c.create_line(p(482), p(52), p(486), p(52), fill="#1c1917", width=p(1.4), tags="send")
        c.create_text(p(538), p(46), text="Send to phone", font=(FONT, 9, "bold"), fill="#1c1917", tags="send")
        self._clickable("send", self._toggle_menu)
        c.tag_bind("send", "<Enter>", lambda _e: c.itemconfigure(send_bg, fill=ACCENT_DARK), add="+")
        c.tag_bind("send", "<Leave>", lambda _e: c.itemconfigure(send_bg, fill=ACCENT), add="+")
        self.badge_bg = c.create_oval(0, 0, 0, 0, fill=PINK, outline=BG, width=p(2), tags="badge", state="hidden")
        self.badge_text = c.create_text(p(590), p(31), text="", font=(FONT, 8, "bold"), fill=CARD, tags="badge",
                                        state="hidden")
        self._clickable("badge", self._clear_outbox)

        # Support button: a heart that beats now and then
        self._rr(604, 30, 700, 62, 16, fill=CARD, outline="#F9D3E5", width=p(1.5), tags="support")
        self.heart = c.create_text(p(628), p(46), text="♥", font=(FONT, 13), fill=PINK, tags="support")
        c.create_text(p(664), p(46), text="Support", font=(FONT, 9, "bold"), fill=INK, tags="support")
        self._clickable("support", self._open_support)
        self.support_win: tk.Toplevel | None = None

        # QR card
        self._rr(28, 101, 288, 421, 22, fill="#F3E3C8", outline="")
        self._rr(24, 96, 284, 416, 22, fill=CARD, outline="#F8DDB0", width=p(2))
        c.create_rectangle(p(40), p(112), p(268), p(340), fill=CARD, outline="", tags="qr")
        c.create_text(p(154), p(360), text="Scan with your iPhone camera", font=(FONT, 11, "bold"), fill=INK)
        self.subcaption = c.create_text(p(164), p(386), font=(FONT, 9), fill=MUTED, tags="net")
        self.ping_ring = c.create_oval(0, 0, 0, 0, outline=OK, width=p(1.5))
        self.ping_dot = c.create_oval(0, 0, 0, 0, fill=OK, outline="")
        self._update_subcaption()
        self._clickable("qr", self._copy_link)
        if len(self.addresses) > 1:
            self._clickable("net", self._next_address)

        # Dotted flight path from the card to the folder
        fx, fy = FOLDER
        self.path = c.create_line(p(FLIGHT_FROM[0] + 6), p(FLIGHT_FROM[1]), p(FLIGHT_VIA[0]), p(FLIGHT_VIA[1] + 40),
                                  p(fx - 58), p(fy - 10), smooth=True, fill="#EBCB98", width=p(3),
                                  dash=(2, 8), capstyle="round")

        self._draw_folder(fx, fy)

        # Counter + feed
        self.counter = c.create_text(p(fx), p(246), text="0", font=(FONT, 34, "bold"), fill=INK)
        self.counter_label = c.create_text(p(fx), p(276), text="files landed", font=(FONT, 10), fill=MUTED)
        self.status = c.create_text(p(fx), p(STATUS_Y), text="", font=(FONT, 10), fill=MUTED)

        # Destination pill
        self._rr(316, 380, 700, 416, 18, fill=CREAM, outline="")
        self.folder_label = c.create_text(p(334), p(398), anchor="w", font=(FONT, 9), fill=INK,
                                          text=shorten(self.server.folder, 34, keep_end=True))
        self._pill_button(556, 385, 626, 411, "Change", self._choose_folder, primary=True)
        self._pill_button(632, 385, 694, 411, "Open", lambda: reveal(self.server.folder))

        # Gallery strip of recent arrivals (scroll with the mouse wheel)
        gx1, gy1, gx2, gy2 = GALLERY
        self._rr(gx1, gy1, gx2, gy2, 18, fill=CREAM, outline="")
        c.create_text(p(gx1 + 16), p(gy1 + 13), text="RECENT ARRIVALS", anchor="w", font=(FONT, 7, "bold"), fill=MUTED)
        self.gal_empty = c.create_text(
            p((gx1 + gx2) / 2), p(gy1 + 56), font=(FONT, 9), fill=MUTED,
            text="Photos you receive will show up here  ·  drop files on this window to send them to your phone")
        c.create_rectangle(p(gx1 + 2), p(gy1 + 22), p(GAL_LEFT - 1), p(gy2 - 4), fill=CREAM, outline="", tags="galmask")
        c.create_rectangle(p(GAL_RIGHT + 1), p(gy1 + 22), p(gx2 - 2), p(gy2 - 4), fill=CREAM, outline="", tags="galmask")
        c.bind("<MouseWheel>", self._gallery_wheel)
        c.bind("<Button-4>", lambda e: self._gallery_scroll(-1))
        c.bind("<Button-5>", lambda e: self._gallery_scroll(1))
        c.bind("<Button-1>", self._click_anywhere, add="+")

    def _draw_folder(self, fx: float, fy: float) -> None:
        def rr(x1, y1, x2, y2, r, fill, extra=()):
            self._rr(fx + x1, fy + y1, fx + x2, fy + y2, r, fill=fill, outline="", tags=("folder", *extra))
        rr(-62, -56, -14, -30, 9, ACCENT_DARK)                       # tab
        rr(-62, -44, 62, 44, 14, ACCENT_DARK)                        # back
        rr(-44, -36, 40, 6, 4, CARD)                                  # a photo peeking out
        self.c.create_oval(self.p(fx + 14), self.p(fy - 30), self.p(fx + 28), self.p(fy - 16),
                           fill=ACCENT, outline="", tags="folder")
        rr(-62, -20, 62, 44, 14, ACCENT, ("folder_front",))          # front flap

    def _update_subcaption(self) -> None:
        text = "Same Wi-Fi as this PC"
        if len(self.addresses) > 1:
            text += f"  ·  {self.addresses[self.addr_index]} ▾"
        self.c.itemconfigure(self.subcaption, text=text)
        x1, _y1, _x2, _y2 = self.c.bbox(self.subcaption)
        self.ping_x = x1 / self.scale - 16

    def _refresh_qr(self) -> None:
        c = self.c
        c.delete("qrmod")
        qr = qrcode.QRCode(border=0, error_correction=qrcode.constants.ERROR_CORRECT_M)
        qr.add_data(self.url)
        qr.make(fit=True)
        matrix = qr.get_matrix()
        n = len(matrix)
        size = self.p(208)
        cell = size / n
        ox, oy = self.p(154) - size / 2, self.p(226) - size / 2
        for y, row in enumerate(matrix):
            x = 0
            while x < n:  # draw horizontal runs of dark modules as single rectangles
                if row[x]:
                    start = x
                    while x < n and row[x]:
                        x += 1
                    c.create_rectangle(round(ox + start * cell), round(oy + y * cell), round(ox + x * cell),
                                       round(oy + (y + 1) * cell), fill=INK, outline="", tags=("qr", "qrmod"))
                else:
                    x += 1

    # ---- animation engine ------------------------------------------------------------------
    def animate(self, duration: float, step, done=None, ease=ease_out) -> None:
        self.tweens.append([time.perf_counter(), duration, step, done, ease])

    def _check_hidden(self) -> bool:
        """Minimized or screen locked: stop drawing. Tk on Windows can crash if it repaints while Windows
        can't give it drawing memory (locked screen, display asleep, PC low on memory), so don't ask it to."""
        now = time.perf_counter()
        if now - self.hidden_checked > 0.5:
            self.hidden_checked = now
            try:
                self.hidden = self.root.state() in ("iconic", "withdrawn") or screen_locked()
            except Exception:  # noqa: BLE001
                self.hidden = False
        return self.hidden

    def _tick(self) -> None:
        delay = 250
        try:
            if not self._check_hidden():
                self._draw_frame()
                busy = self.tweens or self.flights or self.active
                delay = 16 if busy else 33   # 60 fps while things move, 30 fps while idle
        except Exception:  # noqa: BLE001 - log it, keep the window alive
            log("tick failed:\n" + traceback.format_exc())
        finally:
            self.root.after(delay, self._tick)

    def _draw_frame(self) -> None:
        c, p = self.c, self.p
        now = time.perf_counter()
        t = now - self.t0

        c.coords(self.logo, p(52), p(48) + math.sin(t * 2.2) * p(3))          # logo gently bobs

        phase = (t % 1.8) / 1.8                                               # "listening" radar ping
        px, py, r = self.ping_x, 386, 3.5 + 9 * phase
        c.coords(self.ping_ring, p(px - r), p(py - r), p(px + r), p(py + r))
        c.itemconfigure(self.ping_ring, outline=mix(OK, CARD, phase))
        c.coords(self.ping_dot, p(px - 3.5), p(py - 3.5), p(px + 3.5), p(py + 3.5))

        if self.flights or self.active:                                       # marching flight path
            self.ants = (self.ants - 1) % 10
            c.itemconfigure(self.path, dashoffset=self.ants, fill=ACCENT)
        else:
            c.itemconfigure(self.path, fill="#EBCB98")

        if not (self.count or self.active or self.feed or self.sent_count):
            c.itemconfigure(self.status, text="Waiting for your phone" + "." * (int(t * 2) % 4))

        beat = (t % 6.0) / 0.9                                                # heart: lub-dub every 6 s
        pulse = math.sin(math.pi * beat * 2) if beat < 1 else 0
        size = 13 + round(4 * max(0.0, pulse))
        if size != self.heart_size:
            self.heart_size = size
            c.itemconfigure(self.heart, font=(FONT, size))

        if c.itemcget(self.upd_text, "state") != "hidden":                       # update pill breathes
            c.itemconfigure("updpill_bg", fill=mix("#FDE7F1", "#FBCFE3", 0.5 + 0.5 * math.sin(t * 3)))

        for hook in self.frame_hooks[:]:
            try:
                hook()
            except Exception:  # noqa: BLE001
                self.frame_hooks.remove(hook)

        for tw in self.tweens[:]:
            start, duration, step, done, ease = tw
            progress = min(1.0, (now - start) / duration)
            try:
                step(ease(progress))
                if progress >= 1:
                    self.tweens.remove(tw)
                    if done:
                        done()
            except (tk.TclError, IndexError, ValueError):
                if tw in self.tweens:
                    self.tweens.remove(tw)   # its canvas item went away; drop the tween

    # ---- animations ------------------------------------------------------------------------
    def _launch_flight(self, outgoing: bool = False) -> None:
        """A little photo arcs from the QR card into the folder, or (outgoing) out of the folder to the phone."""
        now = time.perf_counter()
        if self.flights >= 6 or now - self.last_flight < 0.2:   # keep it lively, not chaotic
            return
        self.last_flight = now
        self.flights += 1
        c, p = self.c, self.p
        tag = f"fly{next(self.ids)}"
        sx, sy = FLIGHT_FROM
        vx, vy = FLIGHT_VIA[0] + random.uniform(-20, 20), FLIGHT_VIA[1] + random.uniform(-20, 25)
        ex, ey = FOLDER[0], FOLDER[1] + 4
        if outgoing:
            sx, sy, ex, ey = ex, ey - 14, sx, sy
        self._rr(sx - 18, sy - 15, sx + 18, sy + 15, 5, fill=CARD, outline="#E2CFAF", width=p(1.5), tags=tag)
        c.create_oval(p(sx + 3), p(sy - 10), p(sx + 11), p(sy - 2), fill=ACCENT, outline="", tags=tag)
        c.create_polygon(p(sx - 13), p(sy + 10), p(sx - 3), p(sy - 3), p(sx + 4), p(sy + 5), p(sx + 8), p(sy + 1),
                         p(sx + 13), p(sy + 10), fill=DEEP, outline="", tags=tag)
        if not outgoing:
            c.tag_raise("folder_front")     # so the photo slides in behind the front flap
        state = {"x": sx, "y": sy, "s": 1.0}

        def step(q: float) -> None:
            x = (1 - q) ** 2 * sx + 2 * (1 - q) * q * vx + q * q * ex
            y = (1 - q) ** 2 * sy + 2 * (1 - q) * q * vy + q * q * ey
            c.move(tag, p(x - state["x"]), p(y - state["y"]))
            state["x"], state["y"] = x, y
            if outgoing:   # pops out of the folder, then shrinks into the phone's QR card
                s = 0.5 + 0.5 * min(1.0, q / 0.25) if q < 0.75 else 1 - 0.6 * (q - 0.75) / 0.25
            else:
                s = 1.0 if q < 0.7 else 1 - 0.5 * (q - 0.7) / 0.3
            c.scale(tag, p(x), p(y), s / state["s"], s / state["s"])
            state["s"] = s

        if outgoing:
            c.scale(tag, p(sx), p(sy), 0.5, 0.5)
            state["s"] = 0.5
            self._bounce_folder()

        def done() -> None:
            c.delete(tag)
            self.flights -= 1
            if not outgoing:
                self._bounce_folder()

        self.animate(0.95, step, done, ease_in_out)

    def _offset_tween(self, tag: str, duration: float, fn) -> None:
        """Move a tag by fn(q) -> (dx, dy) logical offset, returning to rest at the end."""
        state = {"x": 0.0, "y": 0.0}

        def step(q: float) -> None:
            dx, dy = fn(q)
            self.c.move(tag, self.p(dx - state["x"]), self.p(dy - state["y"]))
            state["x"], state["y"] = dx, dy

        def done() -> None:
            self.c.move(tag, -self.p(state["x"]), -self.p(state["y"]))

        self.animate(duration, step, done, linear)

    def _bounce_folder(self) -> None:
        self._offset_tween("folder", 0.35, lambda q: (0, -9 * math.sin(math.pi * q)))

    def _shake_folder(self) -> None:
        self._offset_tween("folder", 0.5, lambda q: (9 * math.sin(q * 6 * math.pi) * (1 - q), 0))

    def _confetti(self, x: float, y: float, n: int = 24) -> None:
        c, p = self.c, self.p
        bits = []
        for _ in range(n):
            size = random.uniform(3.5, 7)
            shape = c.create_oval if random.random() < 0.4 else c.create_rectangle
            item = shape(p(x), p(y), p(x + size), p(y + size * random.uniform(0.6, 1.4)),
                         fill=random.choice(CONFETTI), outline="")
            bits.append([item, random.uniform(-170, 170), random.uniform(-330, -150), 0.0, 0.0])
        duration = 1.1

        def step(q: float) -> None:
            t = q * duration
            for bit in bits:
                item, vx, vy, ox, oy = bit
                nx, ny = vx * t, vy * t + 0.5 * 620 * t * t
                c.move(item, p(nx - ox), p(ny - oy))
                bit[3], bit[4] = nx, ny

        self.animate(duration, step, lambda: [c.delete(b[0]) for b in bits], linear)

    def _pop_counter(self) -> None:
        self.c.itemconfigure(self.counter, text=f"{self.count:,}")
        self.c.itemconfigure(self.counter_label, text="file landed" if self.count == 1 else "files landed")
        self.animate(0.4, lambda q: self.c.itemconfigure(
            self.counter, font=(FONT, 34 + round(14 * math.sin(math.pi * q)), "bold"),
            fill=mix(INK, DEEP, math.sin(math.pi * q))), ease=linear)

    def _add_feed(self, text: str, color: str, path: str | None = None, action=None) -> None:
        c, p = self.c, self.p
        fx = FOLDER[0]
        # Older lines slide down a slot; the oldest drops off.
        for i, item in enumerate(list(self.feed)):
            if i + 1 >= len(FEED_Y):
                c.delete(item)
                self.feed.remove(item)
                continue
            y0, y1 = FEED_Y[i], FEED_Y[i + 1]
            self.animate(0.3, lambda q, it=item, a=y0, b=y1: c.coords(it, c.coords(it)[0], p(a + (b - a) * q)))
            c.itemconfigure(item, fill=mix(c.itemcget(item, "fill"), BG, 0.35))
        item = c.create_text(p(fx + 40), p(FEED_Y[0]), text=shorten(text, 46), font=(FONT, 10), fill=ACCENT)
        self.feed.insert(0, item)
        self.animate(0.45, lambda q: (c.coords(item, p(fx + 40 * (1 - q)), c.coords(item)[1]),
                                      c.itemconfigure(item, fill=mix(ACCENT, color, q))))
        if path or action:
            tag = f"feed{next(self.ids)}"
            c.addtag_withtag(tag, item)
            self._clickable(tag, action or (lambda: os.path.exists(path) and reveal(path, select=True)))

    def _toast(self, text: str) -> None:
        c, p = self.c, self.p
        tag = f"toast{next(self.ids)}"
        width = 16 + 7 * len(text)
        self._rr(154 - width / 2, 300, 154 + width / 2, 328, 14, fill=INK, outline="", tags=tag)
        c.create_text(p(154), p(314), text=text, font=(FONT, 9, "bold"), fill=CARD, tags=tag)
        state = {"y": 12.0}
        c.move(tag, 0, p(12))
        self.animate(0.25, lambda q: (c.move(tag, 0, p(12 * (1 - q) - state["y"])), state.update(y=12 * (1 - q))))
        self.root.after(1400, lambda: c.delete(tag))

    # ---- support panel ---------------------------------------------------------------------
    def _open_support(self) -> None:
        if self.support_win and self.support_win.winfo_exists():
            self.support_win.lift()
            return
        p = lambda n: round(self.p(n))  # noqa: E731
        win = self.support_win = tk.Toplevel(self.root, bg=BG, padx=p(22), pady=p(18))
        win.title("Support ShutterShuttle")
        win.resizable(False, False)
        win.transient(self.root)
        try:
            win.iconbitmap(os.path.join(ASSETS, "icon.ico"))
        except tk.TclError:
            pass

        def button(parent, text, command, primary=False, **kw):
            fill, hover = (ACCENT, ACCENT_DARK) if primary else (CREAM, CREAM_HOVER)
            b = tk.Button(parent, text=text, command=command, relief="flat", borderwidth=0, cursor="hand2",
                          font=(FONT, 9, "bold"), bg=fill, fg="#1c1917", activebackground=hover,
                          padx=p(12), pady=p(4), **kw)
            b.bind("<Enter>", lambda _e: b.configure(bg=hover))
            b.bind("<Leave>", lambda _e: b.configure(bg=fill))
            return b

        head = tk.Frame(win, bg=BG)
        head.pack(fill="x")
        tk.Label(head, text="♥", font=(FONT, 18), fg=PINK, bg=BG).pack(side="left")
        tk.Label(head, text=" Support ShutterShuttle", font=(FONT, 14, "bold"), fg=INK, bg=BG).pack(side="left")
        tk.Label(win, text="ShutterShuttle is free and open source. If it saved you a few emails to "
                           "yourself, chipping in keeps it going. Thank you!",
                 font=(FONT, 9), fg=MUTED, bg=BG, wraplength=p(360), justify="left").pack(anchor="w", pady=(p(4), p(12)))

        button(win, "♥  Sponsor on GitHub", lambda: webbrowser.open(support.GITHUB_SPONSORS),
               primary=True).pack(fill="x", ipady=p(4))

        tk.Label(win, text="Or send crypto", font=(FONT, 10, "bold"), fg=INK, bg=BG).pack(anchor="w", pady=(p(14), p(4)))
        for label, address in support.CRYPTO:
            row = tk.Frame(win, bg=BG)
            row.pack(fill="x", pady=p(2))
            tk.Label(row, text=label, font=(FONT, 8, "bold"), fg=MUTED, bg=BG).pack(anchor="w")
            line = tk.Frame(row, bg=BG)
            line.pack(fill="x")
            value = tk.StringVar(value=address)
            tk.Entry(line, textvariable=value, state="readonly", relief="flat", font=("Consolas", 8),
                     readonlybackground=CARD, fg=INK, width=44).pack(side="left", fill="x", expand=True, ipady=p(3))

            def copy(a=address, holder=line) -> None:
                self.root.clipboard_clear()
                self.root.clipboard_append(a)
                b = holder.copy_button  # type: ignore[attr-defined]
                b.configure(text="Copied ✓")
                win.after(1200, lambda: b.winfo_exists() and b.configure(text="Copy"))
            line.copy_button = button(line, "Copy", copy, width=7)  # type: ignore[attr-defined]
            line.copy_button.pack(side="left", padx=(p(6), 0))  # type: ignore[attr-defined]

        # Centre over the main window and fade in
        self.center(win)
        try:
            win.attributes("-alpha", 0.0)
            self.animate(0.22, lambda q: win.winfo_exists() and win.attributes("-alpha", q))
        except tk.TclError:
            pass

    # ---- actions ---------------------------------------------------------------------------
    def _copy_link(self) -> None:
        self.root.clipboard_clear()
        self.root.clipboard_append(self.url)
        self._toast("Link copied")

    def _next_address(self) -> None:
        self.addr_index = (self.addr_index + 1) % len(self.addresses)
        self._refresh_qr()
        self._update_subcaption()
        self._toast(f"Using {self.addresses[self.addr_index]}")

    # ---- send to phone: a little menu (files / clipboard text) -----------------------------
    def _toggle_menu(self) -> None:
        if self.menu_open:
            return self._close_menu()
        self.menu_open = True
        c, p = self.c, self.p
        x1, y1, x2, y2 = 462, 70, 652, 176
        self._rr(x1 + 3, y1 + 5, x2 + 3, y2 + 5, 16, fill="#EEDCC0", outline="", tags="menu")
        self._rr(x1, y1, x2, y2, 16, fill=CARD, outline="#F8DDB0", width=p(1.5), tags="menu")
        rows = [("Photos & files…", "Pick files to send", self._send_files, "▣"),
                ("Clipboard text", "Send what you copied (Ctrl+V)", self._send_clipboard, "✎")]
        for i, (title, sub, cmd, icon) in enumerate(rows):
            ry = y1 + 8 + i * 44
            tag = f"menurow{i}"
            bg = self._rr(x1 + 6, ry, x2 - 6, ry + 40, 10, fill=CARD, outline="", tags=("menu", tag))
            c.create_oval(p(x1 + 14), p(ry + 6), p(x1 + 42), p(ry + 34), fill=CREAM, outline="", tags=("menu", tag))
            c.create_text(p(x1 + 28), p(ry + 20), text=icon, font=(FONT, 11, "bold"), fill=ACCENT_DARK,
                          tags=("menu", tag))
            c.create_text(p(x1 + 52), p(ry + 13), text=title, anchor="w", font=(FONT, 9, "bold"), fill=INK,
                          tags=("menu", tag))
            c.create_text(p(x1 + 52), p(ry + 28), text=sub, anchor="w", font=(FONT, 8), fill=MUTED,
                          tags=("menu", tag))
            self._clickable(tag, lambda cmd=cmd: (self._close_menu(), cmd()))
            c.tag_bind(tag, "<Enter>", lambda _e, b=bg: c.itemconfigure(b, fill=CREAM), add="+")
            c.tag_bind(tag, "<Leave>", lambda _e, b=bg: c.itemconfigure(b, fill=CARD), add="+")
        c.create_text(p((x1 + x2) / 2), p(y2 - 9), text="or drag files onto this window", font=(FONT, 7),
                      fill=MUTED, tags="menu")
        state = {"y": -10.0}
        c.move("menu", 0, p(-10))

        def step(q: float) -> None:
            y = -10 * (1 - q)
            c.move("menu", 0, p(y - state["y"]))
            state["y"] = y
        self.animate(0.2, step)

    def _close_menu(self) -> None:
        if self.menu_open:
            self.menu_open = False
            self.c.delete("menu")

    def _click_anywhere(self, _e) -> None:
        tags = self.c.gettags("current")
        if self.menu_open and not any(t in ("menu", "send") or t.startswith("menurow") for t in tags):
            self._close_menu()

    def _send_files(self) -> None:
        paths = filedialog.askopenfilenames(
            parent=self.root, title="Pick photos or videos to send to your phone", initialdir=self.server.folder,
            filetypes=[("Photos & videos", "*.jpg *.jpeg *.png *.heic *.heif *.gif *.webp *.mov *.mp4 *.m4v"),
                       ("All files", "*.*")])
        if paths:
            self._share(list(paths))

    def _share(self, paths: list[str]) -> None:
        files = winextras.expand_paths(paths)
        if not files:
            self._toast("Nothing to send there")
            return
        added = self.server.share(files)
        self._update_badge()
        if not added:
            self._toast("Already on its way")
            return
        self._toast(f"{added:,} ready on your phone" if added > 1 else "1 file ready on your phone")
        if not self.hidden:
            for i in range(min(added, 4)):
                self.root.after(i * 220, lambda: self._launch_flight(outgoing=True))

    def _send_clipboard(self) -> None:
        try:
            text = self.root.clipboard_get()
        except tk.TclError:
            text = ""
        if not text.strip():
            self._toast("Copy some text first")
            return
        if self.server.share_text(text):
            self._update_badge()
            self._toast("Text sent to your phone")
            self._launch_flight(outgoing=True)
        else:
            self._toast("Already on its way")

    def _update_badge(self) -> None:
        n = len(self.server.outbox)
        state = "normal" if n else "hidden"
        label = f"{n:,}" if n < 1000 else "999+"
        r = 9 + 3 * max(0, len(label) - 1)
        self.c.coords(self.badge_bg, self.p(590 - r), self.p(31 - 9), self.p(590 + r), self.p(31 + 9))
        self.c.itemconfigure(self.badge_bg, state=state)
        self.c.itemconfigure(self.badge_text, text=label, state=state)
        if n:
            self.animate(0.35, lambda q: self.c.itemconfigure(
                self.badge_text, font=(FONT, 8 + round(4 * math.sin(math.pi * q)), "bold")), ease=linear)

    def _clear_outbox(self) -> None:
        n = len(self.server.outbox)
        if n and messagebox.askyesno(config.APP_NAME, f"Stop offering {n:,} item{'s' if n != 1 else ''} to your "
                                     "phone?\n\nNothing is deleted. They just disappear from the phone page.",
                                     parent=self.root):
            self.server.clear_outbox()
            self._update_badge()

    # ---- right-click menu --------------------------------------------------------------------
    def _build_context_menu(self) -> None:
        m = self.ctx = tk.Menu(self.root, tearoff=0, font=(FONT, 10), bg=CARD, fg=INK, activebackground=CREAM,
                               activeforeground=INK, relief="flat", borderwidth=1)
        m.add_command(label="📤  Send photos & files to phone…", command=self._send_files)
        m.add_command(label="📋  Send clipboard text to phone", command=self._send_clipboard, accelerator="Ctrl+V")
        m.add_separator()
        m.add_command(label="📂  Open photos folder", command=lambda: reveal(self.server.folder))
        m.add_command(label="🗂  Change photos folder…", command=self._choose_folder)
        m.add_command(label="🔗  Copy phone link", command=self._copy_link)
        m.add_separator()
        m.add_command(label="⚙  Settings", command=self._open_settings)
        m.add_command(label="✨  Check for updates", command=self._check_updates_from_menu)
        m.add_command(label="♥  Support ShutterShuttle", command=self._open_support)
        m.add_separator()
        m.add_command(label="⤓  Hide to tray", command=self._close_window)
        m.add_command(label="✕  Quit", command=self._quit)
        self.ctx_hide_index = m.index("end") - 1

    def _show_context_menu(self, e) -> None:
        self._close_menu()
        self.ctx.entryconfigure(self.ctx_hide_index, state="normal" if self.tray_ok else "disabled")
        x = getattr(e, "x_root", 0) or self.root.winfo_rootx() + self.root.winfo_width() // 2
        y = getattr(e, "y_root", 0) or self.root.winfo_rooty() + self.root.winfo_height() // 3
        try:
            self.ctx.tk_popup(x, y)
        finally:
            try:
                self.ctx.grab_release()
            except tk.TclError:   # the app closed while the menu was open
                pass

    def _check_updates_from_menu(self) -> None:
        in_view = self.root.state() == "normal"
        if in_view:
            self._toast("Checking for updates…")

        def done(message: str) -> None:
            if self.root.state() == "normal":
                self._toast(message)
            else:
                self.tray.notify("ShutterShuttle", message)
        self.check_for_update_now(done)

    # ---- settings ----------------------------------------------------------------------------
    def _open_settings(self) -> None:
        self._close_menu()
        if self.settings_win and self.settings_win.exists():
            self.settings_win.lift()
            return
        self.settings_win = SettingsPanel(self)

    def set_option(self, key: str, value: bool) -> None:
        self.cfg[key] = value
        config.save(self.cfg)

    def set_autostart(self, value: bool):
        try:
            winextras.set_autostart(value)
        except OSError as exc:
            messagebox.showerror(config.APP_NAME, f"Couldn't change that:\n{exc}", parent=self.root)
            return False
        return True

    def new_link(self) -> None:
        self.server.token = self.cfg["token"] = ShuttleServer.new_token()
        config.save(self.cfg)
        self._refresh_qr()
        self._toast("New link made. Scan again on your phone")

    # ---- gallery -----------------------------------------------------------------------------
    def _thumb_worker(self) -> None:          # background thread: decode photos, never touch Tk
        size = max(16, round(THUMB * self.scale))
        while True:
            path = self.thumb_jobs.get()
            image = media.thumbnail(path, size)
            self.events.put({"type": "ui", "action": "thumb", "path": path, "image": image})

    def _add_thumb(self, path: str, image) -> None:
        c, p = self.c, self.p
        c.itemconfigure(self.gal_empty, state="hidden")
        tag = f"thumb{next(self.ids)}"
        x, y = GAL_LEFT, GALLERY[1] + 26
        photo = None
        if image is not None:
            try:
                from PIL import ImageTk
                photo = ImageTk.PhotoImage(image)
            except Exception:  # noqa: BLE001
                photo = None
        self._rr(x - 2, y - 2, x + THUMB + 2, y + THUMB + 2, 8, fill=CARD, outline="#EAD7B8", width=p(1),
                 tags=(tag, "thumbs", tag + "frame"))
        if photo is not None:
            c.create_image(p(x), p(y), image=photo, anchor="nw", tags=(tag, "thumbs"))
        else:
            kind = media.kind(path)
            self._rr(x, y, x + THUMB, y + THUMB, 7, fill="#3A2F25" if kind == "video" else "#F3E3C8", outline="",
                     tags=(tag, "thumbs"))
            if kind == "video":
                c.create_polygon(p(x + 26), p(y + 22), p(x + 26), p(y + 42), p(x + 43), p(y + 32), fill=CARD,
                                 outline="", tags=(tag, "thumbs"))
            ext = os.path.splitext(path)[1][1:].upper()[:4]
            c.create_text(p(x + THUMB / 2), p(y + THUMB - 9), text=ext, font=(FONT, 7, "bold"),
                          fill="#D6C7B2" if kind == "video" else MUTED, tags=(tag, "thumbs"))
        self.thumbs.insert(0, {"tag": tag, "photo": photo, "path": path})
        c.tag_bind(tag, "<Enter>", lambda _e: (c.configure(cursor="hand2"),
                                               c.itemconfigure(tag + "frame", outline=ACCENT, width=p(2))))
        c.tag_bind(tag, "<Leave>", lambda _e: (c.configure(cursor=""),
                                               c.itemconfigure(tag + "frame", outline="#EAD7B8", width=p(1))))
        c.tag_bind(tag, "<Button-1>", lambda _e: os.path.exists(path) and reveal(path, select=True))
        for old in self.thumbs[60:]:          # keep memory in check
            c.delete(old["tag"])
        del self.thumbs[60:]
        # The newest drops in at the left; the rest slide right (and any scrolling resets).
        shift = THUMB_STEP + self.gal_offset
        self.gal_offset = 0.0
        for th in self.thumbs[1:]:
            st = {"x": 0.0}
            self.animate(0.35, lambda q, t=th["tag"], st=st: (c.move(t, p(shift * q - st["x"]), 0),
                                                               st.update(x=shift * q)))
        st = {"y": -18.0}
        c.move(tag, 0, p(-18))
        self.animate(0.4, lambda q: (c.move(tag, 0, p(-18 * (1 - q) - st["y"])), st.update(y=-18 * (1 - q))),
                     ease=lambda q: 1 + 2.2 * (q - 1) ** 3 + 1.2 * (q - 1) ** 2)
        c.tag_raise("galmask")
        if self.menu_open:
            c.tag_raise("menu")

    def _gallery_wheel(self, e) -> None:
        if GALLERY[1] <= e.y / self.scale <= GALLERY[3]:
            self._gallery_scroll(-1 if e.delta > 0 else 1)

    def _gallery_scroll(self, direction: int) -> None:
        visible = (GAL_RIGHT - GAL_LEFT) // THUMB_STEP
        limit = max(0, len(self.thumbs) - visible) * THUMB_STEP
        new = min(limit, max(0.0, self.gal_offset + direction * THUMB_STEP * 2))
        delta = self.gal_offset - new
        if not delta:
            return
        self.gal_offset = new
        st = {"x": 0.0}
        self.animate(0.25, lambda q: (self.c.move("thumbs", self.p(delta * q - st["x"]), 0), st.update(x=delta * q)))

    def _choose_folder(self) -> None:
        chosen = filedialog.askdirectory(title="Where should photos land?", initialdir=self.server.folder,
                                         mustexist=False)
        if not chosen:
            return
        chosen = os.path.normpath(chosen)
        try:
            os.makedirs(chosen, exist_ok=True)
            probe = os.path.join(chosen, ".shuttershuttle-write-test")
            with open(probe, "w"):
                pass
            os.remove(probe)
        except OSError as exc:
            messagebox.showerror(config.APP_NAME, f"Can't save photos there:\n{exc}")
            return
        self.server.folder = chosen
        self.cfg["folder"] = chosen
        config.save(self.cfg)
        self.c.itemconfigure(self.folder_label, text=shorten(chosen, 34, keep_end=True))
        self._bounce_folder()

    # ---- updates: checked at launch and every 15 minutes ---------------------------------------
    def _schedule_update_check(self) -> None:
        threading.Thread(target=self._check_for_update, daemon=True).start()
        self.root.after(UPDATE_EVERY_MS, self._schedule_update_check)

    def _check_for_update(self, manual: bool = False) -> None:   # background thread: only touches the queue
        try:
            info = updater.check()
        except Exception as exc:  # noqa: BLE001 - offline, rate-limited, ... try again later
            log(f"update check skipped: {exc}")
            if manual:
                self.events.put({"type": "update_checked", "info": None, "error": True})
            return
        if manual:
            self.events.put({"type": "update_checked", "info": info, "error": False})
        elif info:
            self.events.put({"type": "update_available", "info": info})

    def check_for_update_now(self, callback) -> None:
        self.update_cb = callback
        threading.Thread(target=self._check_for_update, args=(True,), daemon=True).start()

    def _show_update_pill(self) -> None:
        if self.c.itemcget(self.upd_text, "state") == "hidden":
            self.c.itemconfigure("updpill", state="normal")
            if self.update_info:
                self.c.itemconfigure(self.upd_text, text=f"★ {self.update_info['version']}")

    def _open_update_dialog(self, force: bool = False) -> None:
        info = self.update_info
        if not info or (self.update_dialog and not self.update_dialog.closed):
            return
        if not force and info["version"] in self.declined:
            return self._show_update_pill()
        if self.root.state() != "normal":     # in the tray: tell them, and ask when the window opens
            self._show_update_pill()
            self.tray.notify("ShutterShuttle update",
                             f"Version {info['version']} is ready. Open ShutterShuttle to update.")
            return
        if self.active and not force:          # never interrupt a transfer; ask once it's finished
            self.root.after(5000, self._open_update_dialog)
            return
        self._close_menu()
        self.update_dialog = UpdateDialog(self, info, on_update=self._start_update, on_later=self._update_later,
                                          on_page=lambda: webbrowser.open(info["page"]))

    def _update_later(self) -> None:
        if self.update_info:
            self.declined.add(self.update_info["version"])
        self._show_update_pill()

    def _start_update(self) -> None:
        info = self.update_info
        if not (updater.can_self_update() and info.get("asset_url")):
            webbrowser.open(info["page"])
            self.update_dialog.close()
            return

        def work() -> None:
            last = [0.0]

            def progress(got: int, total: int) -> None:
                now = time.perf_counter()
                if now - last[0] > 0.1 or got >= total:
                    last[0] = now
                    self.events.put({"type": "update_progress", "got": got, "total": total})
            try:
                path = updater.download(info, progress)
                self.events.put({"type": "update_ready", "path": path})
            except Exception as exc:  # noqa: BLE001
                log("update download failed:\n" + traceback.format_exc())
                self.events.put({"type": "update_failed", "message": str(exc)})
        threading.Thread(target=work, daemon=True).start()

    def _install_update(self, path: str) -> None:
        self.server.stop()
        try:
            updater.install_and_restart(path)
        except Exception as exc:  # noqa: BLE001
            log("update install failed:\n" + traceback.format_exc())
            self.server.start(self.server.port, ssl_context=self.ssl_context)
            if self.update_dialog:
                self.update_dialog.error(str(exc))
            return
        self.tray.stop()
        self.root.destroy()

    # ---- events from the server ------------------------------------------------------------
    def _poll(self) -> None:
        batch: list[dict] = []
        try:
            while len(batch) < 5000:
                batch.append(self.events.get_nowait())
        except queue.Empty:
            pass
        try:
            if batch:
                self._handle_batch(batch)
        except Exception:  # noqa: BLE001 - log it, keep receiving
            log("event handling failed:\n" + traceback.format_exc())
        finally:
            self.root.after(100, self._poll)

    def _handle_batch(self, batch: list[dict]) -> None:
        """Apply a burst of server events at once, so hundreds of quick photos don't swamp the animations."""
        feed: list[tuple[str, str, str | None]] = []
        new_flights = landed = sent = 0
        errors = False
        hidden = self._check_hidden()
        away = not self._window_in_view()     # only tell the tray about what lands while nobody's looking
        for ev in batch:
            kind, uid, name = ev["type"], ev.get("id"), ev.get("name", "")
            if kind.startswith("update_"):
                self._handle_update_event(ev)
                continue
            if kind == "ui":
                self._handle_ui(ev)
                continue
            if kind == "phone":
                self.phones[ev["id"]] = ev["name"]
                if ev.get("new"):
                    self._toast(f"{shorten(ev['name'], 24)} connected")
                continue
            if kind == "text":
                feed.append(self._got_text(ev))
                continue
            if kind == "receiving":
                self.active[uid] = [name, ev.get("size", 0), 0, ev.get("phone", "")]
                new_flights += 1
            elif kind == "progress":
                if uid in self.active:
                    self.active[uid][2] = ev.get("received", 0)
            elif kind == "sent":
                sent += 1
                feed.append((f"↗  {name} sent to phone", INK, None))
            elif kind == "skipped":
                feed.append((f"↺  {ev.get('count', 0):,} already here, skipped", MUTED, None))
            else:
                self.active.pop(uid, None)
                if kind == "saved":
                    landed += 1
                    self.total_bytes += ev.get("size", 0)
                    who = f"  ·  {ev['phone']}" if len(self.phones) > 1 and ev.get("phone") else ""
                    feed.append((f"✓  {name}  ·  {human_size(ev.get('size', 0))}{who}", INK, ev.get("path")))
                    if ev.get("path"):
                        self.thumb_jobs.put(ev["path"])
                    if away:
                        self.note["count"] += 1
                        self.note["bytes"] += ev.get("size", 0)
                        if ev.get("phone"):
                            self.note["phones"].add(ev["phone"])
                elif kind == "duplicate":
                    feed.append((f"↺  {name} is already here", MUTED, ev.get("path")))
                elif kind == "error":
                    errors = True
                    feed.append((f"✗  {name}: {ev.get('message', 'failed')}", BAD, None))

        if landed and away:
            self._notify_soon()
        if new_flights and not hidden:
            self._launch_flight()
        if sent:
            self.sent_count += sent
            if not hidden:
                self._launch_flight(outgoing=True)
        if landed:
            self.count += landed
            self._pop_counter()
            now = time.perf_counter()
            if now - self.last_confetti > 0.8 and not hidden:
                self.last_confetti = now
                self._confetti(FOLDER[0], FOLDER[1] - 40, n=24 if landed == 1 else 34)
        if errors and not hidden:
            self._shake_folder()
        for item in feed[-len(FEED_Y):]:
            self._add_feed(*item)
        self._update_status()

    def _handle_update_event(self, ev: dict) -> None:
        kind, dlg = ev["type"], self.update_dialog
        if kind == "update_available":
            self.update_info = ev["info"]
            self.root.after(0, self._open_update_dialog)     # outside event handling, so it can't stall it
        elif kind == "update_checked":
            cb, self.update_cb = self.update_cb, None
            if ev["error"]:
                message = "Couldn't reach GitHub"
            elif ev["info"]:
                self.update_info = ev["info"]
                message = f"{ev['info']['version']} is out!"
                self.root.after(0, lambda: self._open_update_dialog(force=True))
            else:
                message = "You're up to date ✓"
            if cb:
                cb(message)
        elif kind == "update_progress" and dlg:
            dlg.progress(ev["got"], ev["total"])
        elif kind == "update_ready":
            if dlg and not dlg.closed:
                dlg.ready(lambda: self._install_update(ev["path"]))
            else:
                self.root.after(0, lambda: self._install_update(ev["path"]))
        elif kind == "update_failed" and dlg:
            dlg.error(ev["message"])

    # ---- tray, drops, texts, notifications ---------------------------------------------------
    def _handle_ui(self, ev: dict) -> None:
        action = ev["action"]
        if action == "show":
            self._show_window()
        elif action == "quit":
            self._quit()
        elif action == "send_files":
            self._show_window()
            self.root.after(150, self._send_files)
        elif action == "send_clipboard":
            self._send_clipboard()
            if self.root.state() != "normal":
                self.tray.notify("ShutterShuttle", "Clipboard text sent to your phone")
        elif action == "open_folder":
            reveal(self.server.folder)
        elif action == "settings":
            self._show_window()
            self.root.after(150, self._open_settings)
        elif action == "check_updates":
            self._check_updates_from_menu()
        elif action == "drop":
            self._share(ev["paths"])
        elif action == "thumb":
            self._add_thumb(ev["path"], ev["image"])

    def _got_text(self, ev: dict):
        text, phone = ev["text"], ev.get("phone") or "your phone"
        self.root.clipboard_clear()
        self.root.clipboard_append(text)
        self._toast("Text from phone copied")
        if not self._window_in_view():
            self.tray.notify(f"Text from {phone}", "Copied to your clipboard:\n" + shorten(text, 120))
        one_line = " ".join(text.split())
        link = one_line if one_line.startswith(("http://", "https://")) and " " not in one_line else None

        def again() -> None:
            self.root.clipboard_clear()
            self.root.clipboard_append(text)
            self._toast("Copied again")
        return (f"✉  {phone}: {one_line}", "#2563EB", None, (lambda: webbrowser.open(link)) if link else again)

    def _window_in_view(self) -> bool:
        try:
            return self.root.state() == "normal" and self.root.focus_displayof() is not None
        except (tk.TclError, KeyError):
            return False

    def _notify_soon(self) -> None:
        if not self.note["due"]:
            self.note["due"] = True
            self.root.after(2500, self._flush_notification)

    def _flush_notification(self) -> None:
        n = self.note
        if n["count"]:
            who = " from " + ", ".join(sorted(n["phones"])) if n["phones"] else ""
            what = "1 photo" if n["count"] == 1 else f"{n['count']:,} photos"
            self.tray.notify("ShutterShuttle", f"{what} landed{who} ({human_size(n['bytes'])})")
        self.note = {"count": 0, "bytes": 0, "phones": set(), "due": False}

    def _show_window(self) -> None:
        self.root.deiconify()
        self.root.state("normal")
        self.root.lift()
        self.root.focus_force()
        self.hidden_checked = 0.0
        if self.update_info and self.update_info["version"] not in self.declined:
            self.root.after(600, self._open_update_dialog)

    def _close_window(self) -> None:
        if self.cfg.get("close_to_tray", True) and self.tray_ok:
            self._close_menu()
            self.root.withdraw()
            if not self.cfg.get("tray_hint_shown"):
                self.cfg["tray_hint_shown"] = True
                config.save(self.cfg)
                self.tray.notify("ShutterShuttle is still running",
                                 "It's in the tray, ready for your phone. Right-click the icon to quit.")
        else:
            self._quit()

    def _update_status(self) -> None:
        if self.active:
            total = sum(a[1] for a in self.active.values())
            got = sum(a[2] for a in self.active.values())
            pct = int(100 * got / total) if total else 0
            if len(self.active) == 1:
                name, size, _, phone = next(iter(self.active.values()))
                who = f" from {shorten(phone, 16)}" if len(self.phones) > 1 and phone else ""
                text = f"Receiving {shorten(name, 22)}{who} ({human_size(size)}) · {pct}%"
            else:
                text = f"Receiving {len(self.active)} files · {human_size(got)} of {human_size(total)}"
            self.c.itemconfigure(self.status, text=text, fill=DEEP)
        elif self.count or self.sent_count:
            parts = [f"{human_size(self.total_bytes)} landed"] if self.count else []
            if self.sent_count:
                parts.append(f"{self.sent_count:,} sent to phone")
            self.c.itemconfigure(self.status, text=" · ".join(parts), fill=MUTED)
        else:
            self.c.itemconfigure(self.status, text="", fill=MUTED)

    def _quit(self) -> None:
        self.server.stop()
        self.tray.stop()
        self.root.destroy()


def _start_crash_log():
    """Keep a small log so a crash can be explained: Python errors, plus a traceback if native code dies."""
    try:
        os.makedirs(os.path.dirname(config.LOG_PATH), exist_ok=True)
        if os.path.exists(config.LOG_PATH) and os.path.getsize(config.LOG_PATH) > 512 * 1024:
            os.replace(config.LOG_PATH, config.LOG_PATH + ".old")
        handle = open(config.LOG_PATH, "a", encoding="utf-8", buffering=1)
        handle.write(f"\n{time.strftime('%Y-%m-%d %H:%M:%S')}  ShutterShuttle started\n")
        faulthandler.enable(handle)
        return handle
    except OSError:
        return None


def _wake_running_copy() -> bool:
    """Already running (e.g. in the tray)? Ask that copy to show its window instead of starting another."""
    import urllib.request
    cfg = config.load()
    if not cfg.get("token"):
        return False
    try:
        url = f"http://127.0.0.1:{int(cfg.get('port', 8765))}/show?k={cfg['token']}"
        with urllib.request.urlopen(url, timeout=1.5) as r:
            return r.status == 200
    except Exception:  # noqa: BLE001 - nobody answered: we're the only copy
        return False


def main() -> None:
    crash_log = _start_crash_log()  # noqa: F841 - must stay open for faulthandler
    sys.excepthook = lambda *exc: log("".join(traceback.format_exception(*exc)))
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)                          # crisp on high-DPI screens
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("ShutterShuttle.App")  # own taskbar icon
        except Exception:  # noqa: BLE001
            pass
    if _wake_running_copy():
        return
    root = tk.Tk()
    root.report_callback_exception = lambda *exc: log("".join(traceback.format_exception(*exc)))
    App(root, start_hidden="--tray" in sys.argv)
    root.mainloop()
