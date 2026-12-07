#!/usr/bin/env python3
"""
Writes the festive Lottie headers (own work, drawn from code, Lottie 5.x JSON):

  diwali-diya.json      a clay lamp whose flame flickers and glows
  christmas-star.json   a gold star that pulses and turns a little, with two twinkles

  python3 tools/festive/make_lottie.py <out-dir>

Each animation is 120 x 120, 30 fps, 2 s, and loops cleanly (first frame == last frame).
The app plays it `lottieLoops` times and shows `lottieStillProgress` when animations are off.
"""
import json
import math
import os
import sys

FPS, FRAMES, SIZE = 30, 60, 120


def rgba(hex_, a=1.0):
    h = hex_.lstrip("#")
    return [round(int(h[i:i + 2], 16) / 255, 4) for i in (0, 2, 4)] + [a]


def static(v):
    return {"a": 0, "k": v}


def animated(frames):
    """frames: [(t, value_list)]; eased in and out."""
    ks = []
    for i, (t, v) in enumerate(frames):
        k = {"t": t, "s": v}
        if i < len(frames) - 1:
            n = len(v)
            k["i"] = {"x": [0.45] * n, "y": [1] * n}
            k["o"] = {"x": [0.55] * n, "y": [0] * n}
        ks.append(k)
    return {"a": 1, "k": ks}


def transform(p=(0, 0), s=(100, 100), r=0, o=100):
    return {"ty": "tr", "p": static(list(p)), "a": static([0, 0]), "s": static(list(s)),
            "r": static(r), "o": static(o), "sk": static(0), "sa": static(0)}


def fill(color, o=100):
    return {"ty": "fl", "c": static(color), "o": static(o), "r": 1}


def radial(stops, radius):
    """Radial gradient fill from the centre: stops = [(pos, hex, alpha)]."""
    colours, alphas = [], []
    for pos, hex_, a in stops:
        colours += [pos] + rgba(hex_)[:3]
        alphas += [pos, a]
    return {"ty": "gf", "o": static(100), "r": 1, "t": 2, "s": static([0, 0]), "e": static([radius, 0]),
            "h": static(0), "a": static(0), "g": {"p": len(stops), "k": static(colours + alphas)}}


def path(points, closed=True):
    """points: [(x, y, in_x, in_y, out_x, out_y)] with tangents relative to the vertex."""
    return {"ty": "sh", "ks": static({
        "c": closed,
        "v": [[p[0], p[1]] for p in points],
        "i": [[p[2], p[3]] for p in points],
        "o": [[p[4], p[5]] for p in points],
    })}


def ellipse(w, h, p=(0, 0)):
    return {"ty": "el", "p": static(list(p)), "s": static([w, h]), "d": 1}


def group(name, items):
    return {"ty": "gr", "nm": name, "it": items + [transform()]}


def layer(ind, name, shapes, p, s=None, r=None, o=None):
    ks = {"o": o or static(100), "r": r or static(0), "p": static([p[0], p[1], 0]), "a": static([0, 0, 0]),
          "s": s or static([100, 100, 100])}
    return {"ddd": 0, "ind": ind, "ty": 4, "nm": name, "sr": 1, "ks": ks, "ao": 0, "shapes": shapes,
            "ip": 0, "op": FRAMES, "st": 0, "bm": 0}


def animation(name, layers):
    return {"v": "5.7.4", "fr": FPS, "ip": 0, "op": FRAMES, "w": SIZE, "h": SIZE, "nm": name, "ddd": 0,
            "assets": [], "layers": layers}


def diya():
    flame = path([(0, 0, 6, 0, -6, 0), (-7, -14, 0, 6, 0, -8), (1, -34, -3, 8, 3, 8), (7, -14, 0, -8, 0, 6)])
    flame_scale = animated([(0, [100, 100, 100]), (12, [92, 112, 100]), (24, [106, 94, 100]),
                            (38, [94, 110, 100]), (50, [104, 97, 100]), (60, [100, 100, 100])])
    flame_turn = animated([(0, [0]), (15, [-5]), (30, [3]), (45, [-3]), (60, [0])])
    glow_scale = animated([(0, [100, 100, 100]), (20, [116, 116, 100]), (40, [94, 94, 100]), (60, [100, 100, 100])])
    glow_alpha = animated([(0, [70]), (20, [100]), (40, [60]), (60, [70])])
    bowl = path([(-34, -6, 0, 0, 0, 20), (34, -6, 0, 20, 0, 0), (0, -2, 18, 0, -18, 0)])
    rim = path([(-34, -6, 0, 0, 10, 6), (34, -6, -10, 6, 0, 0), (0, -1, 18, 0, -18, 0)])
    dots = [group(f"dot{i}", [ellipse(4, 4, (i * 10, 6 - abs(i) * 1.5)), fill(rgba("#F59E0B"))]) for i in range(-2, 3)]
    return animation("diya", [
        layer(1, "flame", [group("flame", [flame, fill(rgba("#F59E0B"))]),
                           group("core", [path([(0, -2, 3, 0, -3, 0), (-3, -9, 0, 3, 0, -4), (0, -20, -1, 4, 1, 4),
                                                (3, -9, 0, -4, 0, 3)]), fill(rgba("#FEF3C7"))])],
              p=(78, 66), s=flame_scale, r=flame_turn),
        layer(2, "bowl", [group("rim", [rim, fill(rgba("#D97706"))]), *dots,
                          group("bowl", [bowl, fill(rgba("#7A1F3D"))])], p=(60, 86)),
        layer(3, "glow", [group("glow", [ellipse(76, 76), radial([(0, "#FCD34D", 0.75), (1, "#FCD34D", 0)], 38)])],
              p=(78, 52), s=glow_scale, o=glow_alpha),
    ])


def star_points(r_out, r_in, n=5):
    pts = []
    for k in range(2 * n):
        a = -math.pi / 2 + k * math.pi / n
        r = r_out if k % 2 == 0 else r_in
        pts.append((round(math.cos(a) * r, 2), round(math.sin(a) * r, 2), 0, 0, 0, 0))
    return pts


def twinkle(ind, p, delay):
    sparkle = path([(0, -9, 0, 0, 0, 0), (2, -2, 0, 0, 0, 0), (9, 0, 0, 0, 0, 0), (2, 2, 0, 0, 0, 0),
                    (0, 9, 0, 0, 0, 0), (-2, 2, 0, 0, 0, 0), (-9, 0, 0, 0, 0, 0), (-2, -2, 0, 0, 0, 0)])
    t = lambda f: (f + delay) % FRAMES
    frames = sorted([(0, [0, 0, 100])] + [(t(0), [0, 0, 100]), (t(10), [100, 100, 100]), (t(20), [0, 0, 100])]
                    + [(FRAMES, [0, 0, 100])])
    # keep strictly increasing times
    seen, uniq = set(), []
    for f in frames:
        if f[0] not in seen:
            seen.add(f[0])
            uniq.append(f)
    return layer(ind, f"twinkle{ind}", [group("t", [sparkle, fill(rgba("#FDE68A"))])], p=p, s=animated(uniq))


def star():
    pulse = animated([(0, [100, 100, 100]), (30, [112, 112, 100]), (60, [100, 100, 100])])
    turn = animated([(0, [-6]), (30, [6]), (60, [-6])])
    glow_alpha = animated([(0, [55]), (30, [100]), (60, [55])])
    return animation("star", [
        twinkle(1, (28, 34), 0),
        twinkle(2, (96, 84), 30),
        layer(3, "star", [group("shine", [path(star_points(14, 6)), fill(rgba("#FEF3C7"))]),
                          group("star", [path(star_points(32, 14)), fill(rgba("#D4AF37"))])],
              p=(60, 62), s=pulse, r=turn),
        layer(4, "glow", [group("glow", [ellipse(96, 96), radial([(0, "#FCD34D", 0.7), (1, "#FCD34D", 0)], 48)])],
              p=(60, 62), o=glow_alpha),
    ])


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else "build/festive"
    os.makedirs(out, exist_ok=True)
    for name, anim in (("diwali-diya.json", diya()), ("christmas-star.json", star())):
        data = json.dumps(anim, separators=(",", ":"))
        with open(os.path.join(out, name), "w") as f:
            f.write(data)
        print(f"wrote {out}/{name} ({len(data)} bytes)")


if __name__ == "__main__":
    main()
