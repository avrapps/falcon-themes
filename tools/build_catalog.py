#!/usr/bin/env python3
"""
Builds the published store files from src/:

  src/store.json                 tiers, order, hidden flags (edit this to change a tier: no app release)
  src/themes/<id>/theme.json     the pack (same shape as the app's ThemeConfig)
  src/themes/<id>/<font files>   optional OFL font files, referenced by relative url
  src/themes/<id>/assets/…       optional decoration files (header art, pattern tile, Lottie JSON),
                                 listed in theme.json "assets" with sha256 and bytes
  src/textures/<id>/texture.json page texture: text colour, dark flag, default strength, tile size
  src/textures/<id>/tile.webp    512 x 512 seamless tile (tools/make_textures.py)

  ->  v1/themes/<id>/<version>/theme.json (+ local font files)
      v1/textures/<id>/<version>/tile.webp
      v1/catalog.json            what the app reads (sha256, bytes, preview data, tier, texture stats)
      latest.json                with --tag: the tag the app should read (see README)

Checks (any failure exits 1, nothing is written):
  - theme.json schema: required fields, enum values, #RRGGBB colours, store-only rules
  - fonts: OFL-1.1 only, sha256 present, absolute urls only on our jsDelivr folder,
    local font files match their sha256
  - size budget: pack folder <= 300 KB (theme.json + local fonts + assets), Lottie <= 60 KB
  - decorations (spec §5): appBackground / header / effect enums and ranges, every referenced file
    listed in "assets", asset sha256 and bytes match the file (fix with --update-assets)
  - contrast: tools/contrast-check (same check as the app's ThemeContrast), unless --skip-contrast
  - textures (spec §6.4/6.5): 512 x 512, <= 80 KB, seamless edges, body text >= 7:1 against the
    mean and >= 4.5:1 against the worst 5th/95th percentile luminance (needs `dwebp`)

  --check          rebuild in memory and fail if v1/ differs from what is committed (CI)
  --verify-fonts   download absolute font urls and check their sha256 (needs network)
  --tag TAG        record TAG as catalog "ref" and write latest.json pointing at it
  --update-assets  rewrite the sha256 / bytes of every listed asset in src/themes/*/theme.json first

Standard library only.
"""

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "src")
OUT = os.path.join(ROOT, "v1")
SCHEMA_VERSION = 1
PACK_BUDGET = 300 * 1024
TRUSTED_PREFIX = "https://cdn.jsdelivr.net/gh/avrapps/"

HEX = re.compile(r"^#([0-9A-Fa-f]{6}|[0-9A-Fa-f]{8})$")
SHA = re.compile(r"^[0-9a-f]{64}$")
ID = re.compile(r"^[a-z0-9][a-z0-9.-]*$")
CATEGORIES = {"STANDARD", "FESTIVE", "ACCESSIBILITY"}
SCHEME_STYLES = {"TONAL_SPOT", "NEUTRAL", "VIBRANT", "EXPRESSIVE", "FIDELITY", "CONTENT", "MONOCHROME"}
SHAPES = {"SHARP", "ROUNDED", "SOFT"}
SURFACES = {"SHADOW", "TONAL", "OUTLINED"}
TIERS = {"FREE", "PRO", "PREMIUM"}
TEXTURE_BUDGET = 80 * 1024
LOTTIE_BUDGET = 60 * 1024
ASSET_PATH = re.compile(r"^[a-z0-9][a-z0-9_./-]*$")
ASSET_EXT = {"webp", "png", "json"}
BACKGROUND_TYPES = {"SOLID", "GRADIENT", "PATTERN"}
EFFECT_TYPES = {"SNOW", "SPARKLE", "GLOW", "FLOAT_UP", "FALL", "BURST"}
EFFECT_AREAS = {"HEADER", "HOME"}
PARTICLE_SHAPES = {"DOT", "STAR", "ASSET"}
EFFECT_TRIGGERS = {"APPLY", "APP_OPEN", "ALWAYS_ON_HOME"}
TEXTURE_SIZE = 512
ROLES = {
    "primary", "onPrimary", "primaryContainer", "onPrimaryContainer", "inversePrimary",
    "secondary", "onSecondary", "secondaryContainer", "onSecondaryContainer",
    "tertiary", "onTertiary", "tertiaryContainer", "onTertiaryContainer",
    "background", "onBackground", "surface", "onSurface", "surfaceVariant", "onSurfaceVariant",
    "surfaceTint", "inverseSurface", "inverseOnSurface", "error", "onError", "errorContainer",
    "onErrorContainer", "outline", "outlineVariant", "scrim", "surfaceBright", "surfaceDim",
    "surfaceContainer", "surfaceContainerHigh", "surfaceContainerHighest", "surfaceContainerLow",
    "surfaceContainerLowest", "success", "onSuccess", "successContainer", "onSuccessContainer",
    "warning", "onWarning", "warningContainer", "onWarningContainer", "info", "onInfo",
    "infoContainer", "onInfoContainer", "appBackground", "topBar", "onTopBar", "viewerBackdrop",
}


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def load_json(path):
    with open(path, "rb") as f:
        raw = f.read()
    return raw, json.loads(raw.decode("utf-8"))


def validate_theme(tid, theme, errors):
    def err(msg):
        errors.append(f"{tid}: {msg}")

    if theme.get("id") != tid:
        err(f"id '{theme.get('id')}' must match its folder")
    if not isinstance(theme.get("version"), int) or theme["version"] < 1:
        err("version must be an int >= 1")
    names = theme.get("names") or {}
    if not names.get("en"):
        err('names.en is required')
    if theme.get("category", "STANDARD") not in CATEGORIES:
        err(f"category must be one of {sorted(CATEGORIES)}")
    if theme.get("schemeStyle", "TONAL_SPOT") not in SCHEME_STYLES:
        err(f"schemeStyle must be one of {sorted(SCHEME_STYLES)}")
    if theme.get("shape", "ROUNDED") not in SHAPES:
        err(f"shape must be one of {sorted(SHAPES)}")
    if theme.get("surfaces", "SHADOW") not in SURFACES:
        err(f"surfaces must be one of {sorted(SURFACES)}")
    if not theme.get("supportsLight", True) and not theme.get("supportsDark", True):
        err("a theme must support light or dark")
    for flag in ("allowsAccent", "usesSystemDynamicColor", "nameKey"):
        if theme.get(flag):
            err(f"{flag} is for built-in themes only")
    seeds = theme.get("seeds") or {}
    if "primary" not in seeds:
        err("seeds.primary is required")
    for k, v in seeds.items():
        if not HEX.match(str(v)):
            err(f"seeds.{k} '{v}' is not #RRGGBB")
    for key in ("lightOverrides", "darkOverrides"):
        for role, v in (theme.get(key) or {}).items():
            if role not in ROLES:
                err(f"{key}.{role} is not a known colour role")
            if not HEX.match(str(v)):
                err(f"{key}.{role} '{v}' is not #RRGGBB")
    font = theme.get("font")
    if font:
        if font.get("license", "OFL-1.1") != "OFL-1.1":
            err("font.license must be OFL-1.1")
        if not font.get("family"):
            err("font.family is required")
        if not font.get("files"):
            err("font.files is empty")
        for f in font.get("files", []):
            if not SHA.match(str(f.get("sha256", ""))):
                err(f"font file {f.get('url')} needs a lowercase sha256")
            url = str(f.get("url", ""))
            if url.startswith("http") and not url.startswith(TRUSTED_PREFIX):
                err(f"font url must be under {TRUSTED_PREFIX}: {url}")


def validate_decorations(tid, theme, errors):
    """Same rules as the app's ThemePackValidator.checkDecorations (spec §5, §8)."""
    def err(msg):
        errors.append(f"{tid}: {msg}")

    assets = theme.get("assets") or []
    paths = [a.get("path", "") for a in assets]
    if len(set(paths)) != len(paths):
        err("duplicate asset path")
    for a in assets:
        path = a.get("path", "")
        if not ASSET_PATH.match(path) or ".." in path:
            err(f"asset path not allowed: {path}")
        if path.rsplit(".", 1)[-1] not in ASSET_EXT:
            err(f"asset type not allowed: {path}")
        if not SHA.match(str(a.get("sha256", ""))):
            err(f"asset {path} needs a lowercase sha256 (run with --update-assets)")
    by_path = {a.get("path"): a for a in assets}

    def image(path, what):
        if path is None:
            return
        if path not in by_path:
            err(f"{what} {path} is not listed in assets")
        elif path.endswith(".json"):
            err(f"{what} {path} is not an image")

    def colours(what, stops):
        if stops and not 2 <= len(stops) <= 4:
            err(f"{what} needs 2-4 colours")
        for c in stops:
            if not HEX.match(str(c)):
                err(f"{what} '{c}' is not #RRGGBB")

    bg = theme.get("appBackground")
    if bg:
        if bg.get("type", "SOLID") not in BACKGROUND_TYPES:
            err(f"appBackground.type must be one of {sorted(BACKGROUND_TYPES)}")
        colours("appBackground.lightColors", bg.get("lightColors", []))
        colours("appBackground.darkColors", bg.get("darkColors", []))
        image(bg.get("pattern"), "appBackground.pattern")
        image(bg.get("darkPattern"), "appBackground.darkPattern")
        if bg.get("type") == "PATTERN" and not bg.get("pattern"):
            err("PATTERN background needs a pattern")
        if not 0 <= bg.get("opacity", 0.08) <= 0.25:
            err("appBackground.opacity must be 0..0.25")
        if not 16 <= bg.get("tileDp", 160) <= 1024:
            err("appBackground.tileDp must be 16..1024")
    header = theme.get("header")
    if header:
        colours("header.lightColors", header.get("lightColors", []))
        colours("header.darkColors", header.get("darkColors", []))
        image(header.get("image"), "header.image")
        image(header.get("darkImage"), "header.darkImage")
        lottie = header.get("lottie")
        if lottie:
            if lottie not in by_path:
                err(f"header.lottie {lottie} is not listed in assets")
            elif not lottie.endswith(".json"):
                err("header.lottie must be a .json file")
        if not 64 <= header.get("heightDp", 112) <= 180:
            err("header.heightDp must be 64..180")
        if not 1 <= header.get("lottieLoops", 2) <= 5:
            err("header.lottieLoops must be 1..5")
    effect = theme.get("effect")
    if effect:
        if effect.get("type") not in EFFECT_TYPES:
            err(f"effect.type must be one of {sorted(EFFECT_TYPES)}")
        if effect.get("area", "HEADER") not in EFFECT_AREAS:
            err(f"effect.area must be one of {sorted(EFFECT_AREAS)}")
        if effect.get("shape", "DOT") not in PARTICLE_SHAPES:
            err(f"effect.shape must be one of {sorted(PARTICLE_SHAPES)}")
        if effect.get("trigger", "APP_OPEN") not in EFFECT_TRIGGERS:
            err(f"effect.trigger must be one of {sorted(EFFECT_TRIGGERS)}")
        if not 1 <= effect.get("density", 18) <= 30:
            err("effect.density must be 1..30 (the app caps it at 30)")
        if not 0.2 <= effect.get("speed", 0.6) <= 1.5:
            err("effect.speed must be 0.2..1.5")
        if not 0 <= effect.get("opacity", 0.8) <= 1:
            err("effect.opacity must be 0..1")
        duration = effect.get("durationSec", 8)
        if not 0 <= duration <= 30 or (duration == 0 and effect.get("trigger") != "ALWAYS_ON_HOME"):
            err("effect.durationSec must be 1..30 (0 = loop, ALWAYS_ON_HOME only)")
        for c in effect.get("colors", []):
            if not HEX.match(str(c)):
                err(f"effect.colors '{c}' is not #RRGGBB")
        if effect.get("shape") == "ASSET":
            if not effect.get("asset"):
                err("ASSET particles need an asset")
            image(effect.get("asset"), "effect.asset")


def update_assets(tpath, tdir):
    """Rewrites sha256 / bytes of the listed assets from the files on disk (keeps the file's layout)."""
    with open(tpath, encoding="utf-8") as f:
        text = f.read()
    theme = json.loads(text)
    for a in theme.get("assets", []):
        local = os.path.join(tdir, a["path"])
        if not os.path.exists(local):
            continue
        with open(local, "rb") as fh:
            data = fh.read()
        a["sha256"], a["bytes"] = sha256(data), len(data)
    if theme.get("assets"):
        with open(tpath, "w", encoding="utf-8") as f:
            f.write(json.dumps(theme, indent=2, ensure_ascii=False) + "\n")


def rel_lum(rgb):
    def ch(c):
        c = c / 255.0
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = rgb
    return 0.2126 * ch(r) + 0.7152 * ch(g) + 0.0722 * ch(b)


def ratio(a, b):
    hi, lo = max(a, b), min(a, b)
    return (hi + 0.05) / (lo + 0.05)


def decode_webp(path):
    """(width, height, [(r,g,b)...]) via dwebp -ppm."""
    data = subprocess.run(["dwebp", "-quiet", path, "-ppm", "-o", "-"], capture_output=True, check=True).stdout
    magic, dims, maxval, pixels = data.split(b"\n", 3)
    w, h = map(int, dims.split())
    px = [(pixels[i], pixels[i + 1], pixels[i + 2]) for i in range(0, w * h * 3, 3)]
    return w, h, px


def texture_stats(tid, path, tex, errors):
    w, h, px = decode_webp(path)
    if (w, h) != (TEXTURE_SIZE, TEXTURE_SIZE):
        errors.append(f"{tid}: tile is {w}x{h}, must be {TEXTURE_SIZE}x{TEXTURE_SIZE}")
        return None
    n = len(px)
    mean_rgb = tuple(round(sum(p[i] for p in px) / n) for i in range(3))
    lums = sorted(rel_lum(p) for p in px)
    p5, p95 = lums[n * 5 // 100], lums[n * 95 // 100]
    mean_l = rel_lum(mean_rgb)
    # Seamless: the jump across the wrap edge must look like any other neighbouring pair.
    def diff(a, b):
        return sum(abs(a[i] - b[i]) for i in range(3))
    inner = sum(diff(px[y * w + x], px[y * w + x + 1]) for y in range(h) for x in range(0, w - 1, 7)) / (h * len(range(0, w - 1, 7)))
    edge_x = sum(diff(px[y * w + w - 1], px[y * w]) for y in range(h)) / h
    edge_y = sum(diff(px[(h - 1) * w + x], px[x]) for x in range(w)) / w
    if max(edge_x, edge_y) > inner * 2.5 + 3:
        errors.append(f"{tid}: not seamless (edge step {max(edge_x, edge_y):.1f} vs {inner:.1f} inside)")
    text = tuple(int(tex["textColor"][i:i + 2], 16) for i in (1, 3, 5))
    tl = rel_lum(text)
    worst = p5 if not tex.get("dark", False) else p95
    r_mean, r_worst = ratio(tl, mean_l), ratio(tl, worst)
    if r_mean < 7.0 or r_worst < 4.5:
        errors.append(f"{tid}: text contrast {r_mean:.2f}:1 on mean (needs 7), {r_worst:.2f}:1 on worst (needs 4.5)")
    print(f"OK   {tid}: mean #{mean_rgb[0]:02X}{mean_rgb[1]:02X}{mean_rgb[2]:02X}, text {r_mean:.1f}:1 / {r_worst:.1f}:1")
    return {
        "mean": "#%02X%02X%02X" % mean_rgb,
        "meanLuminance": round(mean_l, 4),
        "p5Luminance": round(p5, 4),
        "p95Luminance": round(p95, 4),
    }


def build_texture(tid, entry, tier, files, errors):
    tdir = os.path.join(SRC, "textures", tid)
    tpath = os.path.join(tdir, "texture.json")
    if not os.path.exists(tpath):
        errors.append(f"{tid}: {tpath} missing")
        return None
    _, tex = load_json(tpath)
    if tex.get("id") != tid:
        errors.append(f"{tid}: texture.json id must be '{tid}'")
    if not HEX.match(tex.get("textColor", "")):
        errors.append(f"{tid}: textColor must be #RRGGBB")
        return None
    strength = tex.get("defaultStrength", 60)
    if not isinstance(strength, int) or not 0 <= strength <= 100:
        errors.append(f"{tid}: defaultStrength must be 0..100")
    if not tex.get("names", {}).get("en"):
        errors.append(f"{tid}: names.en is required")
    image = os.path.join(tdir, tex.get("image", "tile.webp"))
    if not os.path.exists(image):
        errors.append(f"{tid}: {image} missing")
        return None
    with open(image, "rb") as fh:
        data = fh.read()
    if len(data) > TEXTURE_BUDGET:
        errors.append(f"{tid}: tile is {len(data)} bytes, budget {TEXTURE_BUDGET}")
    stats = texture_stats(tid, image, tex, errors)
    if stats is None:
        return None
    version = tex.get("version", 1)
    rel = f"textures/{tid}/{version}/tile.webp"
    files[rel] = data
    item = {
        "id": tid,
        "type": "texture",
        "category": "STANDARD",
        "version": version,
        "tier": tier,
        "names": tex["names"],
        "pack": {"url": rel, "sha256": sha256(data), "bytes": len(data)},
        "texture": {
            "dark": bool(tex.get("dark", False)),
            "textColor": tex["textColor"].upper(),
            "defaultStrength": strength,
            "tileDp": int(tex.get("tileDp", 256)),
            **stats,
        },
        "hidden": bool(entry.get("hidden", False)),
        "order": int(entry.get("order", 0)),
    }
    if tex.get("minAppVersion"):
        item["minAppVersion"] = tex["minAppVersion"]
    return item


def build(args):
    errors = []
    raw_store, store = load_json(os.path.join(SRC, "store.json"))
    if store.get("schemaVersion") != SCHEMA_VERSION:
        errors.append(f"store.json schemaVersion must be {SCHEMA_VERSION}")
    seen = set()
    files = {}  # relative path under v1/ -> bytes
    items = []
    theme_paths = []
    for entry in store.get("items", []):
        tid = entry.get("id", "")
        if not ID.match(tid) or tid in seen:
            errors.append(f"store.json: bad or duplicate id '{tid}'")
            continue
        seen.add(tid)
        kind = entry.get("type", "theme")
        tier = entry.get("tier", "PRO")
        if tier not in TIERS:
            errors.append(f"{tid}: tier must be one of {sorted(TIERS)}")
        if kind == "texture":
            item = build_texture(tid, entry, tier, files, errors)
            if item:
                items.append(item)
            continue
        if kind != "theme":
            errors.append(f"{tid}: type must be 'theme' or 'texture'")
            continue
        tdir = os.path.join(SRC, "themes", tid)
        tpath = os.path.join(tdir, "theme.json")
        if not os.path.exists(tpath):
            errors.append(f"{tid}: {tpath} missing")
            continue
        if args.update_assets:
            update_assets(tpath, tdir)
        raw, theme = load_json(tpath)
        validate_theme(tid, theme, errors)
        validate_decorations(tid, theme, errors)
        if theme.get("category") == "FESTIVE" and tier != "PREMIUM":
            errors.append(f"{tid}: festive themes are PREMIUM (decided 2026-12-06)")
        theme_paths.append(tpath)
        version = theme.get("version", 1)
        pack_dir = f"themes/{tid}/{version}"
        pack_bytes = len(raw)
        font_bytes = 0
        for f in (theme.get("font") or {}).get("files", []):
            url = f.get("url", "")
            if url.startswith("http"):
                font_bytes += int(f.get("bytes", 0))
                continue
            local = os.path.join(tdir, url)
            if not os.path.exists(local):
                errors.append(f"{tid}: font file {url} missing")
                continue
            with open(local, "rb") as fh:
                data = fh.read()
            if sha256(data) != f.get("sha256"):
                errors.append(f"{tid}: {url} sha256 does not match theme.json")
            files[f"{pack_dir}/{url}"] = data
            pack_bytes += len(data)
            font_bytes += len(data)
        asset_bytes = 0
        for a in theme.get("assets", []):
            local = os.path.join(tdir, a.get("path", ""))
            if not os.path.exists(local):
                errors.append(f"{tid}: asset {a.get('path')} missing")
                continue
            with open(local, "rb") as fh:
                data = fh.read()
            if sha256(data) != a.get("sha256") or len(data) != a.get("bytes"):
                errors.append(f"{tid}: {a.get('path')} sha256/bytes do not match theme.json (run with --update-assets)")
            if a.get("path", "").endswith(".json"):
                if len(data) > LOTTIE_BUDGET:
                    errors.append(f"{tid}: {a['path']} is {len(data)} bytes, Lottie budget {LOTTIE_BUDGET}")
                try:
                    anim = json.loads(data)
                    if not all(k in anim for k in ("v", "fr", "ip", "op", "w", "h", "layers")):
                        errors.append(f"{tid}: {a['path']} is not a Lottie animation")
                    if anim.get("assets"):
                        errors.append(f"{tid}: {a['path']} must not embed images or precomps")
                except ValueError:
                    errors.append(f"{tid}: {a['path']} is not valid JSON")
            files[f"{pack_dir}/{a['path']}"] = data
            pack_bytes += len(data)
            asset_bytes += len(data)
        if pack_bytes > PACK_BUDGET:
            errors.append(f"{tid}: pack is {pack_bytes} bytes, budget {PACK_BUDGET}")
        files[f"{pack_dir}/theme.json"] = raw
        preview = {
            "seeds": theme["seeds"],
            "schemeStyle": theme.get("schemeStyle", "TONAL_SPOT"),
            "shape": theme.get("shape", "ROUNDED"),
            "surfaces": theme.get("surfaces", "SHADOW"),
            "lightOverrides": theme.get("lightOverrides", {}),
            "darkOverrides": theme.get("darkOverrides", {}),
            "supportsLight": theme.get("supportsLight", True),
            "supportsDark": theme.get("supportsDark", True),
        }
        if theme.get("font"):
            preview["fontFamily"] = theme["font"]["family"]
        # Gradients only, so store cards look like the theme before the pack is downloaded.
        if theme.get("header"):
            h = theme["header"]
            preview["header"] = {k: h[k] for k in ("lightColors", "darkColors") if h.get(k)}
        if theme.get("appBackground", {}).get("lightColors") or theme.get("appBackground", {}).get("darkColors"):
            b = theme["appBackground"]
            preview["appBackground"] = {"type": "GRADIENT", **{k: b[k] for k in ("lightColors", "darkColors") if b.get(k)}}
        item = {
            "id": tid,
            "type": "theme",
            "category": theme.get("category", "STANDARD"),
            "version": version,
            "tier": tier,
            "names": theme["names"],
            "preview": preview,
            "pack": {
                "url": f"{pack_dir}/theme.json",
                "sha256": sha256(raw),
                "bytes": len(raw),
                "fontBytes": font_bytes,
                **({"assetBytes": asset_bytes} if asset_bytes else {}),
            },
            "hidden": bool(entry.get("hidden", False)),
            "order": int(entry.get("order", 0)),
        }
        if theme.get("minAppVersion"):
            item["minAppVersion"] = theme["minAppVersion"]
        items.append(item)

    if args.verify_fonts:
        for tpath in theme_paths:
            _, theme = load_json(tpath)
            for f in (theme.get("font") or {}).get("files", []):
                url = f.get("url", "")
                if not url.startswith("http"):
                    continue
                with urllib.request.urlopen(url, timeout=60) as r:
                    data = r.read()
                if sha256(data) != f.get("sha256"):
                    errors.append(f"{theme['id']}: {url} sha256 does not match")

    if not args.skip_contrast and theme_paths:
        gradlew = os.path.join(ROOT, "tools", "contrast-check", "gradlew")
        cmd = [gradlew, "-q", "-p", os.path.join(ROOT, "tools", "contrast-check"), "run",
               "--args=" + " ".join(theme_paths)]
        result = subprocess.run(cmd, capture_output=True, text=True)
        print(result.stdout.strip())
        if result.returncode != 0:
            errors.append("contrast check failed (see above)")

    if errors:
        print("\n".join("ERROR " + e for e in errors), file=sys.stderr)
        sys.exit(1)

    items.sort(key=lambda i: i["order"])
    catalog = {"schemaVersion": SCHEMA_VERSION}
    if args.tag:
        catalog["ref"] = args.tag
    elif os.path.exists(os.path.join(OUT, "catalog.json")):
        _, old = load_json(os.path.join(OUT, "catalog.json"))
        if old.get("ref"):
            catalog["ref"] = old["ref"]
    catalog["items"] = items
    files["catalog.json"] = (json.dumps(catalog, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    return files


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--check", action="store_true")
    p.add_argument("--verify-fonts", action="store_true")
    p.add_argument("--skip-contrast", action="store_true")
    p.add_argument("--tag")
    p.add_argument("--update-assets", action="store_true")
    args = p.parse_args()
    files = build(args)

    if args.check:
        stale = []
        for rel, data in files.items():
            path = os.path.join(OUT, rel)
            if not os.path.exists(path) or open(path, "rb").read() != data:
                stale.append(rel)
        existing = set()
        for d, _, names in os.walk(OUT):
            for n in names:
                existing.add(os.path.relpath(os.path.join(d, n), OUT).replace(os.sep, "/"))
        stale += sorted(existing - set(files))
        if stale:
            print("v1/ is out of date; run tools/build_catalog.py and commit:\n  " + "\n  ".join(stale), file=sys.stderr)
            sys.exit(1)
        print(f"OK: v1/ is up to date ({len(files)} files)")
        return

    if os.path.isdir(OUT):
        shutil.rmtree(OUT)
    for rel, data in files.items():
        path = os.path.join(OUT, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(data)
    if args.tag:
        with open(os.path.join(ROOT, "latest.json"), "w") as f:
            f.write(json.dumps({"schemaVersion": SCHEMA_VERSION, "ref": args.tag}) + "\n")
    print(f"Wrote {len(files)} files to v1/" + (f", latest.json -> {args.tag}" if args.tag else ""))


if __name__ == "__main__":
    main()
