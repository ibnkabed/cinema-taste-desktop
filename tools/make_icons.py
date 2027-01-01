"""The app's icon (tools/icon.png, the phone app's own) at every size a computer asks for.

    python tools/make_icons.py     ->  app/assets/app.ico, mac/icon.png, docs/icon.png
"""
import io
import struct
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
SIZES = (16, 20, 24, 32, 40, 48, 64, 72, 96, 128, 144, 256)
TILE, BOARD = (35, 33, 991, 989), (176, 196, 856, 876)          # the tile inside the picture, and the clapperboard alone


def tile(size: int) -> Image.Image:
    """The tile with clear corners; at 24 pixels and below only the clapperboard, as large as it goes."""
    source = Image.open(ROOT / "tools" / "icon.png").convert("RGBA")
    big = source.crop(BOARD if size <= 24 else TILE).resize((960, 960), Image.LANCZOS)
    mask = Image.new("L", (960, 960), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, 959, 959), 208, 255)
    big.putalpha(ImageChops.multiply(big.getchannel("A"), mask))
    return big.resize((size, size), Image.LANCZOS)


def frame(image: Image.Image) -> bytes:
    if image.width == 256:
        out = io.BytesIO()
        image.save(out, "PNG")
        return out.getvalue()
    w = image.width
    pixels = image.transpose(Image.FLIP_TOP_BOTTOM).tobytes("raw", "BGRA")
    mask = bytes(((w + 31) // 32) * 4 * w)
    return struct.pack("<IiiHHIIiiII", 40, w, w * 2, 1, 32, 0, len(pixels) + len(mask), 0, 0, 0, 0) + pixels + mask


def ico(path: Path) -> None:
    frames = [(size, frame(tile(size))) for size in SIZES]
    at, head, body = 6 + 16 * len(frames), struct.pack("<HHH", 0, 1, len(frames)), b""
    for size, data in frames:
        head += struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(data), at + len(body))
        body += data
    path.write_bytes(head + body)


if __name__ == "__main__":
    ico(ROOT / "app/assets/app.ico")
    tile(512).save(ROOT / "docs/icon.png")
    mac = Image.new("RGBA", (1024, 1024), (0, 0, 0, 0))          # Apple's own grid: an 824 tile in 1024
    mac.paste(tile(824), (100, 100))
    mac.save(ROOT / "mac/icon.png")
