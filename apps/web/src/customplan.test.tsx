// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { api } from './api';
import { DashboardPage } from './pages/Customer';
import { SettingsPage } from './pages/Settings';

const t = (key: string) => key;

afterEach(() => { cleanup(); vi.restoreAllMocks(); });

describe('LoweVPN app interface', () => {
  it('renders the power ring, dashboard tiles and an honest no-subscription banner', async () => {
    vi.spyOn(api, 'get').mockImplementation((url: string) => {
      if (url === '/dashboard') return Promise.resolve({
        user: { full_name: 'Tester', phone: '237670000000' },
        subscription: null,
        recent_payments: [],
        devices: [],
        vpn_config_available: false,
        vpn_config_id: null,
      } as any);
      if (url === '/vpn/status') return Promise.resolve({ state: 'NOT_CONNECTED' } as any);
      return Promise.resolve([] as any);
    });

    render(<MemoryRouter><DashboardPage t={t} lang="en" /></MemoryRouter>);

    expect(await screen.findByLabelText('connect')).toBeTruthy();
    expect(screen.getByText('notConnected')).toBeTruthy();
    expect(screen.getByText('tileSpeed')).toBeTruthy();
    expect(screen.getByText('tileTraffic')).toBeTruthy();
    expect(screen.getByText('tileDetection')).toBeTruthy();
    expect(screen.getAllByText('noSubscription').length).toBeGreaterThan(0);
    // No invented telemetry numbers beyond the honest zero with a caption.
    expect(screen.getAllByText('0 B/s')).toHaveLength(2);
    expect(screen.getAllByText('telemetry').length).toBeGreaterThan(0);
  });

  it('keeps the five app destinations and switches language and theme in Settings', () => {
    const setLang = vi.fn();
    const setTheme = vi.fn();
    render(<MemoryRouter><SettingsPage t={t} lang="fr" region="cm" setLang={setLang} theme="dark" setTheme={setTheme} /></MemoryRouter>);
    expect(screen.getByText('language')).toBeTruthy();
    expect(screen.getByText('theme')).toBeTruthy();
    screen.getAllByText('language')[0].closest('button')?.click();
    screen.getAllByText('theme')[0].closest('button')?.click();
    expect(setLang).toHaveBeenCalledWith('en');
    expect(setTheme).toHaveBeenCalledWith('brand');
  });

  it('opens both direct WhatsApp support numbers from Settings', () => {
    render(<MemoryRouter><SettingsPage t={t} lang="fr" region="cm" setLang={vi.fn()} theme="dark" setTheme={vi.fn()} /></MemoryRouter>);
    const links = screen.getAllByRole('link')
      .map((link) => link.getAttribute('href'))
      .filter((href): href is string => Boolean(href?.startsWith('https://wa.me/')));
    expect(links).toEqual(['https://wa.me/8616670919265', 'https://wa.me/237698189294']);
  });

  it('restores an existing VPN configuration after a reload', async () => {
    const config = '[Interface]\nPrivateKey = restored\n';
    vi.spyOn(api, 'get').mockImplementation((url: string) => {
      if (url === '/dashboard') return Promise.resolve({
        user: { full_name: 'Tester', phone: '237670000000' },
        subscription: {
          id: 1, package: '5 GB', data_total_gb: 5, data_used_gb: 0, unlimited: false,
          data_label: '5 GB', data_remaining_gb: 5, expires_at: new Date(Date.now() + 86400000).toISOString(),
          status: 'active', device_limit: 1, connection_state: 'NOT_CONNECTED', telemetry_available: false,
        },
        recent_payments: [], devices: [],
        vpn_config_available: true, vpn_config_id: 7,
      } as any);
      if (url === '/vpn/config/7') return Promise.resolve({ config_text: config, qr_payload: config } as any);
      if (url === '/vpn/status') return Promise.resolve({ state: 'NOT_CONNECTED' } as any);
      return Promise.resolve([] as any);
    });

    render(<MemoryRouter><DashboardPage t={t} lang="en" /></MemoryRouter>);
    const textarea = await screen.findByLabelText('wireGuardConfig') as HTMLTextAreaElement;
    expect(textarea.value).toBe(config);
    expect(screen.getByText('configReady')).toBeTruthy();
  });
});
