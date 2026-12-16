// Colour tokens copied verbatim from lowevpn.com/lowe.css (fetched 2026-12-08).
// `productTheme` is the site's native dark-mode palette — the exact theme shown
// in the reference screenshot: #1F1D1B paper, #2A2724 cards, #D9493F seal red.
// `loweBrand` is the site's native light-mode palette. The logo SVGs are never
// recoloured in either theme.

export const loweBrand = {
  mark: '#AA3B2B',
  seal: '#C83B32',
  sealDeep: '#9C2B24',
  sealSoft: '#F8E2DE',
  paper: '#F7F2E9',
  paperDeep: '#EDE4D3',
  ink: '#292725',
  cream: '#FFFDF8',
  green: '#659878',
  jade: '#4E7D61',
  amber: '#D9A34C',
  amberSoft: '#F6E7C8',
} as const;

export const productTheme = {
  // Native dark palette from the original site's prefers-color-scheme block.
  paper: '#1F1D1B',
  paperDeep: '#282522',
  card: '#2A2724',
  line: '#3B3631',
  seal: '#D9493F',
  sealDeep: '#A8332B',
  sealSoft: '#3A2421',
  ink: '#F3EDE2',
  inkSoft: '#CFC6B8',
  muted: '#B5AC9E',
  amber: '#D9A34C',
  amberSoft: '#3A2F1C',
  good: '#8CC0A0',
  bad: '#F2867C',
  warn: '#F0C27A',
  // Names used by the app components, pointing at the same dark palette.
  bg: '#1F1D1B',
  bgDeep: '#282522',
  panel: 'rgba(42, 39, 36, 0.92)',
  panelSolid: '#2A2724',
  border: '#3B3631',
  accent: '#D9493F',
  accent2: '#A8332B',
  gold: '#D9A34C',
  text: '#F3EDE2',
  danger: '#F2867C',
  success: '#8CC0A0',
} as const;

export type ThemeName = 'dark' | 'brand';

export const themeVariables: Record<ThemeName, Record<string, string>> = {
  dark: {
    '--bg': productTheme.bg,
    '--bg-deep': productTheme.bgDeep,
    '--panel': productTheme.panel,
    '--panel-solid': productTheme.panelSolid,
    '--border': productTheme.border,
    '--accent': productTheme.accent,
    '--accent-2': productTheme.accent2,
    '--gold': productTheme.gold,
    '--text': productTheme.text,
    '--muted': productTheme.muted,
    '--brand-mark': loweBrand.mark,
  },
  brand: {
    '--bg': loweBrand.paper,
    '--bg-deep': loweBrand.paperDeep,
    '--panel': loweBrand.cream,
    '--panel-solid': loweBrand.cream,
    '--border': '#E7DDCB',
    '--accent': loweBrand.sealDeep,
    '--accent-2': loweBrand.jade,
    '--gold': loweBrand.amber,
    '--text': loweBrand.ink,
    '--muted': '#6B645B',
    '--brand-mark': loweBrand.mark,
  },
};
