"""Photo handling: every upload is re-encoded, so metadata (GPS, device) never reaches the database."""
from __future__ import annotations

import io

from PIL import Image, ImageOps

MAX_INPUT = 600_000      # bytes the server will look at
MAX_PIXELS = 25_000_000  # refuse decompression bombs
MAX_SIDE = 1024
MAX_OUT = 350_000
MESSAGE = "That photo could not be read. Try a different one."


def process_photo(raw: bytes) -> bytes:
    """Validate an image and return a clean JPEG (max 1024 px, EXIF removed). Raises ValueError."""
    if not raw or len(raw) > MAX_INPUT:
        raise ValueError(MESSAGE)
    try:
        img = Image.open(io.BytesIO(raw))
        if img.format not in ("JPEG", "PNG", "WEBP"):
            raise ValueError(MESSAGE)
        if img.width * img.height > MAX_PIXELS:
            raise ValueError(MESSAGE)
        img = ImageOps.exif_transpose(img)
        rgba = img.convert("RGBA")
        flat = Image.new("RGB", rgba.size, (255, 255, 255))
        flat.paste(rgba, mask=rgba.split()[3])
        flat.thumbnail((MAX_SIDE, MAX_SIDE))
    except ValueError:
        raise
    except Exception:
        raise ValueError(MESSAGE)

    for quality in (80, 65, 50, 40):
        buf = io.BytesIO()
        flat.save(buf, format="JPEG", quality=quality, optimize=True)  # no exif= argument: metadata is dropped
        if buf.tell() <= MAX_OUT:
            return buf.getvalue()
    raise ValueError(MESSAGE)
