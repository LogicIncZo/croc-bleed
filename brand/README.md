# croc-bleed brand kit

**croc-bleed** — a clean-room implementation of the croc v11 file-transfer protocol written
entirely in [Blood](https://github.com/anomalyco/blood). The identity borrows croc's
hand-drawn warmth and sharpens it into a terminal-native mark: a geometric crocodile
head in bone white, a croc-green lower jaw, and one crimson **blood drop** falling from
the teeth.

## Palette

| Token | Hex | Use |
| --- | --- | --- |
| Ink | `#0B0E11` | Primary background, tile fill |
| Charcoal | `#121821` → `#07090C` | Background gradients / banner |
| Bone | `#F5F0E6` | Wordmark "croc", croc head, light text on dark |
| Crimson | `#D7263D` | "blood" accent: drop, "-bleed", links, favicon border |
| Croc Green | `#1F9E8E` | Secondary accent: lower jaw, repo URL, success/status |
| Slate | `#8A94A6` | Tagline, secondary text |

Light-background use: Ink text on Bone `#F5F0E6` background, Crimson and Croc Green
accents unchanged. Never place Crimson on Croc Green directly.

## Typography

- **Wordmark / code:** `DejaVu Sans Mono` bold, tight tracking (`-3` to `-4`).
- **Tagline:** `DejaVu Sans Mono` regular, wide tracking, Slate.
- **Long-form / docs:** Inter (with system sans fallback).

## Files

| File | What it is |
| --- | --- |
| `mark.svg` | Square badge mark (croc head + blood drop), 512×512 |
| `favicon.svg` / `favicon-32.png` | Simplified 64×64 / 32×32 favicon |
| `apple-touch-icon.png` | 180×180 touch icon (dark tile) |
| `wordmark.svg` / `wordmark-light.svg` | `croc-bleed` wordmark + tagline for dark / light backgrounds |
| `logo.svg` / `logo.png` | Horizontal lockup for dark backgrounds: mark + bone wordmark, 1240×360 |
| `logo-light.svg` / `logo-light.png` | Horizontal lockup for light backgrounds: mark + ink wordmark |
| `og.svg` / `og.png` | 1200×630 social card with repo + site URL |
| `mark-512.png`, `mark-256.png`, `mark-128.png` | Raster mark sizes |

Regenerate PNGs: `bash brand/render.sh`

## Usage rules

- Clear space around the mark: at least half the width of the blood drop.
- Minimum mark size: 24 px (favicon uses the simplified 64-grid mark).
- Do not recolour the blood drop, add gradients to the wordmark, or stretch the lockup.
- The crocodile faces right; do not mirror it.
- Tagline: **"clean-room croc in pure Blood"** (lowercase `croc`, capital `B` in Blood).
- Project URL: `https://send.cashlessconsumer.in` · blog: `https://send.cashlessconsumer.in/blog/` · repo: `https://github.com/LogicIncZo/croc-bleed`

## CSS tokens

```css
:root {
  --croc-ink: #0b0e11;
  --croc-charcoal: #121821;
  --croc-bone: #f5f0e6;
  --croc-crimson: #d7263d;
  --croc-green: #1f9e8e;
  --croc-slate: #8a94a6;
  --croc-font-mono: "DejaVu Sans Mono", ui-monospace, SFMono-Regular, Menlo, monospace;
}
```
