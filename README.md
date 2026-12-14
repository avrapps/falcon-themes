# falcon-themes

Theme store content for Falcon PDF (Android, iOS, desktop). The app reads it through
[jsDelivr](https://www.jsdelivr.com/), like `falcon-pdf-fonts`: no backend.

Spec: `PDFViewer/docs/tasks/app-themes-requirements.md` §4. App side:
`libs/falcon-common-helpers/.../commons/theming/store/` (`ThemeStore`, `ThemePackValidator`).

## Layout

| Path | What |
|---|---|
| `src/store.json` | Store config: **tier** (`FREE` / `PRO` / `PREMIUM`), `order`, `hidden`, per theme id. Changing a tier never needs a new pack or an app release. Festive themes are `PREMIUM`; other store themes `PRO`. |
| `src/themes/<id>/theme.json` | The pack: same shape as the app's `ThemeConfig` (seeds, scheme style, overrides, shape, surfaces, font…). Unknown fields are ignored by older apps. |
| `v1/catalog.json` | **Built.** What the app reads: tier, names, preview data, pack url + sha256 + size. |
| `v1/themes/<id>/<version>/theme.json` | **Built.** Copies of the packs, one folder per version. |
| `latest.json` | The tag the app reads (`{"schemaVersion":1,"ref":"v1-YYYY.MM.DD"}`). Read from `main` through GitHub raw (short cache), so changes reach users within minutes to a day. |
| `tools/build_catalog.py` | Builds `v1/` from `src/` and runs every check. |
| `tools/contrast-check/` | The app's WCAG contrast check (port of `ThemeContrast`), run by the build script. |
| `src/textures/<id>/texture.json` + `tile.webp` | Page texture (Phase 2): dark flag, e-book text colour, default strength, tile size in dp. The tile is 512 × 512, seamless. |
| `tools/make_textures.py` | Generates the first four tiles (own work, procedural): `python3 tools/make_textures.py --preview` (needs `cwebp`; previews tiled 3 × 3 in `build/`). |
| `v1/textures/<id>/<version>/tile.webp` | **Built.** Published tiles. The catalog entry carries the mean colour and 5th / 95th percentile luminance. |
| `src/themes/<id>/assets/…` | Decoration files of a theme (Phase 3): header art, pattern tiles (WebP), Lottie JSON. Listed in `theme.json` `assets` with `sha256` and `bytes`; copied next to the built `theme.json`. |
| `tools/festive/` | Generates the festive art (own work, drawn from code): `MakeFestiveArt.java` (header strips, pattern tiles), `make_lottie.py` (Lottie headers), `make_festive.sh` (both, then WebP into `src/themes/*/assets`). |

The app never applies a Pro or Premium theme without checking the user's plan; packs are public files.
Themes have no dates or time ranges.

## Adding or changing a theme

1. Edit `src/themes/<id>/theme.json` (bump `version` for any change to a published pack) and add the id to
   `src/store.json` with its tier.
2. Fonts (optional, §4.5): OFL-1.1 only. Either a file next to `theme.json` (`"url": "MyFont-Regular.ttf"`,
   counted in the 300 KB budget) or a face already in `falcon-pdf-fonts` (absolute jsDelivr url). Every file
   needs its `sha256`. If a font fails to download or verify, the app uses the system font.
3. Build and check:

   ```bash
   python3 tools/build_catalog.py --verify-fonts
   ```

   Checks: schema, colours, store-only rules (no accent / system colours), OFL fonts on our CDN, pack ≤ 300 KB,
   and contrast in light and dark (text ≥ 4.5:1, icons and outlines ≥ 3:1, accessibility themes ≥ 7:1).
   The app runs the same contrast check again when it loads a pack and never offers one that fails.
4. Record any asset source in `LICENSES.md`.

## Decorations: header, background, effect (Phase 3, spec §5)

Any theme can carry these; festive ("special" in the app) themes do. Since 2026-12-14 the app draws the
header as a gradient only: `image`, `darkImage`, `lottie`, `lottieLoops`, `lottieStillProgress` and `heightDp`
are ignored, so new packs leave them out. All of it is data in `theme.json`:

```json
"appBackground": { "type": "PATTERN", "pattern": "assets/pattern.webp", "darkPattern": "assets/pattern-dark.webp",
                   "opacity": 0.07, "tileDp": 140 },
"header": { "lightColors": ["#FFE7C2", "#FFD7A8"], "darkColors": ["#3B0F23", "#2B1418"],
            "image": "assets/header.webp", "lottie": "assets/diya.json",
            "lottieLoops": 3, "lottieStillProgress": 0.25, "heightDp": 120 },
"effect": { "type": "SPARKLE", "area": "HEADER", "density": 16, "colors": ["#F59E0B"], "shape": "STAR",
            "speed": 0.7, "opacity": 0.9, "trigger": "APP_OPEN", "durationSec": 8 },
"assets": [ { "path": "assets/header.webp", "sha256": "…", "bytes": 14048 } ]
```

- `appBackground.type`: `SOLID` | `GRADIENT` (2–4 `lightColors` / `darkColors`, top to bottom) | `PATTERN`
  (seamless tile, drawn at `tileDp`, `opacity` ≤ 0.25 so text stays readable).
- `header`: the band behind Home's title. Gradient left to right (2–4 colours); the title is drawn in the
  `onTopBar` role, which must reach 4.5:1 on every gradient colour (checked here and in the app).
  `image` is a wide transparent strip (1200 × 240 works) cropped to the band and anchored at the bottom:
  keep the top-left (title), top-right (toolbar) and bottom-right (Lottie, 56 dp) clear and the art in the
  lower half. `lottie` is a Lottie JSON ≤ 60 KB, no embedded images; it plays `lottieLoops` times (1–5) and
  shows the `lottieStillProgress` frame when animations are off.
- `effect.type`: `SNOW`, `SPARKLE`, `GLOW`, `FLOAT_UP`, `FALL`, `BURST`; `area` `HEADER` | `HOME` (faint,
  behind Home); `shape` `DOT` | `STAR` | `ASSET` (with `asset`); `trigger` `APPLY` | `APP_OPEN` |
  `ALWAYS_ON_HOME`; `durationSec` 1–30, or 0 to loop (only with `ALWAYS_ON_HOME`). The app caps particles
  at 30, stops on the first scroll, and turns effects off for reduce motion, battery saver, High contrast
  and its "Theme animations" setting.
- Every file referenced above must be listed in `assets` (lowercase path, `.webp` / `.png` / `.json`).
  `python3 tools/build_catalog.py --update-assets` fills in `sha256` and `bytes` from the files. A file that
  fails to download or verify in the app is simply not drawn; the theme still applies.
- The catalog preview gets the header and background **gradients** (no files), so store cards look like the
  theme before download.
- Festive art: own work or CC0 only (recorded in `LICENSES.md`); objects and patterns (lamps, lanterns,
  stars), no religious figures. Regenerate ours with `tools/festive/make_festive.sh`.

## Adding or changing a texture

1. Put a 512 × 512 seamless tile at `src/textures/<id>/tile.webp` (WebP, ≤ 80 KB, target 20–60 KB)
   and a `texture.json` next to it (`id`, `version`, `names`, `dark`, `textColor`, `defaultStrength`, `tileDp`).
   Ids start with `texture-` so they never clash with a theme id. Add the id to `src/store.json` with `"type": "texture"`.
2. `python3 tools/build_catalog.py` checks size, seamless edges and the contrast guard (text ≥ 7:1 on the mean,
   ≥ 4.5:1 on the 5th / 95th percentile); flatten the tile if it fails. Needs `dwebp`.
3. Record the source in `LICENSES.md` (CC0 photos: source URL and what was changed).

## Publishing

```bash
python3 tools/build_catalog.py --verify-fonts --tag v1-YYYY.MM.DD   # writes v1/ and latest.json
git add -A src v1 latest.json tools && git commit -m "themes: …"
git tag v1-YYYY.MM.DD && git push origin main v1-YYYY.MM.DD
```

jsDelivr caches a tag for good, so never move a tag: publish a new one. CI (`.github/workflows/check.yml`)
runs `build_catalog.py --check --verify-fonts` on every push and pull request.

## Themes

| Id | Tier | Look |
|---|---|---|
| `paper` | Pro | Terracotta on cream, soft corners, outlined cards, Liberation Serif, light and dark |
| `midnight` | Pro | Periwinkle and teal on navy, rounded, tonal surfaces, dark only |
| `forest` | Pro | Moss and amber on sage, soft corners, tonal surfaces, light and dark |
| `graphite` | Pro | Ink blue on cool grey, sharp corners, outlined cards, light and dark |
| `diwali` ("Rangoli") | Premium (festive) | Deep marigold and maroon on cream, soft corners; rangoli pattern, gradient header, gold sparkles |
| `christmas` ("Evergreen") | Premium (festive) | Pine green and berry red, rounded, shadows; snowflake pattern, gradient header, light snowfall |

## Textures

| Id | Tier | Look | Text (e-book) | Default strength |
|---|---|---|---|---|
| `texture-paper` | Pro | Cream paper with fine fibres | `#1F1B16` | 60% |
| `texture-parchment` | Pro | Warm mottled parchment | `#3B2F2F` | 60% |
| `texture-linen` | Pro | Cream woven linen | `#24211C` | 50% |
| `texture-slate` | Pro | Dark slate stone (dark) | `#D8D4CC` | 60% |
