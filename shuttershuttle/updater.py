"""Checks GitHub for a newer release and, if the user agrees, swaps in the new .exe and restarts.

Only the public "latest release" API is contacted; nothing about the user or their photos is sent.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import urllib.request

from . import __version__

REPO = "JonathanEDressel/ShutterShuttle"
# The override exists so the update flow can be tested against a local server.
LATEST_API = os.environ.get("SHUTTERSHUTTLE_UPDATE_URL") or f"https://api.github.com/repos/{REPO}/releases/latest"
RELEASES_PAGE = f"https://github.com/{REPO}/releases/latest"
ASSET_NAME = "ShutterShuttle.exe"


def _version_tuple(text: str) -> tuple[int, ...]:
    return tuple(int(n) for n in re.findall(r"\d+", text)[:3])


def _request(url: str) -> urllib.request.Request:
    return urllib.request.Request(url, headers={"User-Agent": f"ShutterShuttle/{__version__}",
                                                "Accept": "application/vnd.github+json"})


def can_self_update() -> bool:
    """Only the packaged Windows .exe replaces itself; running from source just opens the release page."""
    return bool(getattr(sys, "frozen", False)) and sys.platform == "win32"


def check() -> dict | None:
    """Return details of a newer release, or None if this is the newest (or GitHub can't be reached)."""
    with urllib.request.urlopen(_request(LATEST_API), timeout=10) as r:
        data = json.load(r)
    if data.get("draft") or data.get("prerelease"):
        return None
    latest = data.get("tag_name", "")
    if not latest or _version_tuple(latest) <= _version_tuple(__version__):
        return None
    asset = next((a for a in data.get("assets", []) if a.get("name") == ASSET_NAME), None)
    notes = (data.get("body") or "").strip()
    return {
        "version": latest.lstrip("vV"),
        "notes": notes,
        "page": data.get("html_url") or RELEASES_PAGE,
        "asset_url": asset and asset.get("browser_download_url"),
        "asset_size": asset and asset.get("size"),
    }


def cleanup_after_update() -> None:
    """Delete the previous .exe that an update left behind (it couldn't be deleted while it was running)."""
    if can_self_update():
        try:
            os.remove(sys.executable + ".old")
        except OSError:
            pass


def download(info: dict, progress) -> str:
    """Download the new .exe next to the current one. Returns its path."""
    exe = sys.executable
    target = exe + ".download"
    expected = int(info.get("asset_size") or 0)
    got = 0
    try:
        with urllib.request.urlopen(_request(info["asset_url"]), timeout=30) as r, open(target, "wb") as f:
            total = expected or int(r.headers.get("Content-Length") or 0)
            while True:
                chunk = r.read(256 * 1024)
                if not chunk:
                    break
                f.write(chunk)
                got += len(chunk)
                progress(got, total)
        with open(target, "rb") as f:
            if f.read(2) != b"MZ":
                raise OSError("the download isn't a Windows program")
        if expected and got != expected:
            raise OSError("the download was incomplete")
    except BaseException:
        try:
            os.remove(target)
        except OSError:
            pass
        raise
    return target


def install_and_restart(new_exe: str) -> None:
    """Swap the files and start the new version. A running .exe can be renamed but not overwritten."""
    exe = sys.executable
    old = exe + ".old"
    try:
        os.remove(old)
    except OSError:
        pass
    os.replace(exe, old)
    try:
        os.replace(new_exe, exe)
    except OSError:
        os.replace(old, exe)   # put things back the way they were
        raise
    # Tell PyInstaller the new copy is an independent program, so it unpacks itself fresh.
    env = dict(os.environ, PYINSTALLER_RESET_ENVIRONMENT="1")
    subprocess.Popen([exe], env=env, close_fds=True, creationflags=0x00000008)  # DETACHED_PROCESS
