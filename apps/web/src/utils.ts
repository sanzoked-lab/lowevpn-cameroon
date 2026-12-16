import type { Lang } from './i18n';

export function normalizeCameroonPhone(input: string): string | null {
  const raw = input.replace(/[\s().-]/g, '').trim();
  if (/^(?:\+?86)?1[3-9]\d{9}$/.test(raw)) {
    const digits = raw.replace(/^\+/, '');
    return digits.startsWith('86') ? digits : `86${digits}`;
  }
  if (!/^(?:\+237|237)?[2368]\d{8}$/.test(raw)) return null;
  const digits = raw.startsWith('+') ? raw.slice(1) : raw;
  return digits.startsWith('237') ? `237${digits.slice(3)}` : `237${digits}`;
}

export function displayPhone(phone: string): string {
  if (phone.startsWith('237')) return `+237 ${phone.slice(3, 6)} ${phone.slice(6, 9)} ${phone.slice(9)}`;
  if (phone.startsWith('86') && phone.length === 13) return `+86 ${phone.slice(2, 5)} ${phone.slice(5, 9)} ${phone.slice(9)}`;
  return phone;
}

export function formatDate(value: string | null | undefined, lang: Lang): string {
  if (!value) return '—';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return '—';
  const locale = lang === 'fr' ? 'fr-FR' : lang === 'zh' ? 'zh-CN' : 'en-GB';
  return new Intl.DateTimeFormat(locale, {
    day: '2-digit', month: 'short', year: 'numeric',
  }).format(date);
}

export const LOWE_COMMUNITY_URL = 'https://chat.whatsapp.com/BCr8ZrumMLnDAXF5Fk90cZ?s=cl&p=i&iam=2';

// Support numbers: admin line first, personal Cameroon line as the alternative.
export const SUPPORT_WHATSAPP = {
  primary: '+8616670919265',
  secondary: '+237698189294',
} as const;

export function whatsappUrl(number: string | null | undefined, message?: string): string {
  const digits = (number || SUPPORT_WHATSAPP.primary).replace(/\D/g, '');
  const query = message ? `?text=${encodeURIComponent(message)}` : '';
  return `https://wa.me/${digits}${query}`;
}
