import { describe, expect, it } from 'vitest';
import { displayPhone, normalizeCameroonPhone, SUPPORT_WHATSAPP, whatsappUrl } from './utils';
import { translator } from './i18n';

describe('Cameroon phone helpers', () => {
  it('normalises local and international formats', () => {
    expect(normalizeCameroonPhone('670000001')).toBe('237670000001');
    expect(normalizeCameroonPhone('+237 6 70 00 00 01')).toBe('237670000001');
    expect(normalizeCameroonPhone('237670000001')).toBe('237670000001');
  });

  it('rejects foreign or malformed numbers', () => {
    expect(normalizeCameroonPhone('+33612345678')).toBeNull();
    expect(normalizeCameroonPhone('12345')).toBeNull();
    expect(normalizeCameroonPhone('770000001')).toBeNull();
  });

  it('displays a grouped number', () => {
    expect(displayPhone('237670000001')).toBe('+237 670 000 001');
  });

  it('builds direct WhatsApp links for both support numbers', () => {
    expect(whatsappUrl(SUPPORT_WHATSAPP.primary)).toBe('https://wa.me/8616670919265');
    expect(whatsappUrl(SUPPORT_WHATSAPP.secondary)).toBe('https://wa.me/237698189294');
    expect(whatsappUrl(null)).toBe('https://wa.me/8616670919265');
  });
});

describe('translation', () => {
  it('has French and English strings', () => {
    expect(translator('fr')('noSubscription')).toContain('abonnement');
    expect(translator('en')('noSubscription')).toContain('subscription');
  });
});
