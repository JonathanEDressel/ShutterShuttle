"""Tiny local web server: receives photos uploaded from a phone's browser, and hands the phone files the PC shares."""

from __future__ import annotations

import hashlib
import hmac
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
from urllib.parse import parse_qs, quote, unquote, urlparse

from . import __version__, config, i18n, media
from .phone_page import PHONE_PAGE

CHUNK = 1024 * 1024
FREE_SPACE_MARGIN = 200 * 1024 * 1024   # keep some room on the disk
MAX_CHECK_BODY = 4 * 1024 * 1024
MAX_TEXT = 100_000
_ASSETS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")
_PUBLIC_IMAGES = {"/logo.png": "logo-256.png", "/apple-touch-icon.png": "apple-touch-icon.png",
                  "/logo-192.png": "logo-192.png", "/logo-512.png": "logo-512.png"}
# Lets Android's "Add to Home screen" install the page as an app with our icon. No start_url, so the
# installed app opens the exact address it was added from (including the phone's key).
_MANIFEST = json.dumps({
    "name": "ShutterShuttle", "short_name": "ShutterShuttle", "display": "standalone",
    "background_color": "#FFF8EE", "theme_color": "#F59E0B",
    "icons": [{"src": "/logo-192.png", "sizes": "192x192", "type": "image/png"},
              {"src": "/logo-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any"}],
}).encode()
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
        try:   # speed: a bigger receive window for uploads, and no Nagle delay on small replies
            request.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4 * 1024 * 1024)
            request.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        except OSError:
            pass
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
    protocol_version = "HTTP/1.1"   # keep-alive: the phone reuses connections (no new TLS handshake per photo)
    timeout = 120  # drop connections that stall (e.g. the phone went to sleep)

    def log_message(self, format, *args):  # keep the console quiet
        pass

    # ---- helpers -------------------------------------------------------------------------
    def _send(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        if self.command == "POST" and status >= 400:
            # We may not have read the request body, so this connection can't be reused.
            self.close_connection = True
            self.send_header("Connection", "close")
        self.end_headers()
        if self.command != "HEAD":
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
            lang = i18n.phone_language(self.headers.get("Accept-Language", ""))
            if not self._authorized(qs):
                title, line = (("Este enlace ya no sirve", "Vuelve a escanear el código QR de ShutterShuttle en tu PC.")
                               if lang == "es" else
                               ("This link has expired", "Scan the QR code in ShutterShuttle on your computer again."))
                body = (
                    "<!doctype html><meta name=viewport content='width=device-width,initial-scale=1'>"
                    "<meta name=color-scheme content='light dark'>"
                    f"<body style='font-family:system-ui;padding:32px;text-align:center'><h2>{title}</h2><p>{line}</p>"
                )
                return self._send(403, body.encode(), "text/html; charset=utf-8")
            page = (i18n.phone_page(PHONE_PAGE, lang)
                    .replace("{{PC_NAME}}", html.escape(socket.gethostname()))
                    .replace("{{TLS}}", "1" if self.server.ssl_context else "0"))
            return self._send(200, page.encode(), "text/html; charset=utf-8")
        if url.path == "/show":   # a second copy of the app asking this one to show its window (this PC only)
            if self.client_address[0] != "127.0.0.1" or not self._authorized(qs):
                return self._send(403, b"No", "text/plain")
            self.server.app.emit("ui", action="show")
            return self._send(200, b"ok", "text/plain")
        if url.path == "/outbox":
            if not self._authorized(qs):
                return self._send_json(403, {"error": "Expired link. Scan the QR code again."})
            return self._send_json(200, {"items": self.server.app.outbox_list()})
        if url.path.startswith("/get/"):
            if not self._authorized(qs):
                return self._send(403, b"Expired link", "text/plain")
            return self._serve_outgoing(url.path[5:], download=qs.get("dl") == ["1"], qs=qs)
        if url.path.startswith("/sc/"):
            sc = self._shortcut(url.path)
            if sc is None:
                return self._send(403, b"Expired link", "text/plain")
            _qs, dev, action = sc
            if action == "since":
                return self._send(200, self.server.app.shortcut_since(dev).encode(), "text/plain")
            return self._send(404, b"Not found", "text/plain")
        if url.path == "/hello":
            return self._hello(qs)
        if url.path == "/manifest.webmanifest":
            return self._send(200, _MANIFEST, "application/manifest+json")
        if url.path in _PUBLIC_IMAGES:
            with open(os.path.join(_ASSETS, _PUBLIC_IMAGES[url.path]), "rb") as f:
                return self._send(200, f.read(), "image/png")
        self._send(404, b"Not found", "text/plain")

    def _hello(self, qs: dict) -> None:
        """For the phone app: who is this PC? Answers a challenge with an HMAC of the access key, so the app can
        check it's talking to the PC it was paired with before it sends the key (which it never has to announce)."""
        app = self.server.app
        nonce = qs.get("nonce", [""])[0][:128]
        proof = hmac.new(app.token.encode(), b"shuttershuttle-hello:" + nonce.encode(), hashlib.sha256).hexdigest() \
            if len(nonce) >= 16 else ""
        self._send_json(200, {"app": "ShutterShuttle", "api": 1, "id": app.settings.get("pc_id", ""),
                              "name": socket.gethostname(), "version": __version__, "proof": proof})

    def _serve_outgoing(self, item_id: str, download: bool, qs: dict | None = None) -> None:
        """Stream a file the PC shared. Supports Range requests (Safari needs them for videos)."""
        app = self.server.app
        item = app.outbox.get(item_id)
        if not item or item["kind"] != "file":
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
            phone = app.phone_name(qs) if qs and qs.get("dev") else ""
            app.emit("sent", name=item["name"], size=size, path=item["path"], phone=phone)

    def do_HEAD(self):
        self.do_GET()

    def do_POST(self):
        url = urlparse(self.path)
        qs = parse_qs(url.query)
        if url.path.startswith("/sc/"):                       # a photo from the iPhone Shortcut
            sc = self._shortcut(url.path)
            if sc is None:
                return self._send_json(403, {"error": "Expired link. Copy the Shortcut link again."})
            sc_qs, dev, action = sc
            if action != "up":
                return self._send(404, b"Not found", "text/plain")
            try:
                length = int(self.headers.get("Content-Length", ""))
            except ValueError:
                return self._send_json(411, {"error": "Content-Length required"})
            taken = qs.get("taken", [""])[0][:19]
            sc_qs["name"] = qs.get("name", ["photo"])
            mtime = media.parse_taken(taken)
            sc_qs["mtime"] = [str(int(mtime * 1000))] if mtime else ["0"]
            kind = self._upload(sc_qs, length, sniff=True)
            if kind and taken:
                self.server.app.shortcut_mark(dev, taken)
            return None
        if url.path not in ("/upload", "/check", "/saved", "/text"):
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
            return self._saved(qs, length)
        if url.path == "/text":
            return self._text(qs, length)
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

    def _saved(self, qs: dict, length: int) -> None:
        """The phone saved shared files (to Photos, via the share sheet): let the PC show it."""
        if length > 64 * 1024:
            return self._send_json(413, {"error": "too big"})
        try:
            ids = [str(i) for i in json.loads(self.rfile.read(length))["ids"]]
        except (ValueError, KeyError, TypeError):
            return self._send_json(400, {"error": "bad request"})
        app = self.server.app
        phone = app.phone_name(qs) if qs.get("dev") else ""
        for item_id in ids:
            item = app.outbox.get(item_id)
            if item:
                app.emit("sent", name=item["name"], size=item["size"], path=item.get("path", ""), phone=phone)
        self._send_json(200, {"ok": True})

    def _text(self, qs: dict, length: int) -> None:
        """Text or a link typed/pasted on the phone."""
        if length > MAX_TEXT * 4:
            return self._send_json(413, {"error": "That's a lot of text. Try a shorter piece."})
        try:
            text = str(json.loads(self.rfile.read(length))["text"])[:MAX_TEXT]
        except (ValueError, KeyError, TypeError):
            return self._send_json(400, {"error": "bad request"})
        if text.strip():
            self.server.app.emit("text", text=text, phone=self.server.app.phone_name(qs))
        self._send_json(200, {"ok": True})

    def _shortcut(self, path: str):
        """/sc/<key>/<phone id>/<phone name>/<action> -> (query-like dict, phone id, action), or None if the key is wrong."""
        parts = path.split("/")
        if len(parts) != 6:
            return None
        _empty, _sc, key, dev, name, action = parts
        qs = {"k": [unquote(key)], "dev": [unquote(dev)[:40]], "devname": [unquote(name) or "iPhone"]}
        if not self._authorized(qs):
            return None
        return qs, qs["dev"][0], action

    def _upload(self, qs: dict, remaining: int, sniff: bool = False) -> str | None:
        """Receive one file. Returns "saved" or "duplicate", or None if it failed."""
        app = self.server.app
        name = safe_filename(qs.get("name", [""])[0])
        phone = app.phone_name(qs)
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
        app.emit("receiving", id=upload_id, name=name, size=total, phone=phone)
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
            if sniff:      # the Shortcut doesn't always know the real type: trust the bytes
                real = media.sniff_ext(tmp)
                stem, ext = os.path.splitext(name)
                if real and ext.lower() not in (real, ".jpeg" if real == ".jpg" else real, ".heif" if real == ".heic" else real):
                    name = (stem if ext.lower() in media.KNOWN_EXTS or not ext else name) + real.upper()
            path, duplicate = app.commit(tmp, name, received, digest.hexdigest(), mtime, phone)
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
            return None

        kind = "duplicate" if duplicate else "saved"
        app.emit(kind, id=upload_id, name=os.path.basename(path), path=path, size=received, phone=phone)
        self._send_json(200, {"status": kind, "name": os.path.basename(path)})
        return kind


class ShuttleServer:
    """Owns the HTTP server, the destination folder, the access key and where arrivals are filed."""

    def __init__(self, folder: str, on_event: Callable[[dict], None], token: str = "",
                 settings: dict | None = None, ledger_path: str | None = None):
        self.folder = folder
        self.on_event = on_event
        self.token = token or self.new_token()
        self.settings = settings if settings is not None else {}   # read live: sort_by_date, heic_to_jpg, ...
        self.phones: dict[str, str] = {}                            # phone id -> name
        self._lock = threading.Lock()
        self._ledger_path = ledger_path if ledger_path is not None else config.LEDGER_PATH
        self._by_name: dict[tuple, str] = {}   # (folder, original name, size) -> saved path
        self._by_hash: dict[tuple, str] = {}   # (folder, sha256) -> saved path
        self._load_ledger()
        self._hashes: dict[tuple, str] = {}
        self.ids = itertools.count(1)
        self.outbox: dict[str, dict] = {}   # files the PC is sharing with the phone, by random id
        self._httpd: _HTTPServer | None = None

    def clean_leftovers(self) -> int:
        """Removes half-received files left behind when the app was closed (or the PC shut down) mid-transfer.
        Only run before the server starts, when nothing can be uploading."""
        removed = 0
        try:
            for entry in os.scandir(self.folder):
                if entry.is_file() and entry.name.startswith(".") and entry.name.endswith(".shuttle-part"):
                    try:
                        os.remove(entry.path)
                        removed += 1
                    except OSError:
                        pass
        except OSError:
            pass
        return removed

    def start(self, preferred_port: int = 8765, ssl_context: ssl.SSLContext | None = None) -> int:
        self.clean_leftovers()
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

    # ---- access key and phones -------------------------------------------------------------
    @staticmethod
    def new_token() -> str:
        return secrets.token_urlsafe(12)

    def phone_name(self, qs: dict) -> str:
        """Each phone page sends a random id and a name; remember them so arrivals can say who sent them."""
        pid = qs.get("dev", [""])[0][:40]
        name = " ".join(qs.get("devname", [""])[0].split())[:40] or "Phone"
        if pid:
            with self._lock:
                is_new = pid not in self.phones
                changed = self.phones.get(pid) != name
                self.phones[pid] = name
            if is_new or changed:
                self.emit("phone", id=pid, name=name, new=is_new)
        return name

    # ---- the iPhone Shortcut: remember how far each phone has got ------------------------
    def _shortcut_state(self) -> dict:
        try:
            with open(config.SHORTCUT_PATH, encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            return {}

    def shortcut_since(self, dev: str) -> str:
        """The Shortcut asks for photos taken after this. One second early, so photos taken in the same second as
        the last one aren't missed (a repeat is recognised and skipped)."""
        with self._lock:
            last = self._shortcut_state().get(dev, "")
        t = media.parse_taken(last)
        if not t:
            return "2000-01-01T00:00:00"
        return time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(t - 1))

    def shortcut_mark(self, dev: str, taken: str) -> None:
        with self._lock:
            state = self._shortcut_state()
            if taken > state.get(dev, ""):          # "yyyy-MM-ddTHH:mm:ss" sorts by time
                state[dev] = taken
                try:
                    tmp = config.SHORTCUT_PATH + ".tmp"
                    with open(tmp, "w", encoding="utf-8") as f:
                        json.dump(state, f)
                    os.replace(tmp, config.SHORTCUT_PATH)
                except OSError:
                    pass

    # ---- USB import: file a photo copied off a phone like any upload ----------------------
    def ingest(self, src: str, name: str, mtime: float, phone: str) -> tuple[str, bool]:
        """src is a finished copy in the staging folder (same drive as the photos folder)."""
        name = safe_filename(name)
        upload_id = next(self.ids)
        size = os.path.getsize(src)
        self.emit("receiving", id=upload_id, name=name, size=size, phone=phone)
        try:
            path, duplicate = self.commit(src, name, size, _sha256_of(src), mtime, phone)
        except Exception as exc:
            self.emit("error", id=upload_id, name=name, message=str(exc))
            raise
        self.emit("duplicate" if duplicate else "saved", id=upload_id, name=os.path.basename(path), path=path,
                  size=size, phone=phone)
        return path, duplicate

    # ---- PC -> phone ----------------------------------------------------------------------
    def share(self, paths) -> int:
        """Offer files to the phone. Returns how many were newly added."""
        added = 0
        with self._lock:
            already = {item.get("path") for item in self.outbox.values()}
            for path in paths:
                path = os.path.abspath(path)
                if path in already or not os.path.isfile(path):
                    continue
                name = os.path.basename(path)
                self.outbox[secrets.token_urlsafe(8)] = {
                    "kind": "file", "path": path, "name": name, "size": os.path.getsize(path), "added": time.time(),
                    "type": mimetypes.guess_type(name)[0] or "application/octet-stream",
                }
                already.add(path)
                added += 1
        return added

    def share_text(self, text: str) -> bool:
        text = text.strip()[:MAX_TEXT]
        if not text:
            return False
        with self._lock:
            if any(it.get("text") == text for it in self.outbox.values()):
                return False
            self.outbox[secrets.token_urlsafe(8)] = {"kind": "text", "text": text, "name": "", "size": len(text),
                                                     "type": "text/plain", "added": time.time()}
        return True

    def clear_outbox(self) -> None:
        with self._lock:
            self.outbox.clear()

    def outbox_list(self) -> list[dict]:
        with self._lock:
            items = list(self.outbox.items())
        return [{"id": i, "kind": it["kind"], "name": it["name"], "size": it["size"], "type": it["type"],
                 **({"text": it["text"]} if it["kind"] == "text" else {})} for i, it in items]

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

    # ---- what has arrived before (so re-sends are skipped even after renaming, sorting or converting) ----
    def _root(self) -> str:
        return os.path.normcase(os.path.abspath(self.folder))

    def _load_ledger(self) -> None:
        try:
            with open(self._ledger_path, encoding="utf-8") as f:
                for line in f:
                    try:
                        e = json.loads(line)
                        self._by_name[(e["root"], e["name"].lower(), e["size"])] = e["path"]
                        self._by_hash[(e["root"], e["sha"])] = e["path"]
                    except (ValueError, KeyError):
                        continue
        except OSError:
            pass

    def _remember(self, name: str, size: int, sha: str, path: str) -> None:
        root = self._root()
        with self._lock:
            self._by_name[(root, name.lower(), size)] = path
            self._by_hash[(root, sha)] = path
            try:
                os.makedirs(os.path.dirname(self._ledger_path), exist_ok=True)
                with open(self._ledger_path, "a", encoding="utf-8") as f:
                    f.write(json.dumps({"root": root, "name": name, "size": size, "sha": sha, "path": path}) + "\n")
            except OSError:
                pass

    def already_have(self, name: str, size: int) -> bool:
        """Quick pre-upload check by name and size: in our records, or sitting in the folder itself."""
        known = self._by_name.get((self._root(), name.lower(), size))
        if known and os.path.exists(known):
            return True
        try:
            return any(os.path.getsize(p) == size for p in self._variants(self.folder, name))
        except OSError:
            return False

    def target_folder(self, tmp: str, name: str, mtime: float, phone: str) -> str:
        folder = self.folder
        if self.settings.get("folder_per_phone") and phone:
            folder = os.path.join(folder, safe_filename(phone))
        if self.settings.get("sort_by_date"):
            when = media.taken_date(tmp, mtime, name=name)
            folder = os.path.join(folder, f"{when:%Y}", f"{when:%m}")
        return folder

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

    def commit(self, tmp: str, name: str, size: int, digest: str, mtime: float,
               phone: str = "") -> tuple[str, bool]:
        """File a finished upload. Returns (path, was_duplicate)."""
        known = self._by_hash.get((self._root(), digest))
        if known and os.path.exists(known):
            os.remove(tmp)
            return known, True
        folder = self.target_folder(tmp, name, mtime, phone)
        os.makedirs(folder, exist_ok=True)
        # Same name, same bytes? Then we already have this photo: don't make a copy.
        # Hashing happens outside the lock so a big video doesn't hold up other uploads.
        for existing in self._variants(folder, name):
            try:
                if os.path.getsize(existing) == size and self._hash(existing) == digest:
                    os.remove(tmp)
                    self._remember(name, size, digest, existing)
                    return existing, True
            except OSError:
                continue
        stem, ext = os.path.splitext(name)
        source = tmp
        if self.settings.get("heic_to_jpg") and ext.lower() in media.HEIC_EXTS and media.HAVE_PIL:
            converted = tmp + ".jpg"
            try:
                media.heic_to_jpg(tmp, converted)
                os.remove(tmp)
                source, ext = converted, ".jpg"
            except Exception:  # noqa: BLE001 - keep the original HEIC if it can't be converted
                try:
                    os.remove(converted)
                except OSError:
                    pass
        final_name = stem + ext
        with self._lock:
            n = 0
            while True:
                candidate = os.path.join(folder, final_name if n == 0 else f"{stem} ({n}){ext}")
                if not os.path.exists(candidate):
                    break
                n += 1
            os.replace(source, candidate)
        if 0 < mtime < time.time() + 86400:
            try:
                os.utime(candidate, (mtime, mtime))
            except OSError:
                pass
        self._remember(name, size, digest, candidate)
        return candidate, False
