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

from . import __version__, config, support, updater
from .server import ShuttleServer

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

W, H = 720, 440                 # window size in logical (96-dpi) pixels
FOLDER = (500, 150)             # folder icon centre
FLIGHT_FROM = (284, 226)        # right edge of the QR card
FLIGHT_VIA = (392, 30)          # arc control point
STATUS_Y = 300                  # live status line (waiting / receiving / total)
FEED_Y = (324, 346, 368)        # three lines of recent arrivals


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


def screen_locked() -> bool:
    """True while Windows is locked (or a secure screen like UAC is up). Drawing then is pointless and risky."""
    if sys.platform != "win32":
        return False
    import ctypes
    user32 = ctypes.windll.user32
    user32.OpenInputDesktop.restype = ctypes.c_void_p
    user32.CloseDesktop.argtypes = [ctypes.c_void_p]
    desk = user32.OpenInputDesktop(0, False, 0x0100)  # DESKTOP_SWITCHDESKTOP
    if not desk:
        return True
    user32.CloseDesktop(desk)
    return False


def log(text: str) -> None:
    try:
        with open(config.LOG_PATH, "a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')}  {text.rstrip()}\n")
    except OSError:
        pass


# ---- the app ----------------------------------------------------------------------------------
class App:
    def __init__(self, root: tk.Tk):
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
        self.update_note: str | None = None     # shown in the status line while an update downloads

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

        self.server = ShuttleServer(folder, self.events.put)
        try:
            self.server.start(int(self.cfg.get("port", 8765)), ssl_context=self.ssl_context)
        except OSError as exc:
            messagebox.showerror(config.APP_NAME, f"Couldn't start the receiver:\n{exc}")
            raise SystemExit(1)

        self._setup_window()
        self._draw_scene()
        self._refresh_qr()
        root.protocol("WM_DELETE_WINDOW", self._quit)
        root.after(100, self._poll)
        root.after(16, self._tick)
        updater.cleanup_after_update()
        root.after(15000, updater.cleanup_after_update)   # in case the old copy was still closing
        root.after(4000, lambda: threading.Thread(target=self._check_for_update, daemon=True).start())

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

        # Send to phone: pick files on the PC, they show up on the phone page
        send_bg = self._rr(462, 30, 592, 62, 16, fill=ACCENT, outline="", tags="send")
        self._rr(478, 38, 490, 55, 3, fill="", outline="#1c1917", width=p(1.6), tags="send")   # little phone
        c.create_line(p(482), p(52), p(486), p(52), fill="#1c1917", width=p(1.4), tags="send")
        c.create_text(p(538), p(46), text="Send to phone", font=(FONT, 9, "bold"), fill="#1c1917", tags="send")
        self._clickable("send", self._send_to_phone)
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
                self.hidden = self.root.state() == "iconic" or screen_locked()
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

        if not (self.count or self.active or self.feed or self.sent_count or self.update_note):
            c.itemconfigure(self.status, text="Waiting for your phone" + "." * (int(t * 2) % 4))

        beat = (t % 6.0) / 0.9                                                # heart: lub-dub every 6 s
        pulse = math.sin(math.pi * beat * 2) if beat < 1 else 0
        size = 13 + round(4 * max(0.0, pulse))
        if size != self.heart_size:
            self.heart_size = size
            c.itemconfigure(self.heart, font=(FONT, size))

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

    def _add_feed(self, text: str, color: str, path: str | None = None) -> None:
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
        if path:
            tag = f"feed{next(self.ids)}"
            c.addtag_withtag(tag, item)
            self._clickable(tag, lambda: os.path.exists(path) and reveal(path, select=True))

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
        win.update_idletasks()
        x = self.root.winfo_rootx() + (self.root.winfo_width() - win.winfo_width()) // 2
        y = self.root.winfo_rooty() + max(0, (self.root.winfo_height() - win.winfo_height()) // 2)
        win.geometry(f"+{x}+{max(0, y)}")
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

    def _send_to_phone(self) -> None:
        paths = filedialog.askopenfilenames(
            title="Pick photos or videos to send to your phone", initialdir=self.server.folder,
            filetypes=[("Photos & videos", "*.jpg *.jpeg *.png *.heic *.heif *.gif *.webp *.mov *.mp4 *.m4v"),
                       ("All files", "*.*")])
        if not paths:
            return
        added = self.server.share(paths)
        self._update_badge()
        if not added:
            self._toast("Already on its way")
            return
        self._toast(f"{added} ready on your phone" if added > 1 else "1 file ready on your phone")
        for i in range(min(added, 4)):
            self.root.after(i * 220, lambda: self._launch_flight(outgoing=True))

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
        if n and messagebox.askyesno(config.APP_NAME, f"Stop offering {n:,} file{'s' if n != 1 else ''} to your phone?\n\n"
                                     "Nothing is deleted. They just disappear from the phone page."):
            self.server.clear_outbox()
            self._update_badge()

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

    # ---- updates ---------------------------------------------------------------------------
    def _check_for_update(self) -> None:   # background thread: only touches the event queue
        try:
            info = updater.check()
        except Exception as exc:  # noqa: BLE001 - offline, rate-limited, ... try again next launch
            log(f"update check skipped: {exc}")
            return
        if info:
            self.events.put({"type": "update_available", "info": info})

    def _offer_update(self) -> None:
        info = self.update_info
        if not info:
            return
        if self.active:                      # never interrupt a transfer; ask once it's finished
            self.root.after(5000, self._offer_update)
            return
        lines = [ln.strip() for ln in info["notes"].splitlines()]
        bullets = [ln for ln in lines if ln.startswith(("- ", "* "))] or [ln for ln in lines if ln]
        notes = [ln.strip("-*# ").replace("**", "").replace("`", "") for ln in bullets][:6]
        text = f"ShutterShuttle {info['version']} is out. You have {__version__}."
        if notes:
            text += "\n\nWhat's new:\n" + "\n".join("•  " + shorten(ln, 90) for ln in notes)
        self_update = updater.can_self_update() and info.get("asset_url")
        text += ("\n\nUpdate now? It takes a few seconds, then ShutterShuttle restarts." if self_update
                 else "\n\nOpen the download page?")
        if not messagebox.askyesno(f"{config.APP_NAME} update", text, parent=self.root):
            return
        if not self_update:
            webbrowser.open(info["page"])
            return
        self.update_note = "Downloading update…"
        self._update_status()

        def work() -> None:
            last = [0.0]

            def progress(got: int, total: int) -> None:
                now = time.perf_counter()
                if total and now - last[0] > 0.2:
                    last[0] = now
                    self.events.put({"type": "update_progress", "pct": int(100 * got / total)})
            try:
                path = updater.download(info, progress)
                self.events.put({"type": "update_ready", "path": path})
            except Exception as exc:  # noqa: BLE001
                log("update download failed:\n" + traceback.format_exc())
                self.events.put({"type": "update_failed", "message": str(exc)})
        threading.Thread(target=work, daemon=True).start()

    def _install_update(self, path: str) -> None:
        self.update_note = "Restarting on the new version…"
        self._update_status()
        self.root.update_idletasks()
        self.server.stop()
        try:
            updater.install_and_restart(path)
        except Exception as exc:  # noqa: BLE001
            log("update install failed:\n" + traceback.format_exc())
            self.server.start(self.server.port, ssl_context=self.ssl_context)
            self._update_failed(str(exc))
            return
        self.root.destroy()

    def _update_failed(self, message: str) -> None:
        self.update_note = None
        self._update_status()
        info = self.update_info or {}
        if messagebox.askyesno(f"{config.APP_NAME} update", f"The update didn't work:\n{message}\n\n"
                               "Open the download page to get it by hand?", parent=self.root):
            webbrowser.open(info.get("page", updater.RELEASES_PAGE))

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
        for ev in batch:
            kind, uid, name = ev["type"], ev.get("id"), ev.get("name", "")
            if kind.startswith("update_"):
                self._handle_update_event(ev)
                continue
            if kind == "receiving":
                self.active[uid] = [name, ev.get("size", 0), 0]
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
                    feed.append((f"✓  {name}  ·  {human_size(ev.get('size', 0))}", INK, ev.get("path")))
                elif kind == "duplicate":
                    feed.append((f"↺  {name} is already here", MUTED, ev.get("path")))
                elif kind == "error":
                    errors = True
                    feed.append((f"✗  {name}: {ev.get('message', 'failed')}", BAD, None))

        hidden = self._check_hidden()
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
        for text, color, path in feed[-len(FEED_Y):]:
            self._add_feed(text, color, path)
        self._update_status()

    def _handle_update_event(self, ev: dict) -> None:
        kind = ev["type"]
        if kind == "update_available":
            self.update_info = ev["info"]
            self.root.after(0, self._offer_update)        # outside event handling, so the dialog can't stall it
        elif kind == "update_progress":
            self.update_note = f"Downloading update… {ev['pct']}%"
        elif kind == "update_ready":
            self.root.after(0, lambda: self._install_update(ev["path"]))
        elif kind == "update_failed":
            self.root.after(0, lambda: self._update_failed(ev["message"]))

    def _update_status(self) -> None:
        if self.update_note:
            self.c.itemconfigure(self.status, text=self.update_note, fill=DEEP)
        elif self.active:
            total = sum(a[1] for a in self.active.values())
            got = sum(a[2] for a in self.active.values())
            pct = int(100 * got / total) if total else 0
            if len(self.active) == 1:
                name, size, _ = next(iter(self.active.values()))
                text = f"Receiving {shorten(name, 24)} ({human_size(size)}) · {pct}%"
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
    root = tk.Tk()
    root.report_callback_exception = lambda *exc: log("".join(traceback.format_exception(*exc)))
    App(root)
    root.mainloop()
