// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { InstallPage } from './pages/Install';

const t = (key: string) => key;
afterEach(() => { cleanup(); vi.restoreAllMocks(); });

describe('install page', () => {
  it('explains the PWA + WireGuard flow and links to the correct store for iOS', () => {
    Object.defineProperty(navigator, 'userAgent', { configurable: true, value: 'Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X)' });
    Object.defineProperty(navigator, 'platform', { configurable: true, value: 'iPhone' });
    render(<MemoryRouter><InstallPage t={t} lang="en" region="cm" setLang={() => undefined} /></MemoryRouter>);
    expect(screen.getByText('installTitle')).toBeTruthy();
    expect(screen.getByText(/iOS/)).toBeTruthy();
    const store = screen.getByText('installWireguardButton').closest('a') as HTMLAnchorElement;
    expect(store.getAttribute('href')).toContain('apps.apple.com');
    expect(screen.getByText('installIosNote')).toBeTruthy();
    expect(screen.getByText('installDataNote')).toBeTruthy();
    // QR step: renders a scannable QR of this install page and a copy control.
    expect(screen.getByText('installQrTitle')).toBeTruthy();
    expect(screen.getByText('installQrBody')).toBeTruthy();
    expect(screen.getByText('installQrCopy')).toBeTruthy();
  });

  it('links to Google Play on Android and exposes the one-tap install event', async () => {
    Object.defineProperty(navigator, 'userAgent', { configurable: true, value: 'Mozilla/5.0 (Linux; Android 14) Chrome/120' });
    Object.defineProperty(navigator, 'platform', { configurable: true, value: 'Linux armv8l' });
    let captured: ((e: Event) => void) | undefined;
    vi.spyOn(window, 'addEventListener').mockImplementation((type: string, fn: any) => {
      if (type === 'beforeinstallprompt') captured = fn;
    });
    render(<MemoryRouter><InstallPage t={t} lang="en" region="cm" setLang={() => undefined} /></MemoryRouter>);
    const store = screen.getByText('installWireguardButton').closest('a') as HTMLAnchorElement;
    expect(store.getAttribute('href')).toContain('play.google.com');
    expect(screen.queryByText('installIosNote')).toBeNull();
    expect(captured).toBeTypeOf('function');
  });
});
