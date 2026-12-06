#!/usr/bin/env python3
"""
Generates the page texture tiles (own work, no third-party art):

  src/textures/<id>/tile.webp    512 x 512, seamless (all noise is periodic in 512)

Deterministic (fixed seeds), so re-running gives the same pixels. Needs `cwebp` (libwebp).
Standard library only otherwise.

  python3 tools/make_textures.py            # all textures
  python3 tools/make_textures.py linen      # one
  python3 tools/make_textures.py --preview  # also writes build/preview-<id>.png tiled 3 x 3
"""

import math
import os
import random
import struct
import subprocess
import sys
import tempfile
import zlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SIZE = 512


# ── periodic value noise ──────────────────────────────────────────────────────

def lattice(cells, seed):
    rnd = random.Random(seed)
    return [[rnd.random() for _ in range(cells)] for _ in range(cells)]


def smooth(t):
    return t * t * (3 - 2 * t)


def noise_layer(cells, seed, sx=1.0, sy=1.0):
    """cells x cells lattice, bilinear-smoothed, wraps at SIZE. sx/sy stretch (cells per axis)."""
    cx, cy = max(1, int(cells * sx)), max(1, int(cells * sy))
    rnd = random.Random(seed)
    g = [[rnd.random() for _ in range(cx)] for _ in range(cy)]
    out = [[0.0] * SIZE for _ in range(SIZE)]
    for y in range(SIZE):
        fy = y * cy / SIZE
        y0 = int(fy) % cy
        y1 = (y0 + 1) % cy
        ty = smooth(fy - int(fy))
        row0, row1 = g[y0], g[y1]
        o = out[y]
        for x in range(SIZE):
            fx = x * cx / SIZE
            x0 = int(fx) % cx
            x1 = (x0 + 1) % cx
            tx = smooth(fx - int(fx))
            a = row0[x0] + (row0[x1] - row0[x0]) * tx
            b = row1[x0] + (row1[x1] - row1[x0]) * tx
            o[x] = a + (b - a) * ty
    return out


def fbm(seed, octaves, base_cells, sx=1.0, sy=1.0, gain=0.5):
    total = [[0.0] * SIZE for _ in range(SIZE)]
    amp, norm, cells = 1.0, 0.0, base_cells
    for o in range(octaves):
        layer = noise_layer(cells, seed + o * 101, sx, sy)
        for y in range(SIZE):
            t, l = total[y], layer[y]
            for x in range(SIZE):
                t[x] += l[x] * amp
        norm += amp
        amp *= gain
        cells *= 2
    for y in range(SIZE):
        t = total[y]
        for x in range(SIZE):
            t[x] = t[x] / norm
    return total


def white(seed):
    rnd = random.Random(seed)
    return [[rnd.random() for _ in range(SIZE)] for _ in range(SIZE)]


# ── textures ──────────────────────────────────────────────────────────────────

def clamp(v):
    return 0 if v < 0 else 255 if v > 255 else int(v + 0.5)


def shade(base, d):
    """base (r,g,b) shifted by d levels (d=0 → base)."""
    return tuple(clamp(c + d) for c in base)


def paper():
    base = (0xF4, 0xEE, 0xE1)
    low = fbm(11, 3, 4)          # soft clouding
    fine = fbm(12, 2, 128)       # grain
    fib = fbm(13, 2, 16, sx=8.0, sy=0.5)  # long horizontal fibres
    grain = white(14)
    px = []
    for y in range(SIZE):
        for x in range(SIZE):
            d = (low[y][x] - 0.5) * 22 + (fine[y][x] - 0.5) * 18 \
                + (fib[y][x] - 0.5) * 14 + (grain[y][x] - 0.5) * 10
            px.append(shade(base, d))
    return px


def parchment():
    base = (0xEC, 0xDF, 0xC3)
    blot = fbm(21, 4, 3, gain=0.55)  # mottling
    fine = fbm(22, 2, 96)
    grain = white(23)
    px = []
    for y in range(SIZE):
        for x in range(SIZE):
            b = blot[y][x] - 0.5
            d = b * 46 + (fine[y][x] - 0.5) * 16 + (grain[y][x] - 0.5) * 10
            r, g, bl = shade(base, d)
            # darker blotches lean warmer (brown), like aged paper
            warm = max(0.0, -b) * 18
            px.append((clamp(r - warm * 0.3), clamp(g - warm * 0.6), clamp(bl - warm)))
    return px


def linen():
    base = (0xEF, 0xE9, 0xDC)
    threads = 128  # weave period divides SIZE → seamless
    wx = fbm(31, 2, 64, sx=0.25, sy=4.0)  # thread thickness varies along vertical threads
    wy = fbm(32, 2, 64, sx=4.0, sy=0.25)
    slub = fbm(33, 2, 8)
    grain = white(34)
    px = []
    for y in range(SIZE):
        sy_ = math.sin(2 * math.pi * y * threads / SIZE)
        for x in range(SIZE):
            sx_ = math.sin(2 * math.pi * x * threads / SIZE)
            # over/under: alternate which thread is on top per cell
            cell = ((x * threads // SIZE) + (y * threads // SIZE)) % 2
            v = (sx_ * (0.6 + wx[y][x]) if cell else sy_ * (0.6 + wy[y][x])) * 0.5 + 0.5
            d = (v - 0.5) * 26 + (slub[y][x] - 0.5) * 16 + (grain[y][x] - 0.5) * 8
            px.append(shade(base, d))
    return px


def slate():
    base = (0x2A, 0x2C, 0x30)
    low = fbm(41, 4, 4, gain=0.55)
    streak = fbm(42, 3, 8, sx=3.0, sy=0.6)
    fine = fbm(43, 2, 128)
    grain = white(44)
    px = []
    for y in range(SIZE):
        for x in range(SIZE):
            d = (low[y][x] - 0.5) * 30 + (streak[y][x] - 0.5) * 16 \
                + (fine[y][x] - 0.5) * 14 + (grain[y][x] - 0.5) * 10
            px.append(shade(base, d))
    return px


TEXTURES = {"paper": paper, "parchment": parchment, "linen": linen, "slate": slate}


# ── output ────────────────────────────────────────────────────────────────────

def write_png(path, px, w, h):
    raw = b"".join(b"\x00" + bytes(c for p in px[y * w:(y + 1) * w] for c in p) for y in range(h))

    def chunk(t, data):
        return struct.pack(">I", len(data)) + t + data + struct.pack(">I", zlib.crc32(t + data) & 0xFFFFFFFF)

    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n")
        f.write(chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)))
        f.write(chunk(b"IDAT", zlib.compress(raw, 9)))
        f.write(chunk(b"IEND", b""))


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    preview = "--preview" in sys.argv
    for tid in args or TEXTURES:
        px = TEXTURES[tid]()
        out_dir = os.path.join(ROOT, "src", "textures", "texture-" + tid)
        os.makedirs(out_dir, exist_ok=True)
        with tempfile.TemporaryDirectory() as tmp:
            png = os.path.join(tmp, "tile.png")
            write_png(png, px, SIZE, SIZE)
            subprocess.run(["cwebp", "-quiet", "-q", "90", "-sns", "0", "-f", "0", "-m", "6", png, "-o",
                            os.path.join(out_dir, "tile.webp")], check=True)
        if preview:
            os.makedirs(os.path.join(ROOT, "build"), exist_ok=True)
            big = [px[(y % SIZE) * SIZE + (x % SIZE)] for y in range(SIZE * 3) for x in range(SIZE * 3)]
            write_png(os.path.join(ROOT, "build", f"preview-{tid}.png"), big, SIZE * 3, SIZE * 3)
        size = os.path.getsize(os.path.join(out_dir, "tile.webp"))
        print(f"{tid}: tile.webp {size // 1024} KB")


if __name__ == "__main__":
    main()
