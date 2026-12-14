"""Draws the four Preset icons (plain PNG files) with nothing but the Python standard library.

Run it from anywhere:  python data/icons/make_icons.py
It rewrites youtube.png, netflix.png, twitch.png and prime-video.png next to itself.

These are simple stand-ins in each service's brand colour, drawn from basic shapes. They are
NOT the services' official logos (those are trademarks and cannot be copied into an MIT
repository). To use real artwork, replace the PNG files; any 256x256 PNG will do.
This script is a development tool and is not installed on the target machine.
"""

import struct
import zlib
from pathlib import Path

SIZE = 256
SAMPLES = 3  # 3 x 3 samples per pixel: smooth edges
WHITE = (255, 255, 255)


def inside_polygon(x, y, points):
    """True if (x, y) is inside the polygon `points` (ray casting)."""
    result = False
    for i, (x1, y1) in enumerate(points):
        x2, y2 = points[(i + 1) % len(points)]
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            result = not result
    return result


def inside_rect(x, y, left, top, right, bottom):
    return left <= x <= right and top <= y <= bottom


def inside_rounded_square(x, y, radius=48):
    """The icon's outline: the whole 256 x 256 square with rounded corners."""
    cx = min(max(x, radius), SIZE - radius)
    cy = min(max(y, radius), SIZE - radius)
    return (x - cx) ** 2 + (y - cy) ** 2 <= radius**2


def youtube(x, y):
    background = (204, 0, 0)
    triangle = [(98, 76), (98, 180), (190, 128)]
    return WHITE if inside_polygon(x, y, triangle) else background


def netflix(x, y):
    background, red = (20, 20, 20), (229, 9, 20)
    left = inside_rect(x, y, 78, 52, 106, 204)
    right = inside_rect(x, y, 150, 52, 178, 204)
    diagonal = inside_polygon(x, y, [(78, 52), (106, 52), (178, 204), (150, 204)])
    return red if left or right or diagonal else background


def twitch(x, y):
    background, purple = (145, 70, 255), (145, 70, 255)
    bubble = inside_polygon(
        x,
        y,
        [(62, 56), (194, 56), (194, 150), (150, 194), (118, 194), (88, 218), (88, 194), (62, 194)],
    )
    eyes = inside_rect(x, y, 108, 90, 122, 140) or inside_rect(x, y, 142, 90, 156, 140)
    return purple if eyes else WHITE if bubble else background


def prime_video(x, y):
    background = (0, 168, 225)
    triangle = inside_polygon(x, y, [(96, 56), (96, 142), (172, 99)])
    # A smile: the ring between two circles, kept to the lower half.
    distance = ((x - 128) ** 2 + (y - 130) ** 2) ** 0.5
    smile = 62 <= distance <= 76 and y > 172 and 70 < x < 186
    return WHITE if triangle or smile else background


ICONS = {
    "youtube": youtube,
    "netflix": netflix,
    "twitch": twitch,
    "prime-video": prime_video,
}


def render(colour_at):
    """Rasterise `colour_at(x, y) -> (r, g, b)` inside the rounded square, transparent outside."""
    rows = []
    for py in range(SIZE):
        row = bytearray([0])  # PNG filter type 0 for this row
        for px in range(SIZE):
            r = g = b = a = 0
            for sy in range(SAMPLES):
                for sx in range(SAMPLES):
                    x = px + (sx + 0.5) / SAMPLES
                    y = py + (sy + 0.5) / SAMPLES
                    if inside_rounded_square(x, y):
                        cr, cg, cb = colour_at(x, y)
                        r, g, b, a = r + cr, g + cg, b + cb, a + 1
            if a:
                row += bytes([r // a, g // a, b // a, 255 * a // SAMPLES**2])
            else:
                row += bytes(4)
        rows.append(bytes(row))
    return b"".join(rows)


def write_png(path, pixels):
    def chunk(kind, data):
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))

    header = struct.pack(">IIBBBBB", SIZE, SIZE, 8, 6, 0, 0, 0)  # 8-bit RGBA
    path.write_bytes(
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(pixels, 9))
        + chunk(b"IEND", b"")
    )


def main():
    folder = Path(__file__).resolve().parent
    for name, colour_at in ICONS.items():
        write_png(folder / f"{name}.png", render(colour_at))
        print("wrote", folder / f"{name}.png")


if __name__ == "__main__":
    main()
