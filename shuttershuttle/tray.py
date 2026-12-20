"""The tray (notification area) icon: keeps ShutterShuttle running in the background and shows notifications.
Menu clicks arrive on the tray's own thread, so they are handed to the app as events, never touching Tk directly."""

from __future__ import annotations

import os
import sys
import threading


class Tray:
    def __init__(self, icon_path: str, on_action):
        self.on_action = on_action
        self.icon = None
        self.icon_path = icon_path

    def start(self) -> bool:
        if sys.platform == "darwin":   # macOS wants the tray on the main thread, which Tk owns; skip it there
            return False
        try:
            import pystray
            from PIL import Image
        except Exception:  # noqa: BLE001 - no tray support here (e.g. some Linux desktops)
            return False
        act = lambda name: (lambda *_: self.on_action(name))  # noqa: E731
        menu = pystray.Menu(
            pystray.MenuItem("Open ShutterShuttle", act("show"), default=True),
            pystray.MenuItem("Send files to phone…", act("send_files")),
            pystray.MenuItem("Send clipboard text to phone", act("send_clipboard")),
            pystray.MenuItem("Open photos folder", act("open_folder")),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Settings", act("settings")),
            pystray.MenuItem("Check for updates", act("check_updates")),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Quit", act("quit")),
        )
        try:
            image = Image.open(self.icon_path)
            self.icon = pystray.Icon("ShutterShuttle", image, "ShutterShuttle", menu)
            threading.Thread(target=self.icon.run, name="tray", daemon=True).start()
            return True
        except Exception:  # noqa: BLE001
            self.icon = None
            return False

    def notify(self, title: str, message: str) -> None:
        if self.icon is None:
            return
        try:
            self.icon.notify(message[:250], title[:60])
        except Exception:  # noqa: BLE001 - notifications are a nicety
            pass

    def stop(self) -> None:
        if self.icon is not None:
            try:
                self.icon.stop()
            except Exception:  # noqa: BLE001
                pass


def logo_path(assets: str) -> str:
    return os.path.join(assets, "logo-256.png")
