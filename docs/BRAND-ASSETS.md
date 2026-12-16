# Brand assets — provenance and handling

- Source: `https://www.lowevpn.com` public homepage and `/lowe.css`, fetched 2026-12-08 during Phase 1.
- Files:
  - `apps/web/public/brand/lowe-mark.svg` — the exact inline SVG mark from the site header.
  - `apps/web/public/brand/lowe-mascot.svg` — the exact inline SVG mascot from the site hero.
- The only change made to either file is the addition of `xmlns="http://www.w3.org/2000/svg"` so the SVG is valid as a standalone file. **No path, coordinate, stroke, fill or colour was changed.**
- The wordmark is rendered as the text `Lowe VPN` beside the mark, matching the source page.
- Verbatim brand colours live in `apps/web/src/theme.ts` under `loweBrand` (light) and `productTheme` (dark). Both are copied from the original site's `lowe.css`; the logo SVGs are never recoloured.
- Two themes are provided: `dark` (default) reproduces the original site's dark-mode palette exactly — `#1F1D1B` paper, `#2A2724` cards, `#D9493F` seal red, `#F3EDE2` ink — as shown in the supplied reference screenshot. `brand` is the original light cream/red palette via the theme toggle. The red mark sits on a cream badge in both themes.
- The live LoweVPN site and hosting were not modified. Nothing was uploaded to it.
