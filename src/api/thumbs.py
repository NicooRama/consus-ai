"""Square thumbnails of UI block icons for small clients (the ESP32 panel).

The panel can't do TLS to arbitrary hosts or decode large PNG/JPEGs, so the backend fetches
the icon, fits it into a `size`x`size` square (transparent padding) and returns raw pixels in
LVGL's RGB565A8 layout: `size*size` little-endian RGB565 values followed by `size*size` alpha
bytes. The client draws that buffer as-is.
"""

import io
from collections import OrderedDict
from urllib.parse import urlparse

import httpx
from PIL import Image

MIN_SIZE = 16
MAX_SIZE = 128
MAX_SOURCE_BYTES = 5 * 1024 * 1024
FETCH_TIMEOUT_S = 8.0
CACHE_ENTRIES = 256

_cache: "OrderedDict[tuple[str, int], bytes]" = OrderedDict()


class ThumbError(Exception):
    """The source image could not be fetched or decoded."""


def valid_source_url(url: str) -> bool:
    parsed = urlparse(url)
    return parsed.scheme in ("http", "https") and bool(parsed.netloc)


def to_rgb565a8(img: Image.Image, size: int) -> bytes:
    """Fit `img` (keeping aspect ratio) into a transparent size x size square."""
    img = img.convert("RGBA")
    img.thumbnail((size, size), Image.Resampling.LANCZOS)
    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    canvas.paste(img, ((size - img.width) // 2, (size - img.height) // 2), img)

    rgba = canvas.tobytes()
    color = bytearray(size * size * 2)
    alpha = bytearray(size * size)
    for i in range(size * size):
        r, g, b, a = rgba[4 * i], rgba[4 * i + 1], rgba[4 * i + 2], rgba[4 * i + 3]
        v = ((r >> 3) << 11) | ((g >> 2) << 5) | (b >> 3)
        color[2 * i] = v & 0xFF
        color[2 * i + 1] = v >> 8
        alpha[i] = a
    return bytes(color) + bytes(alpha)


async def thumbnail(url: str, size: int) -> bytes:
    key = (url, size)
    if key in _cache:
        _cache.move_to_end(key)
        return _cache[key]

    try:
        async with httpx.AsyncClient(timeout=FETCH_TIMEOUT_S, follow_redirects=True) as client:
            resp = await client.get(url)
    except httpx.HTTPError as e:
        raise ThumbError(f"fetch failed: {e}") from e
    if resp.status_code != 200:
        raise ThumbError(f"source returned HTTP {resp.status_code}")
    if len(resp.content) > MAX_SOURCE_BYTES:
        raise ThumbError("source image too large")
    try:
        img = Image.open(io.BytesIO(resp.content))
        img.load()
    except Exception as e:  # Pillow raises a variety of errors for bad input
        raise ThumbError(f"not an image: {e}") from e

    data = to_rgb565a8(img, size)
    _cache[key] = data
    if len(_cache) > CACHE_ENTRIES:
        _cache.popitem(last=False)
    return data
