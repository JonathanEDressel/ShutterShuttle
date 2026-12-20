"""Remembers the user's folder and settings between launches."""

from __future__ import annotations

import json
import os
import sys

APP_NAME = "ShutterShuttle"


def _config_dir() -> str:
    if sys.platform == "win32":
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
    elif sys.platform == "darwin":
        base = os.path.expanduser("~/Library/Application Support")
    else:
        base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    return os.path.join(base, APP_NAME)


CONFIG_PATH = os.path.join(_config_dir(), "config.json")
LOG_PATH = os.path.join(_config_dir(), "shuttershuttle.log")
LEDGER_PATH = os.path.join(_config_dir(), "received.jsonl")   # what arrived, so re-sends are skipped
HISTORY_PATH = os.path.join(_config_dir(), "history.jsonl")
SHORTCUT_PATH = os.path.join(_config_dir(), "shortcut_sync.json")   # how far each iPhone's Shortcut has got
SHORTCUT_PATH = os.path.join(_config_dir(), "shortcut_sync.json")   # how far each iPhone's Shortcut has got   # everything that came and went, for the History window


def default_folder() -> str:
    return os.path.join(os.path.expanduser("~"), "Pictures", APP_NAME)


def load() -> dict:
    cfg = {
        "folder": default_folder(),
        "port": 8765,
        "token": "",                 # remembered phone link (made on first run; "New link" replaces it)
        "sort_by_date": False,       # put arrivals in YEAR/MONTH folders
        "heic_to_jpg": False,        # convert iPhone HEIC photos to JPG as they land
        "folder_per_phone": False,   # a subfolder for each phone
        "close_to_tray": True,       # the X button hides to the tray instead of quitting
        "theme": "auto",             # auto (follow Windows) / light / dark
        "language": "auto",          # auto (follow Windows) / en / es
    }
    try:
        with open(CONFIG_PATH, encoding="utf-8") as f:
            cfg.update(json.load(f))
    except (OSError, ValueError):
        pass
    return cfg


def save(cfg: dict) -> None:
    os.makedirs(os.path.dirname(CONFIG_PATH), exist_ok=True)
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)
