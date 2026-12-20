"""Tiny local web server: receives photos uploaded from a phone's browser, and hands the phone files the PC shares."""

from __future__ import annotations

import hashlib
import itertools
import html
import json
import mimetypes
import os
import re
import secrets
import shutil
import socket
import ssl
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Callable
from urllib.parse import parse_qs, quote, urlparse

from .phone_page import PHONE_PAGE

CHUNK = 1024 * 1024
FREE_SPACE_MARGIN = 200 * 1024 * 1024   # keep some room on the disk
MAX_CHECK_BODY = 4 * 1024 * 1024
_ASSETS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")
_PUBLIC_IMAGES = {"/logo.png": "logo-256.png", "/apple-touch-icon.png": "apple-touch-icon.png"}
_INVALID_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_RESERVED_NAMES = {"CON", "PRN", "AUX", "NUL"} | {f"{p}{i}" for p in ("COM", "LPT") for i in range(1, 10)}
_RANGE = re.compile(r"bytes=(\d*)-(\d*)$")
for _ext, _type in ((".heic", "image/heic"), (".heif", "image/heif"), (".mov", "video/quicktime"), (".mp4", "video/mp4"),
                    (".m4v", "video/x-m4v"), (".webp", "image/webp"), (".dng", "image/x-adobe-dng")):
    mimetypes.add_type(_type, _ext)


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
    ssl_context: ssl.SSLContext | None = None

    def process_request_thread(self, request, client_address):
        """Plain HTTP and HTTPS share one port: a TLS handshake always starts with byte 0x16."""
        if self.ssl_context is not None:
            try:
                request.settimeout(15)
                if request.recv(1, socket.MSG_PEEK) == b"\x16":
                    request = self.ssl_context.wrap_socket(request, server_side=True)
            except (OSError, ssl.SSLError):
                # e.g. the phone hasn't accepted our certificate yet and hung up mid-handshake
                self.shutdown_request(request)
                return
        super().process_request_thread(request, client_address)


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
            page = (PHONE_PAGE.replace("{{PC_NAME}}", html.escape(socket.gethostname()))
                    .replace("{{TLS}}", "1" if self.server.ssl_context else "0"))
            return self._send(200, page.encode(), "text/html; charset=utf-8")
        if url.path == "/outbox":
            if not self._authorized(qs):
                return self._send_json(403, {"error": "Expired link. Scan the QR code again."})
            return self._send_json(200, {"items": self.server.app.outbox_list()})
        if url.path.startswith("/get/"):
            if not self._authorized(qs):
                return self._send(403, b"Expired link", "text/plain")
            return self._serve_outgoing(url.path[5:], download=qs.get("dl") == ["1"])
        if url.path in _PUBLIC_IMAGES:
            with open(os.path.join(_ASSETS, _PUBLIC_IMAGES[url.path]), "rb") as f:
                return self._send(200, f.read(), "image/png")
        self._send(404, b"Not found", "text/plain")

    def _serve_outgoing(self, item_id: str, download: bool) -> None:
        """Stream a file the PC shared. Supports Range requests (Safari needs them for videos)."""
        app = self.server.app
        item = app.outbox.get(item_id)
        if not item:
            return self._send(404, b"Not shared any more", "text/plain")
        try:
            f = open(item["path"], "rb")
        except OSError:
            return self._send(404, b"That file is gone from the PC", "text/plain")
        with f:
            size = os.fstat(f.fileno()).st_size
            start, end, status = 0, size - 1, 200
            m = _RANGE.match(self.headers.get("Range", "").strip())
            if m and size:
                a, b = m.groups()
                if a:
                    start, end = int(a), min(int(b), size - 1) if b else size - 1
                elif b:
                    start, end = max(0, size - int(b)), size - 1
                if start > end or start >= size:
                    self.send_response(416)
                    self.send_header("Content-Range", f"bytes */{size}")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                status = 206
            length = end - start + 1 if size else 0
            self.send_response(status)
            self.send_header("Content-Type", item["type"])
            self.send_header("Content-Length", str(length))
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Cache-Control", "private, max-age=3600")
            if status == 206:
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            disposition = "attachment" if download else "inline"
            self.send_header("Content-Disposition", f"{disposition}; filename*=UTF-8''{quote(item['name'])}")
            self.end_headers()
            if self.command == "HEAD":
                return
            f.seek(start)
            remaining = length
            try:
                while remaining > 0:
                    chunk = f.read(min(CHUNK, remaining))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    remaining -= len(chunk)
            except OSError:
                return  # the phone hung up; it can try again
        if download and remaining == 0 and end == size - 1:
            app.emit("sent", name=item["name"], size=size)

    def do_HEAD(self):
        self.do_GET()

    def do_POST(self):
        url = urlparse(self.path)
        qs = parse_qs(url.query)
        if url.path not in ("/upload", "/check", "/saved"):
            return self._send(404, b"Not found", "text/plain")
        if not self._authorized(qs):
            return self._send_json(403, {"error": "Expired link. Scan the QR code again."})
        try:
            length = int(self.headers.get("Content-Length", ""))
        except ValueError:
            return self._send_json(411, {"error": "Content-Length required"})
        if url.path == "/check":
            return self._check(length)
        if url.path == "/saved":
            return self._saved(length)
        return self._upload(qs, length)

    def _check(self, length: int) -> None:
        """Phone sends [{name, size}, ...]; we answer which ones are already in the folder."""
        if length > MAX_CHECK_BODY:
            return self._send_json(413, {"error": "too many files in one check"})
        try:
            files = json.loads(self.rfile.read(length))["files"]
            have = [i for i, f in enumerate(files)
                    if self.server.app.already_have(safe_filename(str(f["name"])), int(f["size"]))]
        except (ValueError, KeyError, TypeError):
            return self._send_json(400, {"error": "bad check request"})
        if have:
            self.server.app.emit("skipped", count=len(have))
        self._send_json(200, {"have": have})

    def _saved(self, length: int) -> None:
        """The phone saved shared files (to Photos, via the share sheet): let the PC show it."""
        if length > 64 * 1024:
            return self._send_json(413, {"error": "too big"})
        try:
            ids = [str(i) for i in json.loads(self.rfile.read(length))["ids"]]
        except (ValueError, KeyError, TypeError):
            return self._send_json(400, {"error": "bad request"})
        app = self.server.app
        for item_id in ids:
            item = app.outbox.get(item_id)
            if item:
                app.emit("sent", name=item["name"], size=item["size"])
        self._send_json(200, {"ok": True})

    def _upload(self, qs: dict, remaining: int) -> None:
        app = self.server.app
        name = safe_filename(qs.get("name", [""])[0])
        try:
            mtime = int(qs.get("mtime", ["0"])[0]) / 1000
        except ValueError:
            mtime = 0

        folder = app.folder
        upload_id = next(app.ids)
        total = remaining
        try:
            os.makedirs(folder, exist_ok=True)
            free = shutil.disk_usage(folder).free
        except OSError as exc:
            app.emit("error", id=upload_id, name=name, message=str(exc))
            return self._send_json(500, {"error": str(exc)})
        if free < total + FREE_SPACE_MARGIN:
            msg = f"Not enough space on the PC ({free // 1048576:,} MB free)"
            app.emit("error", id=upload_id, name=name, message=msg)
            self.close_connection = True
            return self._send_json(507, {"error": msg})

        tmp = os.path.join(folder, f".{secrets.token_hex(6)}.shuttle-part")
        app.emit("receiving", id=upload_id, name=name, size=total)
        digest = hashlib.sha256()
        received = 0
        last_report = time.monotonic()
        try:
            with open(tmp, "wb") as f:
                while remaining > 0:
                    chunk = self.rfile.read(min(CHUNK, remaining))
                    if not chunk:
                        break
                    f.write(chunk)
                    digest.update(chunk)
                    remaining -= len(chunk)
                    received += len(chunk)
                    now = time.monotonic()
                    if now - last_report >= 0.25:
                        last_report = now
                        app.emit("progress", id=upload_id, received=received)
            if remaining:
                raise ConnectionError("upload was interrupted")
            path, duplicate = app.commit(tmp, name, received, digest.hexdigest(), mtime)
        except Exception as exc:  # noqa: BLE001 - report anything back to the phone and the GUI
            try:
                os.remove(tmp)
            except OSError:
                pass
            app.emit("error", id=upload_id, name=name, message=str(exc))
            try:
                self._send_json(500, {"error": str(exc)})
            except OSError:
                pass
            return

        kind = "duplicate" if duplicate else "saved"
        app.emit(kind, id=upload_id, name=os.path.basename(path), path=path, size=received)
        self._send_json(200, {"status": kind, "name": os.path.basename(path)})


class ShuttleServer:
    """Owns the HTTP server, the destination folder and the per-session access key."""

    def __init__(self, folder: str, on_event: Callable[[dict], None]):
        self.folder = folder
        self.on_event = on_event
        self.token = secrets.token_urlsafe(9)  # new key every launch; old QR codes stop working
        self._lock = threading.Lock()
        self._hashes: dict[tuple, str] = {}
        self.ids = itertools.count(1)
        self.outbox: dict[str, dict] = {}   # files the PC is sharing with the phone, by random id
        self._httpd: _HTTPServer | None = None

    def start(self, preferred_port: int = 8765, ssl_context: ssl.SSLContext | None = None) -> int:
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
        self._httpd.ssl_context = ssl_context
        threading.Thread(target=self._httpd.serve_forever, name="shuttle-http", daemon=True).start()
        return self.port

    @property
    def secure(self) -> bool:
        return bool(self._httpd and self._httpd.ssl_context)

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

    # ---- PC -> phone ----------------------------------------------------------------------
    def share(self, paths) -> int:
        """Offer files to the phone. Returns how many were newly added."""
        added = 0
        with self._lock:
            already = {item["path"] for item in self.outbox.values()}
            for path in paths:
                path = os.path.abspath(path)
                if path in already or not os.path.isfile(path):
                    continue
                name = os.path.basename(path)
                self.outbox[secrets.token_urlsafe(8)] = {
                    "path": path, "name": name, "size": os.path.getsize(path), "added": time.time(),
                    "type": mimetypes.guess_type(name)[0] or "application/octet-stream",
                }
                already.add(path)
                added += 1
        return added

    def clear_outbox(self) -> None:
        with self._lock:
            self.outbox.clear()

    def outbox_list(self) -> list[dict]:
        with self._lock:
            items = list(self.outbox.items())
        return [{"id": i, "name": it["name"], "size": it["size"], "type": it["type"]} for i, it in items]

    def _variants(self, folder: str, name: str):
        """Existing files that could be this photo: name, name (1), name (2), ..."""
        stem, ext = os.path.splitext(name)
        n = 0
        while True:
            path = os.path.join(folder, name if n == 0 else f"{stem} ({n}){ext}")
            if not os.path.exists(path):
                return
            yield path
            n += 1

    def already_have(self, name: str, size: int) -> bool:
        """Quick pre-upload check: a file with this name (or a numbered copy) and exactly this size exists."""
        try:
            return any(os.path.getsize(p) == size for p in self._variants(self.folder, name))
        except OSError:
            return False

    def _hash(self, path: str) -> str:
        st = os.stat(path)
        key = (path, st.st_size, st.st_mtime_ns)
        with self._lock:
            cached = self._hashes.get(key)
        if cached:
            return cached
        digest = _sha256_of(path)
        with self._lock:
            self._hashes[key] = digest
        return digest

    def commit(self, tmp: str, name: str, size: int, digest: str, mtime: float) -> tuple[str, bool]:
        """Move a finished upload into place. Returns (path, was_duplicate)."""
        folder = os.path.dirname(tmp)
        # Same name, same bytes? Then we already have this photo: don't make a copy.
        # Hashing happens outside the lock so a big video doesn't hold up other uploads.
        for existing in self._variants(folder, name):
            try:
                if os.path.getsize(existing) == size and self._hash(existing) == digest:
                    os.remove(tmp)
                    return existing, True
            except OSError:
                continue
        stem, ext = os.path.splitext(name)
        with self._lock:
            n = 0
            while True:
                candidate = os.path.join(folder, name if n == 0 else f"{stem} ({n}){ext}")
                if not os.path.exists(candidate):
                    break
                n += 1
            os.replace(tmp, candidate)
        if 0 < mtime < time.time() + 86400:
            try:
                os.utime(candidate, (mtime, mtime))
            except OSError:
                pass
        return candidate, False
