"""Desktop window: one compact, animated screen. Scan the code, watch photos fly into the folder."""

from __future__ import annotations

import faulthandler
import itertools
import math
import os
import queue
import random
import secrets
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

from . import __version__, config, history, i18n, media, support, theme, updater, winextras
from .history import HistoryWindow
from .i18n import _, plural
from .server import ShuttleServer
from .settings_panel import SettingsPanel
from .tray import Tray
from .update_dialog import UpdateDialog
from .discovery import Announcer
from .usb_import import ImportWindow, UsbImporter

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
ON_ACCENT = PAPER = QR_INK = QR_BG = CARD_EDGE = CARD_SHADOW = PATH = TILE_EDGE = MENU_SHADOW = SUPPORT_EDGE = ""
PILL_BG = PILL_BG2 = LINK = ""
theme.register(globals())         # the names above are filled in (and swapped for dark mode) by theme.py
DEVICE_COLORS = ["#3B82F6", "#EC4899", "#16A34A", "#A855F7", "#EA580C", "#0EA5E9", "#D946EF", "#65A30D"]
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


def device_color(name: str) -> str:
    """Each phone gets its own colour, the same every time."""
    return DEVICE_COLORS[sum(map(ord, name or "?")) % len(DEVICE_COLORS)]


def device_initial(name: str) -> str:
    for ch in name or "":
        if ch.isalnum():
            return ch.upper()
    return "?"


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
        i18n.set_language(self.cfg.get("language"))
        theme.set_dark(theme.resolve(self.cfg.get("theme", "auto")))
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
        self.thumb_jobs: queue.Queue[tuple] = queue.Queue()
        self.note = {"count": 0, "bytes": 0, "phones": set(), "due": False}
        self.feed_data: list[tuple] = []        # what the feed lines say, so a theme/language switch can redraw them
        self.history_win: HistoryWindow | None = None
        self.support_win: tk.Toplevel | None = None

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

        if not self.cfg.get("token") or not self.cfg.get("pc_id"):   # one link per PC, so phones don't need to rescan
            self.cfg.setdefault("token", "") or self.cfg.update(token=ShuttleServer.new_token())
            self.cfg.setdefault("pc_id", "") or self.cfg.update(pc_id=secrets.token_hex(8))
            config.save(self.cfg)
        self.server = ShuttleServer(folder, self.events.put, token=self.cfg["token"], settings=self.cfg)
        try:
            self.server.start(int(self.cfg.get("port", 8765)), ssl_context=self.ssl_context)
        except OSError as exc:
            messagebox.showerror(config.APP_NAME, _("Couldn't start the receiver:\n{error}", error=exc))
            raise SystemExit(1)

        self.announcer = Announcer(log)                   # so the phone app can find this PC on the Wi-Fi
        self.announcer.start(self.server.port, self.cfg["pc_id"], self.addresses, __version__)
        self.usb = UsbImporter(self.server, lambda u: self.events.put({"type": "ui", "action": "usb", "update": u}))
        self.import_win: ImportWindow | None = None
        self._setup_window()
        self._draw_scene()
        self._refresh_qr()
        self.tray = Tray(os.path.join(ASSETS, "logo-256.png"), lambda a: self.events.put({"type": "ui", "action": a}))
        self.tray_ok = self.tray.start()
        root.protocol("WM_DELETE_WINDOW", self._close_window)
        root.bind("<Control-v>", lambda _e: self._send_clipboard())
        root.bind("<Escape>", lambda _e: self._close_menu())
        self._build_context_menu()
        root.bind("<Shift-F10>", self._show_context_menu)           # keyboard equivalent of right-click
        for keysym in ("<App>", "<Menu>"):                          # the keyboard's menu key (name varies by OS)
            try:
                root.bind(keysym, self._show_context_menu)
            except tk.TclError:
                pass
        self._hook_drop()
        threading.Thread(target=self._thumb_worker, name="thumbs", daemon=True).start()
        if start_hidden and self.tray_ok:
            root.withdraw()
        root.after(100, self._poll)
        root.after(16, self._tick)
        updater.cleanup_after_update()
        root.after(15000, updater.cleanup_after_update)   # in case the old copy was still closing
        root.after(4000, self._schedule_update_check)
        root.after(3000, self._watch_system_theme)

    def _hook_drop(self) -> None:
        self.drop = winextras.FileDrop(self.c, lambda paths: self.events.put({"type": "ui", "action": "drop",
                                                                               "paths": paths}))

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
                           font=(FONT, 9, "bold"), fill=ON_ACCENT if primary else INK)
        self._clickable(tag, command)
        self.c.tag_bind(tag, "<Enter>", lambda _e: self.c.itemconfigure(bg, fill=hover), add="+")
        self.c.tag_bind(tag, "<Leave>", lambda _e: self.c.itemconfigure(bg, fill=fill), add="+")

    def _fit(self, item: int, width: float, size: int, weight: str = "bold") -> None:
        """Shrink a label's font until it fits (translations can be longer than the English)."""
        while size > 7:
            x1, _y1, x2, _y2 = self.c.bbox(item)
            if (x2 - x1) / self.scale <= width:
                return
            size -= 1
            self.c.itemconfigure(item, font=(FONT, size, weight))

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
        self._make_canvas()
        r.update_idletasks()
        winextras.set_dark_titlebar(r, theme.dark)

    def _make_canvas(self) -> None:
        self.c = tk.Canvas(self.root, width=self.p(W), height=self.p(H), bg=BG, highlightthickness=0)
        self.c.pack()
        c = self.c
        c.bind("<MouseWheel>", self._gallery_wheel)
        c.bind("<Button-4>", lambda e: self._gallery_scroll(-1))
        c.bind("<Button-5>", lambda e: self._gallery_scroll(1))
        c.bind("<Button-1>", self._click_anywhere, add="+")
        c.bind("<Button-3>", self._show_context_menu)          # right-click anywhere in the window

    def _draw_scene(self) -> None:
        c, p = self.c, self.p

        # Header: bobbing logo + name
        shrink = max(1, round(256 / (52 * self.scale)))
        self.logo_img = tk.PhotoImage(file=os.path.join(ASSETS, "logo-256.png")).subsample(shrink)
        self.logo = c.create_image(p(52), p(48), image=self.logo_img)
        c.create_text(p(90), p(34), text="ShutterShuttle", anchor="w", font=(FONT, 20, "bold"), fill=INK)
        c.create_text(p(91), p(62), text=_("Phone photos, straight to this PC."), anchor="w",
                      font=(FONT, 10), fill=MUTED)

        # Update pill (appears when a new version is waiting) and the settings gear
        self._rr(318, 32, 410, 60, 14, fill=PILL_BG, outline=PINK, width=p(1.5), tags=("updpill", "updpill_bg"))
        self.upd_text = c.create_text(p(364), p(46), text=_("★ Update"), font=(FONT, 9, "bold"), fill=PINK, tags="updpill")
        c.itemconfigure("updpill", state="hidden")
        self._clickable("updpill", lambda: self._open_update_dialog(force=True))
        gear_bg = c.create_oval(p(420), p(30), p(452), p(62), fill=CARD, outline=CARD_EDGE, width=p(1.5), tags="gear")
        self.gear = c.create_text(p(436), p(46), text="⚙", font=(FONT, 14), fill=ACCENT_DARK, tags="gear")
        self._clickable("gear", self._open_settings)
        c.tag_bind("gear", "<Enter>", lambda _e: c.itemconfigure(gear_bg, fill=CREAM), add="+")
        c.tag_bind("gear", "<Leave>", lambda _e: c.itemconfigure(gear_bg, fill=CARD), add="+")

        # Send to phone: pick files on the PC, they show up on the phone page
        send_bg = self._rr(462, 30, 592, 62, 16, fill=ACCENT, outline="", tags="send")
        self._rr(478, 38, 490, 55, 3, fill="", outline=ON_ACCENT, width=p(1.6), tags="send")   # little phone
        c.create_line(p(482), p(52), p(486), p(52), fill=ON_ACCENT, width=p(1.4), tags="send")
        send_text = c.create_text(p(540), p(46), text=_("Send to phone"), font=(FONT, 9, "bold"), fill=ON_ACCENT,
                                  tags="send")
        self._fit(send_text, 92, 9)
        self._clickable("send", self._toggle_menu)
        c.tag_bind("send", "<Enter>", lambda _e: c.itemconfigure(send_bg, fill=ACCENT_DARK), add="+")
        c.tag_bind("send", "<Leave>", lambda _e: c.itemconfigure(send_bg, fill=ACCENT), add="+")
        self.badge_bg = c.create_oval(0, 0, 0, 0, fill=PINK, outline=BG, width=p(2), tags="badge", state="hidden")
        self.badge_text = c.create_text(p(590), p(31), text="", font=(FONT, 8, "bold"), fill=PAPER, tags="badge",
                                        state="hidden")
        self._clickable("badge", self._clear_outbox)

        # Support button: a heart that beats now and then
        self._rr(604, 30, 700, 62, 16, fill=CARD, outline=SUPPORT_EDGE, width=p(1.5), tags="support")
        self.heart = c.create_text(p(628), p(46), text="♥", font=(FONT, 13), fill=PINK, tags="support")
        support_text = c.create_text(p(664), p(46), text=_("Support"), font=(FONT, 9, "bold"), fill=INK, tags="support")
        self._fit(support_text, 54, 9)
        self._clickable("support", self._open_support)

        # QR card
        self._rr(28, 101, 288, 421, 22, fill=CARD_SHADOW, outline="")
        self._rr(24, 96, 284, 416, 22, fill=CARD, outline=CARD_EDGE, width=p(2))
        self._rr(40, 112, 268, 340, 12, fill=QR_BG, outline="", tags="qr")
        scan = c.create_text(p(154), p(360), text=_("Scan with your phone's camera"), font=(FONT, 11, "bold"), fill=INK)
        self._fit(scan, 244, 11)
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
                                  p(fx - 58), p(fy - 10), smooth=True, fill=PATH, width=p(3),
                                  dash=(2, 8), capstyle="round")

        self._draw_folder(fx, fy)

        # Counter + feed
        self.counter = c.create_text(p(fx), p(246), text="0", font=(FONT, 34, "bold"), fill=INK)
        self.counter_label = c.create_text(p(fx), p(276), text=_("files landed"), font=(FONT, 10), fill=MUTED)
        self.status = c.create_text(p(fx), p(STATUS_Y), text="", font=(FONT, 10), fill=MUTED)

        # Destination pill
        self._rr(316, 380, 700, 416, 18, fill=CREAM, outline="")
        self.folder_label = c.create_text(p(334), p(398), anchor="w", font=(FONT, 9), fill=INK,
                                          text=shorten(self.server.folder, 34, keep_end=True))
        self._pill_button(556, 385, 626, 411, _("Change"), self._choose_folder, primary=True)
        self._pill_button(632, 385, 694, 411, _("Open"), lambda: reveal(self.server.folder))

        # Gallery strip of recent arrivals (scroll with the mouse wheel)
        gx1, gy1, gx2, gy2 = GALLERY
        self._rr(gx1, gy1, gx2, gy2, 18, fill=CREAM, outline="")
        self.gal_label = c.create_text(p(gx1 + 16), p(gy1 + 13), text=_("RECENT ARRIVALS"), anchor="w",
                                       font=(FONT, 7, "bold"), fill=MUTED)
        hist = c.create_text(p(gx2 - 16), p(gy1 + 13), text=_("History →"), anchor="e", font=(FONT, 8, "bold"),
                             fill=ACCENT_DARK, tags="histlink")
        self._clickable("histlink", self._open_history)
        c.tag_bind("histlink", "<Enter>", lambda _e: c.itemconfigure(hist, fill=DEEP), add="+")
        c.tag_bind("histlink", "<Leave>", lambda _e: c.itemconfigure(hist, fill=ACCENT_DARK), add="+")
        hx1 = c.bbox(hist)[0] / self.scale
        usb = c.create_text(p(hx1 - 14), p(gy1 + 13), text=_("🔌 USB import"), anchor="e", font=(FONT, 8, "bold"),
                            fill=ACCENT_DARK, tags="usblink")
        self._clickable("usblink", self._open_import)
        c.tag_bind("usblink", "<Enter>", lambda _e: c.itemconfigure(usb, fill=DEEP), add="+")
        c.tag_bind("usblink", "<Leave>", lambda _e: c.itemconfigure(usb, fill=ACCENT_DARK), add="+")
        self.gal_empty = c.create_text(
            p((gx1 + gx2) / 2), p(gy1 + 56), font=(FONT, 9), fill=MUTED,
            text=_("Photos you receive will show up here  ·  drop files on this window to send them to your phone"))
        self._fit(self.gal_empty, gx2 - gx1 - 24, 9, "normal")
        c.create_rectangle(p(gx1 + 2), p(gy1 + 22), p(GAL_LEFT - 1), p(gy2 - 4), fill=CREAM, outline="", tags="galmask")
        c.create_rectangle(p(GAL_RIGHT + 1), p(gy1 + 22), p(gx2 - 2), p(gy2 - 4), fill=CREAM, outline="", tags="galmask")

    def _draw_folder(self, fx: float, fy: float) -> None:
        def rr(x1, y1, x2, y2, r, fill, extra=()):
            self._rr(fx + x1, fy + y1, fx + x2, fy + y2, r, fill=fill, outline="", tags=("folder", *extra))
        rr(-62, -56, -14, -30, 9, ACCENT_DARK)                       # tab
        rr(-62, -44, 62, 44, 14, ACCENT_DARK)                        # back
        rr(-44, -36, 40, 6, 4, PAPER)                                 # a photo peeking out
        self.c.create_oval(self.p(fx + 14), self.p(fy - 30), self.p(fx + 28), self.p(fy - 16),
                           fill=ACCENT, outline="", tags="folder")
        rr(-62, -20, 62, 44, 14, ACCENT, ("folder_front",))          # front flap

    def _update_subcaption(self) -> None:
        text = _("Same Wi-Fi as this PC")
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
                                       round(oy + (y + 1) * cell), fill=QR_INK, outline="", tags=("qr", "qrmod"))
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
            c.itemconfigure(self.path, fill=PATH)

        if not (self.count or self.active or self.feed or self.sent_count):
            c.itemconfigure(self.status, text=_("Waiting for your phone") + "." * (int(t * 2) % 4))

        beat = (t % 6.0) / 0.9                                                # heart: lub-dub every 6 s
        pulse = math.sin(math.pi * beat * 2) if beat < 1 else 0
        size = 13 + round(4 * max(0.0, pulse))
        if size != self.heart_size:
            self.heart_size = size
            c.itemconfigure(self.heart, font=(FONT, size))

        if c.itemcget(self.upd_text, "state") != "hidden":                       # update pill breathes
            c.itemconfigure("updpill_bg", fill=mix(PILL_BG, PILL_BG2, 0.5 + 0.5 * math.sin(t * 3)))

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
        self._rr(sx - 18, sy - 15, sx + 18, sy + 15, 5, fill=PAPER, outline=TILE_EDGE, width=p(1.5), tags=tag)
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
        for _i in range(n):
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
        self.c.itemconfigure(self.counter_label, text=_("file landed") if self.count == 1 else _("files landed"))
        self.animate(0.4, lambda q: self.c.itemconfigure(
            self.counter, font=(FONT, 34 + round(14 * math.sin(math.pi * q)), "bold"),
            fill=mix(INK, DEEP, math.sin(math.pi * q))), ease=linear)

    def _add_feed(self, text: str, color: str, path: str | None = None, action=None, animate: bool = True) -> None:
        c, p = self.c, self.p
        if animate:
            self.feed_data.insert(0, (text, color, path, action))
            del self.feed_data[len(FEED_Y):]
        fx = FOLDER[0]
        # Older lines slide down a slot; the oldest drops off.
        for i, item in enumerate(list(self.feed)):
            if i + 1 >= len(FEED_Y):
                c.delete(item)
                self.feed.remove(item)
                continue
            y0, y1 = FEED_Y[i], FEED_Y[i + 1]
            if animate:
                self.animate(0.3, lambda q, it=item, a=y0, b=y1: c.coords(it, c.coords(it)[0], p(a + (b - a) * q)))
            else:
                c.coords(item, c.coords(item)[0], p(y1))
        item = c.create_text(p(fx + (40 if animate else 0)), p(FEED_Y[0]), text=shorten(text, 50), font=(FONT, 10),
                             fill=ACCENT if animate else color)
        self.feed.insert(0, item)
        self._fade_feed()
        if animate:
            self.animate(0.45, lambda q: (c.coords(item, p(fx + 40 * (1 - q)), c.coords(item)[1]),
                                          c.itemconfigure(item, fill=mix(ACCENT, color, q))))
        if path or action:
            tag = f"feed{next(self.ids)}"
            c.addtag_withtag(tag, item)
            self._clickable(tag, action or (lambda: os.path.exists(path) and reveal(path, select=True)))

    def _fade_feed(self) -> None:
        """Older feed lines fade a step per position (from their own colour, so it never compounds)."""
        for i, item in enumerate(self.feed[1:], start=1):
            if i < len(self.feed_data):
                self.c.itemconfigure(item, fill=mix(self.feed_data[i][1], BG, 0.3 * i))

    def _toast(self, text: str) -> None:
        c, p = self.c, self.p
        tag = f"toast{next(self.ids)}"
        width = 16 + 7 * len(text)
        self._rr(154 - width / 2, 300, 154 + width / 2, 328, 14, fill=INK, outline="", tags=tag)
        c.create_text(p(154), p(314), text=text, font=(FONT, 9, "bold"), fill=CARD, tags=tag)
        state = {"y": 12.0}
        c.move(tag, 0, p(12))
        self.animate(0.25, lambda q: (c.move(tag, 0, p(12 * (1 - q) - state["y"])), state.update(y=12 * (1 - q))))
        self.root.after(1400, lambda: c.winfo_exists() and c.delete(tag))   # the canvas may have been rebuilt since

    # ---- support panel ---------------------------------------------------------------------
    def _open_support(self) -> None:
        if self.support_win and self.support_win.winfo_exists():
            self.support_win.lift()
            return
        p = lambda n: round(self.p(n))  # noqa: E731
        win = self.support_win = tk.Toplevel(self.root, bg=BG, padx=p(22), pady=p(18))
        win.title(_("Support ShutterShuttle"))
        win.resizable(False, False)
        win.transient(self.root)
        try:
            win.iconbitmap(os.path.join(ASSETS, "icon.ico"))
        except tk.TclError:
            pass

        def button(parent, text, command, primary=False, **kw):
            fill, hover = (ACCENT, ACCENT_DARK) if primary else (CREAM, CREAM_HOVER)
            b = tk.Button(parent, text=text, command=command, relief="flat", borderwidth=0, cursor="hand2",
                          font=(FONT, 9, "bold"), bg=fill, fg=ON_ACCENT if primary else INK, activebackground=hover,
                          activeforeground=ON_ACCENT if primary else INK,
                          padx=p(12), pady=p(4), **kw)
            b.bind("<Enter>", lambda _e: b.configure(bg=hover))
            b.bind("<Leave>", lambda _e: b.configure(bg=fill))
            return b

        head = tk.Frame(win, bg=BG)
        head.pack(fill="x")
        tk.Label(head, text="♥", font=(FONT, 18), fg=PINK, bg=BG).pack(side="left")
        tk.Label(head, text=" " + _("Support ShutterShuttle"), font=(FONT, 14, "bold"), fg=INK, bg=BG).pack(side="left")
        tk.Label(win, text=_("ShutterShuttle is free and open source. If it saved you a few emails to "
                             "yourself, chipping in keeps it going. Thank you!"),
                 font=(FONT, 9), fg=MUTED, bg=BG, wraplength=p(360), justify="left").pack(anchor="w", pady=(p(4), p(12)))

        button(win, _("♥  Sponsor on GitHub"), lambda: webbrowser.open(support.GITHUB_SPONSORS),
               primary=True).pack(fill="x", ipady=p(4))

        tk.Label(win, text=_("Or send crypto"), font=(FONT, 10, "bold"), fg=INK, bg=BG).pack(anchor="w", pady=(p(14), p(4)))
        for label, address in support.CRYPTO:
            row = tk.Frame(win, bg=BG)
            row.pack(fill="x", pady=p(2))
            tk.Label(row, text=label, font=(FONT, 8, "bold"), fg=MUTED, bg=BG).pack(anchor="w")
            line = tk.Frame(row, bg=BG)
            line.pack(fill="x")
            value = tk.StringVar(value=address)
            tk.Entry(line, textvariable=value, state="readonly", relief="flat", font=("Consolas", 8),
                     readonlybackground=CARD, fg=INK, width=44, highlightthickness=0).pack(side="left", fill="x", expand=True, ipady=p(3))

            def copy(a=address, holder=line) -> None:
                self.root.clipboard_clear()
                self.root.clipboard_append(a)
                b = holder.copy_button  # type: ignore[attr-defined]
                b.configure(text=_("Copied ✓"))
                win.after(1200, lambda: b.winfo_exists() and b.configure(text=_("Copy")))
            line.copy_button = button(line, _("Copy"), copy, width=9)  # type: ignore[attr-defined]
            line.copy_button.pack(side="left", padx=(p(6), 0))  # type: ignore[attr-defined]

        # Centre over the main window and fade in
        self.center(win)
        winextras.set_dark_titlebar(win, theme.dark)
        try:
            win.attributes("-alpha", 0.0)
            self.animate(0.22, lambda q: win.winfo_exists() and win.attributes("-alpha", q))
        except tk.TclError:
            pass

    # ---- actions ---------------------------------------------------------------------------
    def _copy_link(self) -> None:
        self.root.clipboard_clear()
        self.root.clipboard_append(self.url)
        self._toast(_("Link copied"))

    def _next_address(self) -> None:
        self.addr_index = (self.addr_index + 1) % len(self.addresses)
        self._refresh_qr()
        self._update_subcaption()
        self._toast(_("Using {ip}", ip=self.addresses[self.addr_index]))

    # ---- send to phone: a little menu (files / clipboard text) -----------------------------
    def _toggle_menu(self) -> None:
        if self.menu_open:
            return self._close_menu()
        self.menu_open = True
        c, p = self.c, self.p
        x1, y1, x2, y2 = 440, 70, 660, 176
        self._rr(x1 + 3, y1 + 5, x2 + 3, y2 + 5, 16, fill=MENU_SHADOW, outline="", tags="menu")
        self._rr(x1, y1, x2, y2, 16, fill=CARD, outline=CARD_EDGE, width=p(1.5), tags="menu")
        rows = [(_("Photos & files…"), _("Pick files to send"), self._send_files, "▣"),
                (_("Clipboard text"), _("Send what you copied (Ctrl+V)"), self._send_clipboard, "✎")]
        for i, (title, sub, cmd, icon) in enumerate(rows):
            ry = y1 + 8 + i * 44
            tag = f"menurow{i}"
            bg = self._rr(x1 + 6, ry, x2 - 6, ry + 40, 10, fill=CARD, outline="", tags=("menu", tag))
            c.create_oval(p(x1 + 14), p(ry + 6), p(x1 + 42), p(ry + 34), fill=CREAM, outline="", tags=("menu", tag))
            c.create_text(p(x1 + 28), p(ry + 20), text=icon, font=(FONT, 11, "bold"), fill=ACCENT_DARK,
                          tags=("menu", tag))
            t1 = c.create_text(p(x1 + 52), p(ry + 13), text=title, anchor="w", font=(FONT, 9, "bold"), fill=INK,
                               tags=("menu", tag))
            t2 = c.create_text(p(x1 + 52), p(ry + 28), text=sub, anchor="w", font=(FONT, 8), fill=MUTED,
                               tags=("menu", tag))
            self._fit(t1, x2 - x1 - 62, 9)
            self._fit(t2, x2 - x1 - 62, 8, "normal")
            self._clickable(tag, lambda cmd=cmd: (self._close_menu(), cmd()))
            c.tag_bind(tag, "<Enter>", lambda _e, b=bg: c.itemconfigure(b, fill=CREAM), add="+")
            c.tag_bind(tag, "<Leave>", lambda _e, b=bg: c.itemconfigure(b, fill=CARD), add="+")
        c.create_text(p((x1 + x2) / 2), p(y2 - 9), text=_("or drag files onto this window"), font=(FONT, 7),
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
            parent=self.root, title=_("Pick photos or videos to send to your phone"), initialdir=self.server.folder,
            filetypes=[(_("Photos & videos"), "*.jpg *.jpeg *.png *.heic *.heif *.gif *.webp *.mov *.mp4 *.m4v"),
                       (_("All files"), "*.*")])
        if paths:
            self._share(list(paths))

    def _share(self, paths: list[str]) -> None:
        files = winextras.expand_paths(paths)
        if not files:
            self._toast(_("Nothing to send there"))
            return
        added = self.server.share(files)
        self._update_badge()
        if not added:
            self._toast(_("Already on its way"))
            return
        self._toast(plural(added, "1 file ready on your phone", "{n} ready on your phone"))
        if not self.hidden:
            for i in range(min(added, 4)):
                self.root.after(i * 220, lambda: self._launch_flight(outgoing=True))

    def _send_clipboard(self) -> None:
        try:
            text = self.root.clipboard_get()
        except tk.TclError:
            text = ""
        if not text.strip():
            self._toast(_("Copy some text first"))
            return
        if self.server.share_text(text):
            history.record("out", "text", text=text.strip())
            self._history_changed()
            self._update_badge()
            self._toast(_("Text sent to your phone"))
            self._launch_flight(outgoing=True)
        else:
            self._toast(_("Already on its way"))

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
        question = plural(n, "Stop offering 1 item to your phone?\n\nNothing is deleted. It just disappears from the "
                             "phone page.", "Stop offering {n} items to your phone?\n\nNothing is deleted. They just "
                                            "disappear from the phone page.")
        if n and messagebox.askyesno(config.APP_NAME, question, parent=self.root):
            self.server.clear_outbox()
            self._update_badge()

    # ---- right-click menu --------------------------------------------------------------------
    def _build_context_menu(self) -> None:
        m = self.ctx = tk.Menu(self.root, tearoff=0, font=(FONT, 10), bg=CARD, fg=INK, activebackground=CREAM,
                               activeforeground=INK, relief="flat", borderwidth=1, disabledforeground=MUTED)
        m.add_command(label=_("📤  Send photos & files to phone…"), command=self._send_files)
        m.add_command(label=_("📋  Send clipboard text to phone"), command=self._send_clipboard, accelerator="Ctrl+V")
        m.add_separator()
        m.add_command(label=_("📂  Open photos folder"), command=lambda: reveal(self.server.folder))
        m.add_command(label=_("🗂  Change photos folder…"), command=self._choose_folder)
        m.add_command(label=_("🔗  Copy phone link"), command=self._copy_link)
        m.add_command(label=_("🕘  History"), command=self._open_history)
        m.add_command(label=_("🔌  Import from phone (USB)…"), command=self._open_import)
        m.add_separator()
        m.add_command(label=_("⚙  Settings"), command=self._open_settings)
        m.add_command(label=_("✨  Check for updates"), command=self._check_updates_from_menu)
        m.add_command(label=_("♥  Support ShutterShuttle"), command=self._open_support)
        m.add_separator()
        m.add_command(label=_("⤓  Hide to tray"), command=self._close_window)
        m.add_command(label=_("✕  Quit"), command=self._quit)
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
            self._toast(_("Checking for updates…"))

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

    def set_theme(self, choice: str) -> None:
        self.cfg["theme"] = choice
        config.save(self.cfg)
        if theme.set_dark(theme.resolve(choice)):
            self._rebuild_ui()
            self._toast(_("Dark mode on") if theme.dark else _("Light mode on"))

    def set_language(self, choice: str) -> None:
        self.cfg["language"] = choice
        config.save(self.cfg)
        before = i18n.current()
        if i18n.set_language(choice) != before:
            self._rebuild_ui()

    def _watch_system_theme(self) -> None:
        """Theme set to Auto: follow Windows when it switches between light and dark."""
        try:
            if self.cfg.get("theme", "auto") == "auto" and not self.hidden and \
                    theme.set_dark(theme.resolve("auto")):
                self._rebuild_ui()
        except Exception:  # noqa: BLE001
            log("theme watch failed:\n" + traceback.format_exc())
        self.root.after(3000, self._watch_system_theme)

    def _rebuild_ui(self) -> None:
        """Redraw the whole window in the new theme or language, keeping what it was showing."""
        reopen_settings = bool(self.settings_win and self.settings_win.exists())
        reopen_history = bool(self.history_win and self.history_win.exists())
        reopen_import = bool(self.import_win and self.import_win.exists())
        for win in (self.settings_win and self.settings_win.win, self.history_win and self.history_win.win,
                    self.support_win, self.import_win and self.import_win.win):
            try:
                if win is not None and win.winfo_exists():
                    win.destroy()
            except tk.TclError:
                pass
        self._close_menu()
        pill = self.c.itemcget(self.upd_text, "state") != "hidden"
        feed = list(self.feed_data)
        thumbs = list(reversed(self.thumbs))
        self.tweens.clear()
        self.flights = 0
        self.feed = []
        self.thumbs = []
        self.gal_offset = 0.0
        self.c.destroy()
        self.root.configure(bg=BG)
        self._make_canvas()
        self._draw_scene()
        self._refresh_qr()
        self._hook_drop()
        if self.count:
            self.c.itemconfigure(self.counter, text=f"{self.count:,}")
            self.c.itemconfigure(self.counter_label, text=_("file landed") if self.count == 1 else _("files landed"))
        self._update_badge()
        if pill:
            self._show_update_pill()
        for text, color, path, action in reversed(feed):
            self._add_feed(text, color, path, action, animate=False)
        for th in thumbs:
            self._add_thumb(th["path"], None, phone=th.get("phone", ""), size=th.get("size", 0), photo=th["photo"],
                            animate=False)
        self._update_status()
        self._build_context_menu()
        winextras.set_dark_titlebar(self.root, theme.dark)
        if reopen_settings:
            self.root.after(50, lambda: setattr(self, "settings_win", SettingsPanel(self, fade=False)))
        if reopen_history:
            self.root.after(80, self._open_history)
        if reopen_import:
            self.root.after(110, self._open_import)

    def set_autostart(self, value: bool):
        try:
            winextras.set_autostart(value)
        except OSError as exc:
            messagebox.showerror(config.APP_NAME, _("Couldn't change that:\n{error}", error=exc), parent=self.root)
            return False
        return True

    def new_link(self) -> None:
        self.server.token = self.cfg["token"] = ShuttleServer.new_token()
        config.save(self.cfg)
        self._refresh_qr()
        self._toast(_("New link made. Scan again on your phone"))

    # ---- history -----------------------------------------------------------------------------
    def _open_import(self) -> None:
        self._close_menu()
        if self.import_win and self.import_win.exists():
            self.import_win.lift()
            return
        self.import_win = ImportWindow(self)

    def open_folder(self) -> None:
        reveal(self.server.folder)

    def _usb_update(self, update: dict) -> None:
        if self.import_win and self.import_win.exists():
            self.import_win.render(self.usb.state, self.usb.devices)
        phase = update.get("phase")
        if phase in ("done", "stopped") and "new" in update:
            n = update.get("new", 0)
            msg = plural(n, "1 new photo imported", "{n} new photos imported") if n else _("Nothing new on the phone")
            self._toast(msg)
            if not self._window_in_view():
                self.tray.notify("ShutterShuttle", msg)

    def _open_history(self) -> None:
        self._close_menu()
        if self.history_win and self.history_win.exists():
            self.history_win.lift()
            return
        self.history_win = HistoryWindow(self)

    def _history_changed(self) -> None:
        if self.history_win and self.history_win.exists():
            self.history_win.win.after(400, self.history_win.reload)

    # ---- gallery -----------------------------------------------------------------------------
    def _thumb_worker(self) -> None:          # background thread: decode photos, never touch Tk
        size = max(16, round(THUMB * self.scale))
        while True:
            path, phone, nbytes = self.thumb_jobs.get()
            image = media.thumbnail(path, size)
            self.events.put({"type": "ui", "action": "thumb", "path": path, "image": image, "phone": phone,
                             "size": nbytes})

    def _add_thumb(self, path: str, image, phone: str = "", size: int = 0, photo=None, animate: bool = True) -> None:
        c, p = self.c, self.p
        c.itemconfigure(self.gal_empty, state="hidden")
        tag = f"thumb{next(self.ids)}"
        x, y = GAL_LEFT, GALLERY[1] + 26
        if image is not None and photo is None:
            try:
                from PIL import ImageTk
                photo = ImageTk.PhotoImage(image)
            except Exception:  # noqa: BLE001
                photo = None
        self._rr(x - 2, y - 2, x + THUMB + 2, y + THUMB + 2, 8, fill=CARD, outline=TILE_EDGE, width=p(1),
                 tags=(tag, "thumbs", tag + "frame"))
        if photo is not None:
            c.create_image(p(x), p(y), image=photo, anchor="nw", tags=(tag, "thumbs"))
        else:
            kind = media.kind(path)
            self._rr(x, y, x + THUMB, y + THUMB, 7, fill="#3A2F25" if kind == "video" else CARD_SHADOW, outline="",
                     tags=(tag, "thumbs"))
            if kind == "video":
                c.create_polygon(p(x + 26), p(y + 22), p(x + 26), p(y + 42), p(x + 43), p(y + 32), fill=CARD,
                                 outline="", tags=(tag, "thumbs"))
            ext = os.path.splitext(path)[1][1:].upper()[:4]
            c.create_text(p(x + THUMB / 2), p(y + THUMB - 9), text=ext, font=(FONT, 7, "bold"),
                          fill="#D6C7B2" if kind == "video" else MUTED, tags=(tag, "thumbs"))
        if phone:      # which phone sent it: a coloured initial in the corner (full name on hover)
            bx, by = x + THUMB - 9, y + THUMB - 9
            c.create_oval(p(bx - 9), p(by - 9), p(bx + 9), p(by + 9), fill=device_color(phone), outline=PAPER,
                          width=p(1.5), tags=(tag, "thumbs"))
            c.create_text(p(bx), p(by), text=device_initial(phone), font=(FONT, 7, "bold"), fill="#FFFFFF",
                          tags=(tag, "thumbs"))
        self.thumbs.insert(0, {"tag": tag, "photo": photo, "path": path, "phone": phone, "size": size})
        info = os.path.basename(path) + (_(" from {phone}", phone=phone) if phone else "") + \
            (f"  ·  {human_size(size)}" if size else "")

        def hover(on: bool) -> None:
            c.configure(cursor="hand2" if on else "")
            c.itemconfigure(tag + "frame", outline=ACCENT if on else TILE_EDGE, width=p(2 if on else 1))
            c.itemconfigure(self.gal_label, text=shorten(info, 70) if on else _("RECENT ARRIVALS"),
                            fill=INK if on else MUTED, font=(FONT, 8 if on else 7, "bold"))
        c.tag_bind(tag, "<Enter>", lambda _e: hover(True))
        c.tag_bind(tag, "<Leave>", lambda _e: hover(False))
        c.tag_bind(tag, "<Button-1>", lambda _e: os.path.exists(path) and reveal(path, select=True))
        for old in self.thumbs[60:]:          # keep memory in check
            c.delete(old["tag"])
        del self.thumbs[60:]
        # The newest drops in at the left; the rest slide right (and any scrolling resets).
        shift = THUMB_STEP + self.gal_offset
        self.gal_offset = 0.0
        if not animate:
            for th in self.thumbs[1:]:
                c.move(th["tag"], p(shift), 0)
            c.tag_raise("galmask")
            return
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
        chosen = filedialog.askdirectory(title=_("Where should photos land?"), initialdir=self.server.folder,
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
            messagebox.showerror(config.APP_NAME, _("Can't save photos there:\n{error}", error=exc))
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
            self.tray.notify(_("ShutterShuttle update"),
                             _("Version {version} is ready. Open ShutterShuttle to update.", version=info["version"]))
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
        self.announcer.stop()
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
        errors = logged = False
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
                    self._toast(_("{name} connected", name=shorten(ev["name"], 24)))
                continue
            if kind == "text":
                feed.append(self._got_text(ev))
                history.record("in", "text", text=ev["text"], phone=ev.get("phone", ""))
                logged = True
                continue
            if kind == "receiving":
                self.active[uid] = [name, ev.get("size", 0), 0, ev.get("phone", "")]
                new_flights += 1
            elif kind == "progress":
                if uid in self.active:
                    self.active[uid][2] = ev.get("received", 0)
            elif kind == "sent":
                sent += 1
                who = f"  ·  {shorten(ev['phone'], 18)}" if ev.get("phone") else ""
                feed.append((_("↗  {name} sent to phone", name=shorten(name, 24)) + who, INK, None))
                history.record("out", "file", name=name, size=ev.get("size", 0), phone=ev.get("phone", ""),
                               path=ev.get("path", ""))
                logged = True
            elif kind == "skipped":
                feed.append((_("↺  {n} already here, skipped", n=f"{ev.get('count', 0):,}"), MUTED, None))
            else:
                self.active.pop(uid, None)
                if kind == "saved":
                    landed += 1
                    self.total_bytes += ev.get("size", 0)
                    phone = ev.get("phone", "")
                    who = f"  ·  {shorten(phone, 18)}" if phone else ""
                    feed.append((f"✓  {shorten(name, 24)}  ·  {human_size(ev.get('size', 0))}{who}", INK, ev.get("path")))
                    if ev.get("path") and self.thumb_jobs.qsize() < 8:   # a big import: only the latest few
                        self.thumb_jobs.put((ev["path"], phone, ev.get("size", 0)))
                    history.record("in", "file", name=name, size=ev.get("size", 0), phone=phone,
                                   path=ev.get("path", ""))
                    logged = True
                    if away:
                        self.note["count"] += 1
                        self.note["bytes"] += ev.get("size", 0)
                        if ev.get("phone"):
                            self.note["phones"].add(ev["phone"])
                elif kind == "duplicate":
                    feed.append((_("↺  {name} is already here", name=name), MUTED, ev.get("path")))
                elif kind == "error":
                    errors = True
                    feed.append((f"✗  {name}: {ev.get('message') or _('failed')}", BAD, None))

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
        if logged:
            self._history_changed()
        self._update_status()

    def _handle_update_event(self, ev: dict) -> None:
        kind, dlg = ev["type"], self.update_dialog
        if kind == "update_available":
            self.update_info = ev["info"]
            self.root.after(0, self._open_update_dialog)     # outside event handling, so it can't stall it
        elif kind == "update_checked":
            cb, self.update_cb = self.update_cb, None
            if ev["error"]:
                message = _("Couldn't reach GitHub")
            elif ev["info"]:
                self.update_info = ev["info"]
                message = _("{version} is out!", version=ev["info"]["version"])
                self.root.after(0, lambda: self._open_update_dialog(force=True))
            else:
                message = _("You're up to date ✓")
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
                self.tray.notify("ShutterShuttle", _("Clipboard text sent to your phone"))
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
            self._add_thumb(ev["path"], ev["image"], phone=ev.get("phone", ""), size=ev.get("size", 0))
        elif action == "history":
            self._show_window()
            self.root.after(150, self._open_history)
        elif action == "usb":
            if "update" in ev:
                self._usb_update(ev["update"])
            else:                                    # from the tray menu
                self._show_window()
                self.root.after(150, self._open_import)

    def _got_text(self, ev: dict):
        text, phone = ev["text"], ev.get("phone") or _("your phone")
        self.root.clipboard_clear()
        self.root.clipboard_append(text)
        self._toast(_("Text from phone copied"))
        if not self._window_in_view():
            self.tray.notify(_("Text from {phone}", phone=phone), _("Copied to your clipboard:\n{text}",
                                                                      text=shorten(text, 120)))
        one_line = " ".join(text.split())
        link = one_line if one_line.startswith(("http://", "https://")) and " " not in one_line else None

        def again() -> None:
            self.root.clipboard_clear()
            self.root.clipboard_append(text)
            self._toast(_("Copied again"))
        return (f"✉  {phone}: {one_line}", LINK, None, (lambda: webbrowser.open(link)) if link else again)

    def _window_in_view(self) -> bool:
        try:
            return self.root.state() == "normal" and self.root.focus_displayof() is not None
        except (tk.TclError, KeyError):
            return False

    # One notification per transfer, once it's done: wait until nothing is uploading and nothing new has landed for a
    # little while (a phone backing up hundreds of photos sends them back to back, with short gaps between files).
    QUIET_MS = 12000

    def _notify_soon(self) -> None:
        self.note["last"] = time.monotonic()
        if not self.note["due"]:
            self.note["due"] = True
            self.root.after(self.QUIET_MS, self._flush_notification)

    def _flush_notification(self) -> None:
        n = self.note
        quiet_for = (time.monotonic() - n.get("last", 0)) * 1000
        if self.active or quiet_for < self.QUIET_MS:
            self.root.after(max(1000, int(self.QUIET_MS - quiet_for)) if not self.active else 3000,
                            self._flush_notification)
            return
        if n["count"]:
            who = _(" from {phones}", phones=", ".join(sorted(n["phones"]))) if n["phones"] else ""
            what = plural(n["count"], "1 photo landed", "{n} photos landed")
            self.tray.notify("ShutterShuttle", f"{what}{who} ({human_size(n['bytes'])})")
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
                self.tray.notify(_("ShutterShuttle is still running"),
                                 _("It's in the tray, ready for your phone. Right-click the icon to quit."))
        else:
            self._quit()

    def _update_status(self) -> None:
        if self.active:
            total = sum(a[1] for a in self.active.values())
            got = sum(a[2] for a in self.active.values())
            pct = int(100 * got / total) if total else 0
            if len(self.active) == 1:
                name, size, _got, phone = next(iter(self.active.values()))
                who = _(" from {phone}", phone=shorten(phone, 16)) if phone else ""
                text = _("Receiving {name}{who} ({size}) · {pct}%", name=shorten(name, 22), who=who,
                         size=human_size(size), pct=pct)
            else:
                text = _("Receiving {n} files · {got} of {total}", n=len(self.active), got=human_size(got),
                         total=human_size(total))
            self.c.itemconfigure(self.status, text=text, fill=DEEP)
        elif self.count or self.sent_count:
            parts = [_("{size} landed", size=human_size(self.total_bytes))] if self.count else []
            if self.sent_count:
                parts.append(_("{n} sent to phone", n=f"{self.sent_count:,}"))
            self.c.itemconfigure(self.status, text=" · ".join(parts), fill=MUTED)
        else:
            self.c.itemconfigure(self.status, text="", fill=MUTED)

    def _quit(self) -> None:
        self.announcer.stop()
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
    if "--list-devices" in sys.argv:          # troubleshooting: what USB import can see, written to the log
        from .usb_import import list_devices
        log("USB devices with photos: " + (", ".join(list_devices()) or "none"))
        return
    if _wake_running_copy():
        return
    root = tk.Tk()
    root.report_callback_exception = lambda *exc: log("".join(traceback.format_exception(*exc)))
    App(root, start_hidden="--tray" in sys.argv)
    root.mainloop()
