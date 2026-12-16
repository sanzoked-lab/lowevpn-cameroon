// @vitest-environment jsdom
import { describe, expect, it, vi, beforeEach, afterEach } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import App from './App';

function mockFetch(me: { ok: boolean; body: unknown }) {
  vi.stubGlobal('fetch', vi.fn((input: RequestInfo | URL) => {
    const url = String(input);
    if (url.includes('/me')) {
      return Promise.resolve({ ok: me.ok, json: () => Promise.resolve(me.body) });
    }
    return Promise.resolve({
      ok: true,
      json: () => Promise.resolve(url.includes('/admin/overview') ? {
        customers: 0, active_subscriptions: 0, data_sold_gb: 0, bandwidth_bytes: 0,
        daily_revenue_xaf: 0, monthly_revenue_xaf: 0, successful_transactions: 0,
        pending_payments: 0, failed_transactions: 0, active_vpn_servers: 0, server_health: 'ok',
      } : url.includes('/settings') ? { payments: ['manual'], whatsapp_number: '' } : []),
    });
  }));
}

describe('App shell', () => {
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
  });

  it('renders the landing page without a runtime error', async () => {
    render(<App />);
    expect(screen.getAllByText(/LOWEVPN/).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/VOTRE CONNECTION|YOUR CONNECTION/).length).toBeGreaterThan(0);
  });

  it('opens with the region chooser and gates the phone number', async () => {
    localStorage.removeItem('lowevpn_region');
    localStorage.removeItem('lowevpn_entry_phone');
    window.history.pushState({}, '', '/');

    render(<App />);
    expect(await screen.findByText('Choisissez votre version')).toBeTruthy();
    fireEvent.click(screen.getByText('Chine'));
    expect(await screen.findByText('输入您的号码')).toBeTruthy();

    const input = screen.getByPlaceholderText('+86 1XX XXXX XXXX');
    fireEvent.change(input, { target: { value: '13800138000' } });
    fireEvent.click(screen.getByRole('button', { name: /继续/ }));
    expect(localStorage.getItem('lowevpn_entry_phone')).toBe('+8613800138000');
  });

  it('redirects a stale staff session to login instead of hanging on Checking access', async () => {
    window.history.pushState({}, '', '/admin');
    sessionStorage.setItem('lowevpn_session', 'stale-token');
    mockFetch({ ok: false, body: { detail: 'Invalid token' } });

    render(<App />);

    await waitFor(() => expect(window.location.pathname).toBe('/login'));
    expect(sessionStorage.getItem('lowevpn_session')).toBeNull();
    expect(screen.queryByText('Checking access…')).toBeNull();
  });

  it('renders admin once the staff role check succeeds', async () => {
    window.history.pushState({}, '', '/admin');
    sessionStorage.setItem('lowevpn_session', 'valid-token');
    mockFetch({ ok: true, body: { role: 'admin' } });

    render(<App />);

    expect(await screen.findByText(/OPÉRATIONS|OPERATIONS/, {}, { timeout: 3000 })).toBeTruthy();
    expect(screen.queryByText('Checking access…')).toBeNull();
  });
});
