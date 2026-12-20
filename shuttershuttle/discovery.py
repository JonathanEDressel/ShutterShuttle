"""Let the ShutterShuttle phone app find this PC on the local network (Bonjour / mDNS), even after its address changes.

Only this PC's id, name, port and app version are announced. The access key is never announced: the app proves it's
talking to the right PC with /hello first (see server.py), and only then sends the key it got from the QR code.
"""

from __future__ import annotations

import socket
import threading
import traceback

SERVICE = "_shuttershuttle._tcp.local."


class Announcer:
    def __init__(self, log=lambda msg: None):
        self.log = log
        self._zc = None
        self._info = None
        self._lock = threading.Lock()

    def start(self, port: int, pc_id: str, addresses: list[str], version: str) -> None:
        """Runs in the background so a slow network never holds up the window."""
        threading.Thread(target=self._start, args=(port, pc_id, addresses, version), daemon=True,
                         name="mdns").start()

    def _start(self, port, pc_id, addresses, version) -> None:
        try:
            from zeroconf import IPVersion, ServiceInfo, Zeroconf
            host = socket.gethostname()
            label = "".join(ch for ch in host if ch.isalnum() or ch in "-")[:40] or "PC"
            info = ServiceInfo(
                SERVICE, f"{label}-{pc_id[:6]}.{SERVICE}",
                port=port,
                parsed_addresses=[a for a in addresses if a != "127.0.0.1"],
                properties={"id": pc_id, "name": host[:60], "v": version},
                server=f"{label}-{pc_id[:6]}.local.",
            )
            zc = Zeroconf(ip_version=IPVersion.V4Only)
            zc.register_service(info, allow_name_change=True)
            with self._lock:
                self._zc, self._info = zc, info
        except Exception:  # noqa: BLE001 - discovery is a convenience; the QR code always works
            self.log("Network discovery unavailable:\n" + traceback.format_exc())

    def stop(self) -> None:
        with self._lock:
            zc, info, self._zc, self._info = self._zc, self._info, None, None
        if zc:
            try:
                if info:
                    zc.unregister_service(info)
                zc.close()
            except Exception:  # noqa: BLE001
                pass
