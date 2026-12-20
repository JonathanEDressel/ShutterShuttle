"""Photo and video helpers: when was it taken, HEIC -> JPG, and thumbnails for the window."""

from __future__ import annotations

import datetime
import os
import struct

try:
    from PIL import Image, ImageOps
    import pillow_heif
    pillow_heif.register_heif_opener()
    HAVE_PIL = True
except Exception:  # noqa: BLE001 - the app still works without them, just without these extras
    HAVE_PIL = False

PHOTO_EXTS = {".jpg", ".jpeg", ".png", ".heic", ".heif", ".gif", ".webp", ".tif", ".tiff", ".dng", ".bmp"}
VIDEO_EXTS = {".mov", ".mp4", ".m4v", ".3gp", ".avi"}
HEIC_EXTS = {".heic", ".heif"}
_QT_EPOCH = datetime.datetime(1904, 1, 1, tzinfo=datetime.timezone.utc)


_MAGIC = ((b"\xff\xd8\xff", ".jpg"), (b"\x89PNG", ".png"), (b"GIF8", ".gif"))
_FTYP = {b"heic": ".heic", b"heix": ".heic", b"mif1": ".heic", b"msf1": ".heic", b"hevc": ".heic",
         b"qt  ": ".mov", b"isom": ".mp4", b"mp41": ".mp4", b"mp42": ".mp4", b"M4V ": ".m4v", b"avc1": ".mp4"}


KNOWN_EXTS = {".jpg", ".jpeg", ".png", ".gif", ".heic", ".heif", ".mov", ".mp4", ".m4v"}


def parse_taken(text: str) -> float:
    """"2026-12-01T10:22:33" (local time, as the Shortcut sends it) -> timestamp, or 0."""
    try:
        return datetime.datetime.strptime(text[:19].replace(" ", "T"), "%Y-%m-%dT%H:%M:%S").timestamp()
    except (ValueError, OverflowError, OSError):
        return 0


def sniff_ext(path: str) -> str | None:
    """What a file really is, from its first bytes (iOS sometimes hands over a JPEG named .heic)."""
    try:
        with open(path, "rb") as f:
            head = f.read(16)
    except OSError:
        return None
    for magic, ext in _MAGIC:
        if head.startswith(magic):
            return ext
    if head[4:8] == b"ftyp":
        return _FTYP.get(head[8:12])
    return None


def kind(path: str) -> str:
    ext = os.path.splitext(path)[1].lower()
    return "photo" if ext in PHOTO_EXTS else "video" if ext in VIDEO_EXTS else "file"


def _photo_date(path: str) -> datetime.datetime | None:
    if not HAVE_PIL:
        return None
    with Image.open(path) as im:
        exif = im.getexif()
        raw = exif.get_ifd(0x8769).get(36867) or exif.get(306)   # DateTimeOriginal, else DateTime
    if not raw:
        return None
    return datetime.datetime.strptime(str(raw).strip("\x00 ")[:19], "%Y:%m:%d %H:%M:%S")


def _video_date(path: str) -> datetime.datetime | None:
    """Creation time from a QuickTime/MP4 'mvhd' box (what iPhones write when recording)."""
    with open(path, "rb") as f:
        end = os.fstat(f.fileno()).st_size

        def boxes(start: int, stop: int):
            pos = start
            while pos + 8 <= stop:
                f.seek(pos)
                size, name = struct.unpack(">I4s", f.read(8))
                header = 8
                if size == 1:
                    size = struct.unpack(">Q", f.read(8))[0]
                    header = 16
                elif size == 0:
                    size = stop - pos
                if size < header:
                    return
                yield name, pos + header, pos + size
                pos += size

        for name, body, stop in boxes(0, end):
            if name != b"moov":
                continue
            for sub, sbody, _ in boxes(body, stop):
                if sub == b"mvhd":
                    f.seek(sbody)
                    version = f.read(1)[0]
                    f.read(3)
                    secs = struct.unpack(">Q" if version == 1 else ">I", f.read(8 if version == 1 else 4))[0]
                    if secs:
                        when = _QT_EPOCH + datetime.timedelta(seconds=secs)
                        return when.astimezone().replace(tzinfo=None)
    return None


def taken_date(path: str, fallback: float = 0, name: str | None = None) -> datetime.datetime:
    """When the photo/video was taken; falls back to the phone's file date, then to today.
    `name` gives the real filename when `path` is a temporary file."""
    k = kind(name or path)
    try:
        found = _photo_date(path) if k == "photo" else _video_date(path) if k == "video" else None
    except Exception:  # noqa: BLE001 - odd or damaged file: use the fallback
        found = None
    if found and 1990 < found.year <= datetime.datetime.now().year + 1:
        return found
    if fallback > 0:
        return datetime.datetime.fromtimestamp(fallback)
    return datetime.datetime.now()


def heic_to_jpg(src: str, dest: str) -> None:
    """Convert a HEIC/HEIF photo to a high-quality JPG, keeping its EXIF (date, location, camera)."""
    with Image.open(src) as im:
        exif = im.info.get("exif") or im.getexif().tobytes()
        icc = im.info.get("icc_profile")
        rgb = im.convert("RGB")
    kwargs = {"quality": 92, "optimize": True}
    if exif:
        kwargs["exif"] = exif
    if icc:
        kwargs["icc_profile"] = icc
    rgb.save(dest, "JPEG", **kwargs)


def thumbnail(path: str, size: int):
    """A square, centre-cropped PIL thumbnail, or None for videos / unreadable files."""
    if not HAVE_PIL or kind(path) != "photo":
        return None
    try:
        with Image.open(path) as im:
            im.draft("RGB", (size * 2, size * 2))      # fast JPEG decode at reduced size
            im = ImageOps.exif_transpose(im).convert("RGB")
            return ImageOps.fit(im, (size, size), Image.LANCZOS)
    except Exception:  # noqa: BLE001
        return None
