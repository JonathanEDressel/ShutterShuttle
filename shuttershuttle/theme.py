"""Light and dark colour palettes.

Each window module defines its colours as module-level names (BG, CARD, INK, ...) and calls
`theme.register(globals())`. Switching the theme rewrites those names in every registered module, and the
window redraws itself with the new values.
"""

from __future__ import annotations

from . import winextras

LIGHT = {
    "BG": "#FFF8EE", "CARD": "#FFFFFF", "CREAM": "#FBEEDA", "CREAM_HOVER": "#F5E0C0",
    "INK": "#1F2937", "MUTED": "#8A8F98", "ACCENT": "#F59E0B", "ACCENT_DARK": "#D97706", "DEEP": "#EA580C",
    "OK": "#16A34A", "BAD": "#DC2626", "PINK": "#EC4899", "LINK": "#2563EB",
    "ON_ACCENT": "#1C1917",      # text on amber buttons (amber stays amber in both themes)
    "PAPER": "#FFFFFF",          # the little photos that fly around
    "QR_INK": "#1F2937", "QR_BG": "#FFFFFF",   # the QR code stays dark-on-white so every camera reads it
    "CARD_EDGE": "#F8DDB0", "CARD_SHADOW": "#F3E3C8", "SOFT_EDGE": "#F0E2CC", "PATH": "#EBCB98",
    "TILE_EDGE": "#EAD7B8", "MENU_SHADOW": "#EEDCC0", "SUPPORT_EDGE": "#F9D3E5",
    "PILL_BG": "#FDE7F1", "PILL_BG2": "#FBCFE3",
    "OFF": "#D9D2C5", "OFF_DISABLED": "#EEE8DE", "CHIP_BG": "#EFE6D8", "OK_SOFT": "#DCFCE7", "TRACK": "#F3E3C8",
    "DLG_SHADOW": "#E8D3B0", "FIELD": "#FFFFFF", "SELECT": "#FDE68A", "ROW_ALT": "#FFFCF7",
}

DARK = {
    "BG": "#17130F", "CARD": "#231D17", "CREAM": "#2D251E", "CREAM_HOVER": "#3B3128",
    "INK": "#F3ECE2", "MUTED": "#A39A8E", "ACCENT": "#F59E0B", "ACCENT_DARK": "#D97706", "DEEP": "#FB923C",
    "OK": "#22C55E", "BAD": "#F87171", "PINK": "#F472B6", "LINK": "#60A5FA",
    "ON_ACCENT": "#1C1917",
    "PAPER": "#F5EFE6",
    "QR_INK": "#1F2937", "QR_BG": "#FFFFFF",
    "CARD_EDGE": "#3A3027", "CARD_SHADOW": "#0E0B08", "SOFT_EDGE": "#342B23", "PATH": "#5E4B33",
    "TILE_EDGE": "#3A3027", "MENU_SHADOW": "#0B0907", "SUPPORT_EDGE": "#5B2A44",
    "PILL_BG": "#3B1F2E", "PILL_BG2": "#552A42",
    "OFF": "#4A4038", "OFF_DISABLED": "#2E2722", "CHIP_BG": "#322A22", "OK_SOFT": "#14361F", "TRACK": "#3A3027",
    "DLG_SHADOW": "#0B0907", "FIELD": "#2D251E", "SELECT": "#4A3A1E", "ROW_ALT": "#272019",
}

dark = False
_modules: list[dict] = []


def palette() -> dict:
    return DARK if dark else LIGHT


def register(namespace: dict) -> None:
    """Give a module the current colours now, and new ones whenever the theme changes."""
    _modules.append(namespace)
    namespace.update(palette())


def resolve(choice: str) -> bool:
    """'dark' / 'light' / 'auto' (follow the OS) -> should we be dark?"""
    if choice == "dark":
        return True
    if choice == "light":
        return False
    return winextras.system_dark_mode()


def set_dark(value: bool) -> bool:
    """Switch palettes. Returns True if anything changed."""
    global dark
    if value == dark:
        return False
    dark = value
    for ns in _modules:
        ns.update(palette())
    return True
