"""Windows-only extras: dropping files onto the window, starting with Windows, and noticing a locked screen.
Everything here is a harmless no-op on macOS and Linux."""

from __future__ import annotations

import os
import sys

IS_WINDOWS = sys.platform == "win32"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"

if IS_WINDOWS:
    import ctypes
    import ctypes.wintypes as wt

    _user32 = ctypes.windll.user32
    _shell32 = ctypes.windll.shell32
    _user32.OpenInputDesktop.restype = ctypes.c_void_p
    _user32.CloseDesktop.argtypes = [ctypes.c_void_p]
    _WNDPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)
    _user32.CallWindowProcW.argtypes = [ctypes.c_void_p, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
    _user32.CallWindowProcW.restype = ctypes.c_ssize_t
    _user32.GetParent.argtypes = [wt.HWND]
    _user32.GetParent.restype = wt.HWND
    _user32.SetWindowPos.argtypes = [wt.HWND, wt.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wt.UINT]
    _user32.GetWindowLongPtrW.argtypes = [wt.HWND, ctypes.c_int]
    _user32.GetWindowLongPtrW.restype = ctypes.c_void_p
    _user32.SetWindowLongPtrW.argtypes = [wt.HWND, ctypes.c_int, ctypes.c_void_p]
    _user32.SetWindowLongPtrW.restype = ctypes.c_void_p
    _shell32.DragQueryFileW.argtypes = [ctypes.c_void_p, wt.UINT, ctypes.c_wchar_p, wt.UINT]
    _shell32.DragQueryFileW.restype = wt.UINT
    _shell32.DragFinish.argtypes = [ctypes.c_void_p]
    _shell32.DragAcceptFiles.argtypes = [wt.HWND, wt.BOOL]


def screen_locked() -> bool:
    """True while Windows is locked (or a secure screen like UAC is up). Drawing then is pointless and risky."""
    if not IS_WINDOWS:
        return False
    desk = _user32.OpenInputDesktop(0, False, 0x0100)  # DESKTOP_SWITCHDESKTOP
    if not desk:
        return True
    _user32.CloseDesktop(desk)
    return False


def set_dark_titlebar(widget, dark: bool) -> None:
    """Match the window's title bar to the app theme (Windows 10 20H1+ / 11). Harmless elsewhere."""
    if not IS_WINDOWS:
        return
    try:
        hwnd = _user32.GetParent(widget.winfo_id()) or widget.winfo_id()
        value = ctypes.c_int(1 if dark else 0)
        for attr in (20, 19):   # DWMWA_USE_IMMERSIVE_DARK_MODE (newer, then older builds)
            if ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(value), 4) == 0:
                break
        # SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE | SWP_FRAMECHANGED: repaint the frame now
        _user32.SetWindowPos(hwnd, None, 0, 0, 0, 0, 0x0002 | 0x0001 | 0x0004 | 0x0010 | 0x0020)
    except Exception:  # noqa: BLE001 - purely cosmetic
        pass


def system_dark_mode() -> bool:
    """Does the OS want dark apps? (Windows: Settings > Personalization > Colors; macOS: Appearance.)"""
    if IS_WINDOWS:
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                                r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as key:
                return winreg.QueryValueEx(key, "AppsUseLightTheme")[0] == 0
        except OSError:
            return False
    if sys.platform == "darwin":
        import subprocess
        try:
            out = subprocess.run(["defaults", "read", "-g", "AppleInterfaceStyle"], capture_output=True, text=True,
                                 timeout=2)
            return "dark" in out.stdout.lower()
        except Exception:  # noqa: BLE001
            return False
    return False


def system_language() -> str:
    """Two-letter UI language of the OS, e.g. "en" or "es"."""
    if IS_WINDOWS:
        try:
            import locale
            lang_id = ctypes.windll.kernel32.GetUserDefaultUILanguage()
            return (locale.windows_locale.get(lang_id) or "en")[:2].lower()
        except Exception:  # noqa: BLE001
            return "en"
    import locale
    for var in ("LC_ALL", "LC_MESSAGES", "LANG"):
        if os.environ.get(var):
            return os.environ[var][:2].lower()
    try:
        return (locale.getlocale()[0] or "en")[:2].lower()
    except Exception:  # noqa: BLE001
        return "en"


class FileDrop:
    """Accept files dragged from Explorer onto a Tk widget. `on_drop(paths)` runs on the Tk thread."""

    WM_DROPFILES = 0x0233
    GWLP_WNDPROC = -4

    def __init__(self, widget, on_drop):
        self.on_drop = on_drop
        self.ok = False
        if not IS_WINDOWS:
            return
        hwnd = widget.winfo_id()
        self._old = _user32.GetWindowLongPtrW(hwnd, self.GWLP_WNDPROC)
        if not self._old:
            return
        self._proc = _WNDPROC(self._wndproc)          # must stay referenced for the window's lifetime
        _shell32.DragAcceptFiles(hwnd, True)
        _user32.SetWindowLongPtrW(hwnd, self.GWLP_WNDPROC, ctypes.cast(self._proc, ctypes.c_void_p))
        self.ok = True

    def _wndproc(self, hwnd, msg, wparam, lparam):
        if msg == self.WM_DROPFILES:
            paths = []
            try:
                count = _shell32.DragQueryFileW(wparam, 0xFFFFFFFF, None, 0)
                for i in range(count):
                    length = _shell32.DragQueryFileW(wparam, i, None, 0)
                    buf = ctypes.create_unicode_buffer(length + 1)
                    _shell32.DragQueryFileW(wparam, i, buf, length + 1)
                    paths.append(buf.value)
            finally:
                _shell32.DragFinish(wparam)
            try:
                self.on_drop(paths)
            except Exception:  # noqa: BLE001 - never let Python errors escape into the window procedure
                pass
            return 0
        return _user32.CallWindowProcW(self._old, hwnd, msg, wparam, lparam)


# ---- start with Windows -----------------------------------------------------------------------
def autostart_supported() -> bool:
    return IS_WINDOWS and bool(getattr(sys, "frozen", False))


def autostart_command() -> str:
    return f'"{sys.executable}" --tray'


def autostart_enabled(name: str = "ShutterShuttle") -> bool:
    if not IS_WINDOWS:
        return False
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            value, _ = winreg.QueryValueEx(key, name)
            return bool(value)
    except OSError:
        return False


def set_autostart(enabled: bool, name: str = "ShutterShuttle", command: str | None = None) -> None:
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
        if enabled:
            winreg.SetValueEx(key, name, 0, winreg.REG_SZ, command or autostart_command())
        else:
            try:
                winreg.DeleteValue(key, name)
            except FileNotFoundError:
                pass


def expand_paths(paths, limit: int = 5000) -> list[str]:
    """Dropped folders become the files inside them."""
    files: list[str] = []
    for p in paths:
        if os.path.isdir(p):
            for root, dirs, names in os.walk(p):
                dirs[:] = [d for d in dirs if not d.startswith(".")]
                files += [os.path.join(root, n) for n in sorted(names) if not n.startswith(".")]
                if len(files) >= limit:
                    return files[:limit]
        elif os.path.isfile(p):
            files.append(p)
    return files[:limit]
