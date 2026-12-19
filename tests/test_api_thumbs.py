from PIL import Image

from api.thumbs import to_rgb565a8, valid_source_url


def test_valid_source_url():
    assert valid_source_url("https://example.com/a.png")
    assert valid_source_url("http://192.168.1.10/a.jpg")
    assert not valid_source_url("file:///etc/passwd")
    assert not valid_source_url("ftp://example.com/a.png")
    assert not valid_source_url("not a url")


def test_rgb565a8_layout_and_padding():
    # 4x2 opaque red image into an 8x8 square: centred, transparent bands above and below.
    img = Image.new("RGB", (4, 2), (255, 0, 0))
    data = to_rgb565a8(img, 8)
    assert len(data) == 8 * 8 * 3
    color, alpha = data[: 8 * 8 * 2], data[8 * 8 * 2 :]
    # Scaled to 8x4, rows 2..5 opaque.
    assert alpha[0] == 0 and alpha[8 * 7] == 0
    assert alpha[8 * 3 + 4] == 255
    i = 8 * 3 + 4
    assert color[2 * i] | (color[2 * i + 1] << 8) == 0xF800  # pure red in RGB565


def test_rgb565a8_keeps_transparency():
    img = Image.new("RGBA", (2, 2), (0, 255, 0, 0))
    data = to_rgb565a8(img, 2)
    assert data[2 * 2 * 2 :] == bytes(4)
