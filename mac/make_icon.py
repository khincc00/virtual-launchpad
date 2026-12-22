"""Membuat ikon app Mac (mac/AppIcon.icns) dengan desain yang sama seperti ikon Android.

Jalankan: ./.venv/bin/python mac/make_icon.py
Tanpa dependency tambahan: PNG ditulis langsung dengan zlib.
"""
import os
import struct
import subprocess
import tempfile
import zlib

SIZE = 1024
UNIT = SIZE / 108  # ikon Android dibuat dalam 108 unit

BG = (0x0B, 0x0F, 0x17)
COLORS = [
    [(0xEF, 0x44, 0x44), (0xF5, 0x9E, 0x0B), (0xEA, 0xB3, 0x08)],
    [(0x22, 0xC5, 0x5E), (0x06, 0xB6, 0xD4), (0x3B, 0x82, 0xF6)],
    [(0x8B, 0x5C, 0xF6), (0xEC, 0x48, 0x99), (0xE5, 0xE9, 0xF0)],
]
PAD, GAP, X0, R = 13.0, 3.0, 31.5, 3.0


def in_rounded_rect(px, py, x, y, w, h, r):
    if px < x or px >= x + w or py < y or py >= y + h:
        return False
    cx = min(max(px, x + r), x + w - r)
    cy = min(max(py, y + r), y + h - r)
    return (px - cx) ** 2 + (py - cy) ** 2 <= r * r


def render():
    pads = []
    for row in range(3):
        for col in range(3):
            x = (X0 + col * (PAD + GAP)) * UNIT
            y = (X0 + row * (PAD + GAP)) * UNIT
            pads.append((x, y, PAD * UNIT, COLORS[row][col]))
    bg_r = 230.0

    rows = []
    for py in range(SIZE):
        line = bytearray([0])  # filter type 0 per baris PNG
        for px in range(SIZE):
            color = (0, 0, 0, 0)
            if in_rounded_rect(px + 0.5, py + 0.5, 0, 0, SIZE, SIZE, bg_r):
                color = (*BG, 255)
                for x, y, s, c in pads:
                    if in_rounded_rect(px + 0.5, py + 0.5, x, y, s, s, R * UNIT):
                        color = (*c, 255)
                        break
            line.extend(color)
        rows.append(bytes(line))
    return rows


def write_png(path, rows, width, height):
    def chunk(tag, data):
        body = tag + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)

    raw = b"".join(rows)
    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(raw, 9))
    png += chunk(b"IEND", b"")
    with open(path, "wb") as f:
        f.write(png)


def downscale(rows, factor):
    """Box filter: rata-rata blok factor×factor untuk ukuran kecil yang halus."""
    h = len(rows) // factor
    w = SIZE // factor
    out = []
    for by in range(h):
        line = bytearray([0])
        block_rows = [rows[by * factor + i] for i in range(factor)]
        for bx in range(w):
            acc = [0, 0, 0, 0]
            for r in block_rows:
                base = 1 + bx * factor * 4
                for i in range(factor):
                    o = base + i * 4
                    acc[0] += r[o]
                    acc[1] += r[o + 1]
                    acc[2] += r[o + 2]
                    acc[3] += r[o + 3]
            n = factor * factor
            line.extend(bytes(v // n for v in acc))
        out.append(bytes(line))
    return out


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    rows = render()
    iconset = os.path.join(tempfile.mkdtemp(), "AppIcon.iconset")
    os.makedirs(iconset)

    specs = [
        ("icon_16x16.png", 16), ("icon_16x16@2x.png", 32),
        ("icon_32x32.png", 32), ("icon_32x32@2x.png", 64),
        ("icon_128x128.png", 128), ("icon_128x128@2x.png", 256),
        ("icon_256x256.png", 256), ("icon_256x256@2x.png", 512),
        ("icon_512x512.png", 512), ("icon_512x512@2x.png", 1024),
    ]
    for name, size in specs:
        factor = SIZE // size
        frame = rows if factor == 1 else downscale(rows, factor)
        write_png(os.path.join(iconset, name), frame, size, size)

    out = os.path.join(here, "AppIcon.icns")
    subprocess.run(["iconutil", "-c", "icns", iconset, "-o", out], check=True)
    print("dibuat:", out)


if __name__ == "__main__":
    main()
