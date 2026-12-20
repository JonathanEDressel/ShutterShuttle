"""Transfer history: everything that came and went, kept as JSON lines, plus a searchable window to browse it."""

from __future__ import annotations

import datetime as dt
import json
import os
import time
import tkinter as tk
from tkinter import messagebox, ttk

from . import config, theme
from .i18n import _, clock, day_label, plural

BG = CARD = CREAM = CREAM_HOVER = INK = MUTED = ACCENT = ACCENT_DARK = OK = LINK = DEEP = ""
FIELD = SELECT = SOFT_EDGE = ON_ACCENT = ""
theme.register(globals())

MAX_BYTES = 4 * 1024 * 1024        # when the file grows past this, the oldest half is dropped
SHOW_MAX = 3000                    # rows drawn at once; searching reaches the rest


# ---- the log -------------------------------------------------------------------------------------
def record(direction: str, kind: str, name: str = "", size: int = 0, phone: str = "", path: str = "",
           text: str = "") -> dict:
    """direction: 'in' (phone -> PC) or 'out' (PC -> phone); kind: 'file' or 'text'."""
    entry = {"t": round(time.time(), 1), "dir": direction, "kind": kind}
    for k, v in (("name", name), ("size", size), ("phone", phone), ("path", path), ("text", text[:2000])):
        if v:
            entry[k] = v
    try:
        os.makedirs(os.path.dirname(config.HISTORY_PATH), exist_ok=True)
        with open(config.HISTORY_PATH, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        if os.path.getsize(config.HISTORY_PATH) > MAX_BYTES:
            _trim()
    except OSError:
        pass
    return entry


def _trim() -> None:
    with open(config.HISTORY_PATH, encoding="utf-8") as f:
        lines = f.readlines()
    tmp = config.HISTORY_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.writelines(lines[len(lines) // 2:])
    os.replace(tmp, config.HISTORY_PATH)


def load() -> list[dict]:
    """Newest first."""
    out = []
    try:
        with open(config.HISTORY_PATH, encoding="utf-8") as f:
            for line in f:
                try:
                    out.append(json.loads(line))
                except ValueError:
                    continue
    except OSError:
        pass
    out.reverse()
    return out


def clear() -> None:
    try:
        os.remove(config.HISTORY_PATH)
    except OSError:
        pass


# ---- the window ----------------------------------------------------------------------------------
class HistoryWindow:
    FILTERS = (("all", "All"), ("in", "Received"), ("out", "Sent"), ("text", "Notes"))

    def __init__(self, app):
        self.app = app
        self.filter = "all"
        self.phone = ""          # "" = all phones
        self.entries: list[dict] = []
        self.rows: dict[str, dict] = {}
        self._refresh_job = None
        p = lambda n: round(app.p(n))  # noqa: E731
        self.px = p
        font = app.font
        win = self.win = tk.Toplevel(app.root, bg=BG, padx=p(20), pady=p(16))
        win.title(_("ShutterShuttle history"))
        win.transient(app.root)
        win.minsize(p(560), p(420))
        win.geometry(f"{p(660)}x{p(560)}")
        try:
            win.iconbitmap(os.path.join(app.assets, "icon.ico"))
        except tk.TclError:
            pass

        head = tk.Frame(win, bg=BG)
        head.pack(fill="x")
        tk.Label(head, text="🕘", font=(font, 17), fg=ACCENT_DARK, bg=BG).pack(side="left")
        tk.Label(head, text=_(" History"), font=(font, 15, "bold"), fg=INK, bg=BG).pack(side="left")
        tk.Label(head, text="  " + _("Everything that came and went"), font=(font, 9), fg=MUTED,
                 bg=BG).pack(side="left", pady=(p(5), 0))

        # search box with a placeholder
        box = tk.Frame(win, bg=FIELD, highlightthickness=1, highlightbackground=SOFT_EDGE, highlightcolor=ACCENT)
        box.pack(fill="x", pady=(p(12), p(8)))
        tk.Label(box, text="🔍", font=(font, 10), fg=MUTED, bg=FIELD).pack(side="left", padx=(p(10), p(2)))
        self.query = tk.StringVar()
        self.search = tk.Entry(box, textvariable=self.query, relief="flat", font=(font, 10), bg=FIELD, fg=INK,
                               insertbackground=INK, borderwidth=0)
        self.search.pack(side="left", fill="x", expand=True, ipady=p(6), padx=(0, p(8)))
        self.placeholder = _("Search names, notes and phones…")
        self._show_placeholder()
        self.search.bind("<FocusIn>", lambda _e: self._hide_placeholder())
        self.search.bind("<FocusOut>", lambda _e: self._show_placeholder())
        self.query.trace_add("write", lambda *_a: self._schedule_refresh(150))

        # filter pills + phone picker
        bar = tk.Frame(win, bg=BG)
        bar.pack(fill="x", pady=(0, p(8)))
        self.pills = {}
        for key, label in self.FILTERS:
            pill = tk.Label(bar, text=_(label), font=(font, 9, "bold"), padx=p(12), pady=p(3), cursor="hand2")
            pill.pack(side="left", padx=(0, p(6)))
            pill.bind("<Button-1>", lambda _e, k=key: self._set_filter(k))
            self.pills[key] = pill
        self.phone_var = tk.StringVar(value=_("All phones"))
        self.phone_menu = tk.OptionMenu(bar, self.phone_var, _("All phones"))
        self.phone_menu.configure(font=(font, 9), bg=CREAM, fg=INK, activebackground=CREAM_HOVER, activeforeground=INK,
                                  relief="flat", borderwidth=0, highlightthickness=0, cursor="hand2")
        self.phone_menu["menu"].configure(bg=CARD, fg=INK, activebackground=CREAM, activeforeground=INK)
        self.phone_menu.pack(side="right")
        self._paint_pills()

        # the list
        style = ttk.Style(win)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure("SS.Treeview", background=CARD, fieldbackground=CARD, foreground=INK, borderwidth=0,
                        rowheight=p(26), font=(font, 9))
        style.configure("SS.Treeview.Heading", background=CREAM, foreground=MUTED, borderwidth=0, relief="flat",
                        font=(font, 8, "bold"))
        style.map("SS.Treeview", background=[("selected", SELECT)], foreground=[("selected", INK)])
        style.map("SS.Treeview.Heading", background=[("active", CREAM_HOVER)])
        style.configure("SS.Vertical.TScrollbar", troughcolor=CARD, background=CREAM, bordercolor=CARD,
                        arrowcolor=MUTED, lightcolor=CREAM, darkcolor=CREAM, gripcount=0)
        style.layout("SS.Treeview", [("Treeview.treearea", {"sticky": "nswe"})])
        frame = tk.Frame(win, bg=CARD, highlightthickness=1, highlightbackground=SOFT_EDGE)
        frame.pack(fill="both", expand=True)
        cols = ("what", "size", "phone")
        tree = self.tree = ttk.Treeview(frame, columns=cols, style="SS.Treeview", selectmode="browse")
        tree.heading("#0", text="  " + _("Time"), anchor="w")
        tree.heading("what", text=_("What"), anchor="w")
        tree.heading("size", text=_("Size"), anchor="e")
        tree.heading("phone", text=_("Phone"), anchor="w")
        tree.column("#0", width=p(150), minwidth=p(110), stretch=False)
        tree.column("what", width=p(250), minwidth=p(120), stretch=True)
        tree.column("size", width=p(80), minwidth=p(60), stretch=False, anchor="e")
        tree.column("phone", width=p(140), minwidth=p(80), stretch=False)
        tree.tag_configure("day", font=(font, 9, "bold"), foreground=ACCENT_DARK)
        tree.tag_configure("in", foreground=INK)
        tree.tag_configure("out", foreground=INK)
        tree.tag_configure("text", foreground=LINK)
        tree.tag_configure("gone", foreground=MUTED)
        tree.tag_configure("empty", foreground=MUTED)
        scroll = ttk.Scrollbar(frame, orient="vertical", command=tree.yview, style="SS.Vertical.TScrollbar")
        tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        tree.pack(side="left", fill="both", expand=True, padx=(p(4), 0), pady=p(4))
        tree.bind("<Double-1>", self._open_row)
        tree.bind("<Return>", self._open_row)

        # footer
        foot = tk.Frame(win, bg=BG)
        foot.pack(fill="x", pady=(p(10), 0))
        self.totals = tk.Label(foot, text="", font=(font, 9), fg=MUTED, bg=BG, anchor="w", justify="left")
        self.totals.pack(side="left", fill="x", expand=True)
        clear_btn = tk.Button(foot, text=_("Clear history"), command=self._clear, relief="flat", borderwidth=0,
                              cursor="hand2", font=(font, 9, "bold"), bg=CREAM, fg=INK, activebackground=CREAM_HOVER,
                              activeforeground=INK, padx=p(12), pady=p(4))
        clear_btn.pack(side="right")
        self.hint = tk.Label(win, text=_("Double-click a file to find it, or a note to copy it."), font=(font, 8),
                             fg=MUTED, bg=BG, anchor="w")
        self.hint.pack(fill="x", pady=(p(4), 0))

        win.bind("<Escape>", lambda _e: win.destroy())
        win.bind("<Control-f>", lambda _e: self.search.focus_set())
        self.reload()
        app.center(win)
        from . import winextras
        winextras.set_dark_titlebar(win, theme.dark)
        try:
            win.attributes("-alpha", 0.0)
            app.animate(0.22, lambda q: win.winfo_exists() and win.attributes("-alpha", q))
        except tk.TclError:
            pass

    # ---- helpers -------------------------------------------------------------------------------
    def exists(self) -> bool:
        try:
            return bool(self.win.winfo_exists())
        except tk.TclError:
            return False

    def lift(self) -> None:
        self.win.deiconify()
        self.win.lift()
        self.win.focus_force()

    def _show_placeholder(self) -> None:
        if not self.query.get():
            self._placeholding = True
            self.search.configure(fg=MUTED)
            self.search.insert(0, self.placeholder)

    def _hide_placeholder(self) -> None:
        if getattr(self, "_placeholding", False):
            self._placeholding = False
            self.search.delete(0, "end")
            self.search.configure(fg=INK)

    def _needle(self) -> str:
        return "" if getattr(self, "_placeholding", False) else self.query.get().strip().lower()

    def _paint_pills(self) -> None:
        for key, pill in self.pills.items():
            on = key == self.filter
            pill.configure(bg=ACCENT if on else CREAM, fg=ON_ACCENT if on else INK)

    def _set_filter(self, key: str) -> None:
        self.filter = key
        self._paint_pills()
        self.pills[key].configure(font=(self.app.font, 10, "bold"))           # a little pop
        self.win.after(120, lambda: self.pills[key].winfo_exists() and self.pills[key].configure(
            font=(self.app.font, 9, "bold")))
        self.refresh()

    def _set_phone(self, name: str) -> None:
        self.phone = name
        self.phone_var.set(name or _("All phones"))
        self.refresh()

    def _schedule_refresh(self, ms: int = 300) -> None:
        if self._refresh_job:
            self.win.after_cancel(self._refresh_job)
        self._refresh_job = self.win.after(ms, self.refresh)

    # ---- data ----------------------------------------------------------------------------------
    def reload(self) -> None:
        """Read the log again (new arrivals) and redraw."""
        self.entries = load()
        phones = sorted({e.get("phone", "") for e in self.entries if e.get("phone")}, key=str.lower)
        menu = self.phone_menu["menu"]
        menu.delete(0, "end")
        menu.add_command(label=_("All phones"), command=lambda: self._set_phone(""))
        for name in phones:
            menu.add_command(label=name, command=lambda n=name: self._set_phone(n))
        self.refresh()

    def _matches(self, e: dict, needle: str) -> bool:
        if self.filter == "in" and e.get("dir") != "in":
            return False
        if self.filter == "out" and e.get("dir") != "out":
            return False
        if self.filter == "text" and e.get("kind") != "text":
            return False
        if self.phone and e.get("phone") != self.phone:
            return False
        if needle:
            hay = " ".join(str(e.get(k, "")) for k in ("name", "text", "phone")).lower()
            return needle in hay
        return True

    def refresh(self) -> None:
        self._refresh_job = None
        if not self.exists():
            return
        tree = self.tree
        tree.delete(*tree.get_children())
        self.rows.clear()
        needle = self._needle()
        shown = [e for e in self.entries if self._matches(e, needle)]
        capped = shown[:SHOW_MAX]
        if not capped:
            text = _("Nothing matches that search.") if self.entries else \
                _("Nothing here yet. Photos, videos and notes you send or receive will show up here.")
            tree.insert("", "end", text="", values=(text, "", ""), tags=("empty",))
        days: dict[dt.date, tuple[str, int]] = {}
        today = dt.date.today()
        for e in capped:
            when = dt.datetime.fromtimestamp(e.get("t", 0))
            day = when.date()
            if day not in days:
                iid = tree.insert("", "end", text="  " + day_label(day, today), open=True, tags=("day",))
                days[day] = (iid, 0)
            parent, n = days[day]
            days[day] = (parent, n + 1)
            arrow = "↓" if e.get("dir") == "in" else "↑"
            if e.get("kind") == "text":
                what = f"✉ {arrow}  " + " ".join(str(e.get("text", "")).split())[:120]
                size, tag = "", "text"
            else:
                what = f"{arrow}  {e.get('name', '')}"
                size = _human(e.get("size", 0))
                tag = e.get("dir", "in")
            phone = e.get("phone") or (_("this PC") if e.get("dir") == "out" and not e.get("phone") else "")
            iid = tree.insert(parent, "end", text="    " + clock(when), values=(what, size, phone), tags=(tag,))
            self.rows[iid] = e
        for day, (iid, n) in days.items():
            tree.item(iid, values=(plural(n, "1 item", "{n} items"), "", ""))
        got = [e for e in self.entries if e.get("dir") == "in" and e.get("kind") == "file"]
        sent = sum(1 for e in self.entries if e.get("dir") == "out" and e.get("kind") == "file")
        notes = sum(1 for e in self.entries if e.get("kind") == "text")
        totals = _("Received: {received} ({size})  ·  Sent: {sent}  ·  Notes: {notes}", received=f"{len(got):,}",
                   size=_human(sum(e.get("size", 0) for e in got)), sent=f"{sent:,}", notes=f"{notes:,}")
        if len(shown) > SHOW_MAX:
            totals += "\n" + _("Showing the newest {n}. Search to find older ones.", n=f"{SHOW_MAX:,}")
        self.totals.configure(text=totals)

    def _open_row(self, _e=None) -> None:
        sel = self.tree.selection()
        e = self.rows.get(sel[0]) if sel else None
        if not e:
            return
        if e.get("kind") == "text":
            self.win.clipboard_clear()
            self.win.clipboard_append(e.get("text", ""))
            self._flash(_("Note copied"), OK)
            return
        path = e.get("path", "")
        if path and os.path.exists(path):
            from .gui import reveal
            reveal(path, select=True)
        else:
            self.tree.item(sel[0], tags=("gone",))
            self._flash(_("That file isn't there any more"), DEEP)

    def _flash(self, text: str, color: str) -> None:
        self.hint.configure(text=text, fg=color)
        self.win.after(1800, lambda: self.hint.winfo_exists() and self.hint.configure(
            text=_("Double-click a file to find it, or a note to copy it."), fg=MUTED))

    def _clear(self) -> None:
        if messagebox.askyesno(config.APP_NAME, _("Clear the whole history?\n\nYour photos aren't touched. Only this "
                                                  "list is emptied."), parent=self.win):
            clear()
            self.reload()


def _human(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} GB"
