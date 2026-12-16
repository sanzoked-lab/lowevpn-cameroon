import type { Lang } from './i18n';

export type RegionId = 'cm' | 'cn';

export type RegionProfile = {
  id: RegionId;
  path: string;
  host: string;
  flag: string;
  labelKey: string;
  descriptionKey: string;
  languages: Lang[];
  defaultLang: Lang;
  dialCode: string;
  phonePlaceholder: string;
  currency: string;
  currencyLabel: string;
  serverLabelKey: string;
  termsKey: string;
};

export const REGION_PROFILES: Record<RegionId, RegionProfile> = {
  cm: {
    id: 'cm',
    path: '/cm',
    host: 'cm.lowevpn.com',
    flag: '🇨🇲',
    labelKey: 'chooseCameroon',
    descriptionKey: 'chooseCameroonDesc',
    languages: ['fr', 'en'],
    defaultLang: 'fr',
    dialCode: '+237',
    phonePlaceholder: '+237 6XX XXX XXX',
    currency: 'XAF',
    currencyLabel: 'FCFA',
    serverLabelKey: 'cameroonEntry',
    termsKey: 'regionNotice',
  },
  cn: {
    id: 'cn',
    path: '/cn',
    host: 'cn.lowevpn.com',
    flag: '🇨🇳',
    labelKey: 'chooseChina',
    descriptionKey: 'chooseChinaDesc',
    languages: ['zh', 'en'],
    defaultLang: 'zh',
    dialCode: '+86',
    phonePlaceholder: '+86 1XX XXXX XXXX',
    currency: 'CNY',
    currencyLabel: 'CNY',
    serverLabelKey: 'chinaEntry',
    termsKey: 'cnPurchaseDisabled',
  },
};

export const REGION_ORDER: RegionId[] = ['cm', 'cn'];

export function isRegionId(value: string | null | undefined): value is RegionId {
  return value === 'cm' || value === 'cn';
}

export function storedRegion(): RegionId | null {
  const value = localStorage.getItem('lowevpn_region');
  return isRegionId(value) ? value : null;
}

export function regionFromUrl(): { region: RegionId | null; prefixed: boolean } {
  const path = window.location.pathname;
  const match = path.match(/^\/(cm|cn)(?:\/|$)/);
  if (match && isRegionId(match[1])) return { region: match[1], prefixed: true };
  const host = window.location.hostname.toLowerCase();
  if (host.startsWith('cm.')) return { region: 'cm', prefixed: false };
  if (host.startsWith('cn.')) return { region: 'cn', prefixed: false };
  return { region: null, prefixed: false };
}

export function entryPhone(): string | null {
  return localStorage.getItem('lowevpn_entry_phone');
}

export function saveEntry(region: RegionId, phone: string): void {
  localStorage.setItem('lowevpn_region', region);
  localStorage.setItem('lowevpn_entry_phone', phone);
}

export function clearEntry(): void {
  localStorage.removeItem('lowevpn_region');
  localStorage.removeItem('lowevpn_entry_phone');
}

export function normalizeEntryPhone(region: RegionId, input: string): string | null {
  const digits = input.replace(/[^\d]/g, '');
  if (region === 'cm') {
    const local = digits.startsWith('237') ? digits.slice(3) : digits;
    return /^[6-9]\d{8}$/.test(local) ? `+237${local}` : null;
  }
  const local = digits.startsWith('86') ? digits.slice(2) : digits;
  return /^1[3-9]\d{9}$/.test(local) ? `+86${local}` : null;
}

export function languagesFor(region: RegionId): Lang[] {
  return REGION_PROFILES[region].languages;
}

export function normalizeLang(region: RegionId, lang: Lang | string | null | undefined): Lang {
  const allowed = languagesFor(region);
  return allowed.includes(lang as Lang) ? (lang as Lang) : REGION_PROFILES[region].defaultLang;
}

export function nextLang(region: RegionId, lang: Lang): Lang {
  const allowed = languagesFor(region);
  const index = allowed.indexOf(lang);
  return allowed[(index + 1) % allowed.length];
}

export function langLabel(lang: Lang): string {
  if (lang === 'fr') return 'Français';
  if (lang === 'zh') return '中文';
  return 'English';
}

export function regionHome(region: RegionId): string {
  return REGION_PROFILES[region].path;
}
