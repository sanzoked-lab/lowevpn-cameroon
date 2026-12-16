import type { Lang } from './i18n';

export function normalizeCameroonPhone(input: string): string | null {
  const raw = input.replace(/[\s().-]/g, '').trim();
  if (!/^(?:\+237|237)?[2368]\d{8}$/.test(raw)) return null;
  const digits = raw.startsWith('+') ? raw.slice(1) : raw;
  return digits.startsWith('237') ? `237${digits.slice(3)}` : `237${digits}`;
}

export function displayPhone(phone: string): string {
  return phone.startsWith('237') ? `+237 ${phone.slice(3, 6)} ${phone.slice(6, 9)} ${phone.slice(9)}` : phone;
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
