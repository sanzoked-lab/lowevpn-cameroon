// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import App from './App';
import { en, fr, translator, zh } from './i18n';

describe('bilingual interface', () => {
  beforeEach(() => {
    localStorage.clear();
    sessionStorage.clear();
    localStorage.setItem('lowevpn_region', 'cm');
    localStorage.setItem('lowevpn_entry_phone', '+237612345678');
    localStorage.setItem('lowevpn_lang', 'fr');
    window.history.pushState({}, '', '/');
    vi.stubGlobal('fetch', vi.fn(() => Promise.resolve({
      ok: true,
      json: () => Promise.resolve([]),
    })));
  });

  afterEach(() => {
    cleanup();
    window.history.pushState({}, '', '/');
    vi.unstubAllGlobals();
  });

  it('keeps both dictionaries complete and distinct where it matters', () => {
    expect(Object.keys(fr).sort()).toEqual(Object.keys(en).sort());
    expect(Object.keys(fr).sort()).toEqual(Object.keys(zh).sort());
    expect(translator('fr')('signIn')).toBe('Se connecter');
    expect(translator('en')('signIn')).toBe('Sign in');
    expect(translator('zh')('signIn')).toBe('登录');
  });

  it('switches the landing page from French to English and back', async () => {
    render(<App />);
    expect(await screen.findByText('VOTRE CONNECTION, SANS LIMITES')).toBeTruthy();
    const toggle = screen.getByRole('button', { name: 'FR' });
    fireEvent.click(toggle);
    expect(await screen.findByText('YOUR CONNECTION, WITHOUT LIMITS')).toBeTruthy();
    expect(localStorage.getItem('lowevpn_lang')).toBe('en');
    fireEvent.click(screen.getByRole('button', { name: 'EN' }));
    expect(await screen.findByText('VOTRE CONNECTION, SANS LIMITES')).toBeTruthy();
  });

  it('offers the language switch on the login page too', () => {
    window.history.pushState({}, '', '/login');
    render(<App />);
    const toggle = screen.getByRole('button', { name: 'Langue' });
    expect(toggle).toBeTruthy();
    fireEvent.click(toggle);
    expect(localStorage.getItem('lowevpn_lang')).toBe('en');
    expect(screen.getByRole('heading', { name: 'Sign in' })).toBeTruthy();
  });
});
