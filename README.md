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

## Publishing

```bash
python3 tools/build_catalog.py --verify-fonts --tag v1-2026.12.06   # writes v1/ and latest.json
git commit -am "themes: …" && git tag v1-2026.12.06 && git push origin main v1-2026.12.06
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
