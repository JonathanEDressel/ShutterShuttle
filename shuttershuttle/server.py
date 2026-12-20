"""Tiny local web server that receives photos uploaded from a phone's browser."""

from __future__ import annotations

import hashlib
import html
import json
import os
import re
import secrets
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Callable
from urllib.parse import parse_qs, urlparse

from .phone_page import PHONE_PAGE

CHUNK = 1024 * 1024
_ASSETS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")
_PUBLIC_IMAGES = {"/logo.png": "logo-256.png", "/apple-touch-icon.png": "apple-touch-icon.png"}
_INVALID_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_RESERVED_NAMES = {"CON", "PRN", "AUX", "NUL"} | {f"{p}{i}" for p in ("COM", "LPT") for i in range(1, 10)}


def safe_filename(name: str) -> str:
    """Turn whatever the phone sent into a filename that is safe on Windows/macOS/Linux."""
    name = name.replace("\\", "/").rsplit("/", 1)[-1]
    name = _INVALID_CHARS.sub("_", name).strip().strip(".")
    if not name:
        name = f"photo-{time.strftime('%Y%m%d-%H%M%S')}"
    stem, ext = os.path.splitext(name)
    if stem.upper() in _RESERVED_NAMES:
        stem = "_" + stem
    return stem[:150] + ext[:20]


def _sha256_of(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(CHUNK), b""):
            h.update(chunk)
    return h.hexdigest()


class _HTTPServer(ThreadingHTTPServer):
    # On Windows SO_REUSEADDR lets two processes bind the same port; we want a clean failure instead.
    allow_reuse_address = False
    allow_reuse_port = False
    daemon_threads = True
    app: "ShuttleServer"


class _Handler(BaseHTTPRequestHandler):
    server: _HTTPServer
    server_version = "ShutterShuttle"
    timeout = 120  # drop connections that stall (e.g. the phone went to sleep)

    def log_message(self, format, *args):  # keep the console quiet
        pass

    # ---- helpers -------------------------------------------------------------------------
    def _send(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _send_json(self, status: int, payload: dict) -> None:
        self._send(status, json.dumps(payload).encode(), "application/json")

    def _authorized(self, qs: dict) -> bool:
        given = qs.get("k", [""])[0].encode("utf-8", "replace")
        return secrets.compare_digest(given, self.server.app.token.encode())

    # ---- routes --------------------------------------------------------------------------
    def do_GET(self):
        url = urlparse(self.path)
        qs = parse_qs(url.query)
        if url.path in ("/", "/index.html"):
            if not self._authorized(qs):
                body = (
                    "<!doctype html><meta name=viewport content='width=device-width,initial-scale=1'>"
                    "<body style='font-family:system-ui;padding:32px;text-align:center'>"
                    "<h2>This link has expired</h2><p>Scan the QR code in ShutterShuttle on your computer again.</p>"
                )
                return self._send(403, body.encode(), "text/html; charset=utf-8")
            page = PHONE_PAGE.replace("{{PC_NAME}}", html.escape(socket.gethostname()))
            return self._send(200, page.encode(), "text/html; charset=utf-8")
        if url.path in _PUBLIC_IMAGES:
            with open(os.path.join(_ASSETS, _PUBLIC_IMAGES[url.path]), "rb") as f:
                return self._send(200, f.read(), "image/png")
        self._send(404, b"Not found", "text/plain")

    def do_POST(self):
        url = urlparse(self.path)
        qs = parse_qs(url.query)
        if url.path != "/upload":
            return self._send(404, b"Not found", "text/plain")
        if not self._authorized(qs):
            return self._send_json(403, {"error": "Expired link. Scan the QR code again."})
        try:
            remaining = int(self.headers.get("Content-Length", ""))
        except ValueError:
            return self._send_json(411, {"error": "Content-Length required"})

        app = self.server.app
        name = safe_filename(qs.get("name", [""])[0])
        try:
            mtime = int(qs.get("mtime", ["0"])[0]) / 1000
        except ValueError:
            mtime = 0

        folder = app.folder
        tmp = os.path.join(folder, f".{secrets.token_hex(6)}.shuttle-part")
        app.emit("receiving", name=name, size=remaining)
        digest = hashlib.sha256()
        received = 0
        try:
            os.makedirs(folder, exist_ok=True)
            with open(tmp, "wb") as f:
                while remaining > 0:
                    chunk = self.rfile.read(min(CHUNK, remaining))
                    if not chunk:
                        break
                    f.write(chunk)
                    digest.update(chunk)
                    remaining -= len(chunk)
                    received += len(chunk)
            if remaining:
                raise ConnectionError("upload was interrupted")
            path, duplicate = app.commit(tmp, name, received, digest.hexdigest(), mtime)
        except Exception as exc:  # noqa: BLE001 - report anything back to the phone and the GUI
            try:
                os.remove(tmp)
            except OSError:
                pass
            app.emit("error", name=name, message=str(exc))
            try:
                self._send_json(500, {"error": str(exc)})
            except OSError:
                pass
            return

        app.emit("duplicate" if duplicate else "saved", name=os.path.basename(path), path=path, size=received)
        self._send_json(200, {"status": "duplicate" if duplicate else "saved", "name": os.path.basename(path)})


class ShuttleServer:
    """Owns the HTTP server, the destination folder and the per-session access key."""

    def __init__(self, folder: str, on_event: Callable[[dict], None]):
        self.folder = folder
        self.on_event = on_event
        self.token = secrets.token_urlsafe(9)  # new key every launch; old QR codes stop working
        self._lock = threading.Lock()
        self._httpd: _HTTPServer | None = None

    def start(self, preferred_port: int = 8765) -> int:
        last_error: OSError | None = None
        for port in (preferred_port, preferred_port + 1, preferred_port + 2, 0):
            try:
                self._httpd = _HTTPServer(("0.0.0.0", port), _Handler)
                break
            except OSError as exc:
                last_error = exc
        else:
            raise last_error or OSError("could not start server")
        self._httpd.app = self
        threading.Thread(target=self._httpd.serve_forever, name="shuttle-http", daemon=True).start()
        return self.port

    @property
    def port(self) -> int:
        assert self._httpd is not None
        return self._httpd.server_address[1]

    def stop(self) -> None:
        if self._httpd:
            self._httpd.shutdown()
            self._httpd.server_close()

    def emit(self, kind: str, **data) -> None:
        try:
            self.on_event({"type": kind, **data})
        except Exception:  # noqa: BLE001 - never let a GUI hiccup break an upload
            pass

    def commit(self, tmp: str, name: str, size: int, digest: str, mtime: float) -> tuple[str, bool]:
        """Move a finished upload into place. Returns (path, was_duplicate)."""
        folder = os.path.dirname(tmp)
        stem, ext = os.path.splitext(name)
        with self._lock:
            n = 0
            while True:
                candidate = os.path.join(folder, name if n == 0 else f"{stem} ({n}){ext}")
                if not os.path.exists(candidate):
                    break
                # Same name, same bytes? Then we already have this photo: don't make a copy.
                if os.path.getsize(candidate) == size and _sha256_of(candidate) == digest:
                    os.remove(tmp)
                    return candidate, True
                n += 1
            os.replace(tmp, candidate)
        if 0 < mtime < time.time() + 86400:
            try:
                os.utime(candidate, (mtime, mtime))
            except OSError:
                pass
        return candidate, False
