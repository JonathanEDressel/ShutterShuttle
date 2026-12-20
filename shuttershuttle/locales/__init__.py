"""One module per language (English is the source text, so it has none). Imported explicitly so the .exe build
picks every one of them up. The order here is the order of the Language drop-down."""

from . import de, es, fr, id, it, ja, ko, nl, pl, pt, ru, tr, zh

ALL = {"es": es, "fr": fr, "de": de, "pt": pt, "it": it, "nl": nl, "pl": pl, "tr": tr, "ru": ru,
       "ja": ja, "zh": zh, "ko": ko, "id": id}
