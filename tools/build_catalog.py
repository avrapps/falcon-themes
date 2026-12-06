#!/usr/bin/env python3
"""
Builds the published store files from src/:

  src/store.json                 tiers, order, hidden flags (edit this to change a tier: no app release)
  src/themes/<id>/theme.json     the pack (same shape as the app's ThemeConfig)
  src/themes/<id>/<font files>   optional OFL font files, referenced by relative url

  ->  v1/themes/<id>/<version>/theme.json (+ local font files)
      v1/catalog.json            what the app reads (sha256, bytes, preview data, tier)
      latest.json                with --tag: the tag the app should read (see README)

Checks (any failure exits 1, nothing is written):
  - theme.json schema: required fields, enum values, #RRGGBB colours, store-only rules
  - fonts: OFL-1.1 only, sha256 present, absolute urls only on our jsDelivr folder,
    local font files match their sha256
  - size budget: pack folder <= 300 KB (theme.json + local fonts)
  - contrast: tools/contrast-check (same check as the app's ThemeContrast), unless --skip-contrast

  --check          rebuild in memory and fail if v1/ differs from what is committed (CI)
  --verify-fonts   download absolute font urls and check their sha256 (needs network)
  --tag TAG        record TAG as catalog "ref" and write latest.json pointing at it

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
        if entry.get("type", "theme") != "theme":
            errors.append(f"{tid}: only type 'theme' is supported (textures come in phase 2)")
            continue
        tier = entry.get("tier", "PRO")
        if tier not in TIERS:
            errors.append(f"{tid}: tier must be one of {sorted(TIERS)}")
        tdir = os.path.join(SRC, "themes", tid)
        tpath = os.path.join(tdir, "theme.json")
        if not os.path.exists(tpath):
            errors.append(f"{tid}: {tpath} missing")
            continue
        raw, theme = load_json(tpath)
        validate_theme(tid, theme, errors)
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
