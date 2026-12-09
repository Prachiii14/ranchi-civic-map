import io

import pytest
from PIL import Image

from app.photo import MAX_SIDE, process_photo


def make(fmt="JPEG", size=(300, 200), mode="RGB", color=(200, 30, 30), **save):
    img = Image.new(mode, size, color)
    buf = io.BytesIO()
    img.save(buf, format=fmt, **save)
    return buf.getvalue()


def test_jpeg_is_reencoded():
    out = process_photo(make())
    img = Image.open(io.BytesIO(out))
    assert img.format == "JPEG" and img.size == (300, 200)


def test_exif_and_gps_are_removed():
    exif = Image.Exif()
    exif[0x010F] = "SomePhoneMaker"
    exif[0x8825] = {1: "N", 2: (23.0, 20.0, 40.0)}  # GPS block
    raw = make(exif=exif.tobytes())
    assert len(Image.open(io.BytesIO(raw)).getexif()) > 0
    out = process_photo(raw)
    assert len(Image.open(io.BytesIO(out)).getexif()) == 0


def test_large_images_are_shrunk():
    out = process_photo(make(size=(3000, 1500), color=(10, 120, 200)))
    assert max(Image.open(io.BytesIO(out)).size) == MAX_SIDE


def test_png_transparency_becomes_white():
    raw = make("PNG", mode="RGBA", color=(0, 0, 0, 0))
    out = Image.open(io.BytesIO(process_photo(raw))).convert("RGB")
    r, g, b = out.getpixel((5, 5))
    assert min(r, g, b) > 240


def test_webp_is_accepted():
    assert process_photo(make("WEBP"))[:2] == b"\xff\xd8"


@pytest.mark.parametrize("raw", [b"", b"not an image", b"GIF89a" + b"\x00" * 50, b"<svg xmlns='http://www.w3.org/2000/svg'/>"])
def test_garbage_is_rejected(raw):
    with pytest.raises(ValueError):
        process_photo(raw)


def test_gif_format_is_rejected():
    with pytest.raises(ValueError):
        process_photo(make("GIF", mode="P", color=1))


def test_oversized_upload_is_rejected():
    with pytest.raises(ValueError):
        process_photo(b"\xff\xd8" + b"0" * 700_000)


def test_pixel_bomb_is_rejected():
    raw = make("PNG", size=(6000, 5000), color=(1, 1, 1))  # 30 million pixels, tiny file
    assert len(raw) < 600_000
    with pytest.raises(ValueError):
        process_photo(raw)
