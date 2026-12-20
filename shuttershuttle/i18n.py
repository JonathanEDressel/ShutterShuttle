"""Translations. English is the source text: `_("Send to phone")` returns the translation for the current language.

The desktop app follows Settings > Language (Auto = the Windows display language). The phone page follows the
phone's own language (its Accept-Language header), so each phone gets the page in its own language.
Each language lives in shuttershuttle/locales/<code>.py; to add one, copy a file there and list it in
locales/__init__.py.
"""

from __future__ import annotations

import datetime as _dt
import json

from . import locales, winextras

LANGUAGES = {"en": "English", **{code: mod.NAME for code, mod in locales.ALL.items()}}
_lang = "en"


def system_choice() -> str:
    """The Windows (or macOS/Linux) display language, if we have it, else English."""
    code = winextras.system_language()
    return code if code in LANGUAGES else "en"


def set_language(choice: str | None) -> str:
    """'auto' (follow the OS) or a language code. Returns the language now in use."""
    global _lang
    _lang = system_choice() if choice in (None, "", "auto") else choice if choice in LANGUAGES else "en"
    return _lang


def current() -> str:
    return _lang


def _(text: str, **values) -> str:
    mod = locales.ALL.get(_lang)
    out = mod.UI.get(text, text) if mod else text
    return out.format(**values) if values else out


def plural(n: int, one: str, many: str, **values) -> str:
    """plural(3, "1 photo", "{n} photos") -> "3 photos" (or "3 fotos")."""
    return _(one if n == 1 else many, n=f"{n:,}", **values)


_WEEKDAYS_EN = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
_MONTHS_EN = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def day_label(day: _dt.date, today: _dt.date | None = None) -> str:
    today = today or _dt.date.today()
    if day == today:
        return _("Today")
    if day == today - _dt.timedelta(days=1):
        return _("Yesterday")
    mod = locales.ALL.get(_lang)
    weekdays, months = (mod.WEEKDAYS, mod.MONTHS) if mod else (_WEEKDAYS_EN, _MONTHS_EN)
    other_year = day.year != today.year
    if mod:
        fmt = mod.DAY_FORMAT_YEAR if other_year else mod.DAY_FORMAT
    else:
        fmt = "{weekday}, {month} {day}, {year}" if other_year else "{weekday}, {month} {day}"
    return fmt.format(weekday=weekdays[day.weekday()], day=day.day, month=months[day.month - 1], month_num=day.month,
                      year=day.year)


def clock(t: _dt.datetime) -> str:
    mod = locales.ALL.get(_lang)
    if mod is None or not mod.CLOCK_24:
        return t.strftime("%I:%M %p").lstrip("0")
    return t.strftime("%H:%M")


# ---- the phone page --------------------------------------------------------------------------------
def phone_language(accept_language: str) -> str:
    """Pick the phone page language from the browser's Accept-Language header."""
    for part in (accept_language or "").split(","):
        code = part.split(";")[0].strip()[:2].lower()
        if code in LANGUAGES:
            return code
    return "en"


def phone_page(template: str, lang: str) -> str:
    """Translate the phone page: static HTML by exact replacement, and the script's strings via a table."""
    head, sep, script = template.partition("<script>")
    mod = locales.ALL.get(lang)
    if mod:
        for en, other in mod.PHONE_HTML.items():
            head = head.replace(en, other)
    strings = json.dumps(mod.PHONE_JS if mod else {}, ensure_ascii=False).replace("</", "<\\/")
    script = script.replace("{{STRINGS}}", strings)
    return (head + sep + script).replace("{{LANG}}", lang)
