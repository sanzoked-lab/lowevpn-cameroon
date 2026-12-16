// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { api } from './api';
import { CheckoutPage, PackagesPage } from './pages/Customer';
import { Landing } from './pages/Landing';

const t = (key: string) => key;

afterEach(() => { cleanup(); vi.restoreAllMocks(); });

function mockCatalogue() {
  vi.spyOn(api, 'get').mockImplementation((url: string) => {
    if (url === '/packages') return Promise.resolve([
      { id: 1, slug: 'data-5gb', name: '5 GB', description: '', data_gb: 5, data_label: '5 GB', unlimited: false,
        price_xaf: 1000, price_label: '1,000 FCFA', duration_days: 30, duration_hours: 720, duration_label: '1 month',
        device_limit: 3, promotional: false, customizable: false },
      { id: 2, slug: 'pass-1m-unlim', name: 'Unlimited 1 month', description: '', data_gb: 0, data_label: 'Unlimited',
        unlimited: true, price_xaf: 14400, price_label: '14,400 FCFA', duration_days: 30, duration_hours: 720,
        duration_label: '1 month', device_limit: 1, promotional: false, customizable: false },
      { id: 3, slug: 'pass-custom', name: 'Custom plan', description: '', data_gb: 0, data_label: '0 GB', unlimited: false,
        price_xaf: 0, price_label: '0 FCFA', duration_days: 0, duration_hours: 0, duration_label: '0 hours',
        device_limit: 1, promotional: false, customizable: true },
    ] as any);
    if (url === '/pricing-rules') return Promise.resolve({
      xaf_per_hour: 50, xaf_per_gb: 100, xaf_per_hour_unlimited: 20,
      min_xaf: 200, max_hours: 720, max_gb: 500, max_devices: 3,
    } as any);
    return Promise.resolve([] as any);
  });
}

describe('custom plans', () => {
  it('uses real duration labels and prices a custom plan from published rates', async () => {
    mockCatalogue();
    const quote = vi.spyOn(api, 'post').mockResolvedValue({
      hours: 24, data_gb: 5, unlimited: false, data_label: '5 GB', device_limit: 1,
      price_xaf: 1700, price_label: '1,700 FCFA', duration_label: '1 day', rules: {},
    } as any);

    render(<MemoryRouter><PackagesPage t={t} lang="en" /></MemoryRouter>);
    expect((await screen.findAllByText(/1 month/)).length).toBeGreaterThan(0);
    expect(screen.queryByText('Custom plan')).toBeNull();
    expect(screen.getAllByText('unlimited').length).toBeGreaterThan(0);

    fireEvent.click(screen.getByText('getQuote'));
    expect(await screen.findByText(/1,700 FCFA/)).toBeTruthy();
    expect(quote).toHaveBeenCalledWith('/packages/quote', { hours: 24, data_gb: 5, device_limit: 1, unlimited: false });
    const link = screen.getByText('buyCustom') as HTMLAnchorElement;
    expect(link.getAttribute('href')).toBe('/checkout/pass-custom?hours=24&gb=5&devices=1&unlim=0');
  });

  it('quotes unlimited custom plans by time only and carries the flag to checkout', async () => {
    mockCatalogue();
    const quote = vi.spyOn(api, 'post').mockResolvedValue({
      hours: 72, data_gb: 1, unlimited: true, data_label: 'Unlimited', device_limit: 1,
      price_xaf: 1440, price_label: '1,440 FCFA', duration_label: '3 days', rules: {},
    } as any);

    render(<MemoryRouter><PackagesPage t={t} lang="en" /></MemoryRouter>);
    fireEvent.click(screen.getByText('customUnlimited'));
    fireEvent.click(screen.getByText('getQuote'));
    expect(await screen.findByText(/1,440 FCFA/)).toBeTruthy();
    expect(quote).toHaveBeenCalledWith('/packages/quote', { hours: 24, data_gb: 1, device_limit: 1, unlimited: true });
    const link = screen.getByText('buyCustom') as HTMLAnchorElement;
    expect(link.getAttribute('href')).toBe('/checkout/pass-custom?hours=24&gb=1&devices=1&unlim=1');
  });

  it('shows the quoted custom price and sends the chosen device limit', async () => {
    mockCatalogue();
    const post = vi.spyOn(api, 'post').mockImplementation((url: string) => {
      if (url === '/packages/quote') return Promise.resolve({
        hours: 40, data_gb: 5, unlimited: false, data_label: '5 GB', device_limit: 3,
        price_xaf: 2500, price_label: '2,500 FCFA', duration_label: '40 hours', rules: {},
      } as any);
      if (url === '/payments/purchase') return Promise.resolve({
        instructions: 'Pay at the counter', reference: 'DEV-1', amount_xaf: 2500, discount_xaf: 0,
      } as any);
      return Promise.resolve({} as any);
    });

    render(
      <MemoryRouter initialEntries={['/checkout/pass-custom?hours=40&gb=5&devices=3&unlim=0']}>
        <Routes>
          <Route path="/checkout/:slug" element={<CheckoutPage t={t} lang="en" region="cm" />} />
        </Routes>
      </MemoryRouter>,
    );

    expect(await screen.findByText(/2,500 FCFA/)).toBeTruthy();
    expect(screen.getByText(/3 devices/)).toBeTruthy();
    fireEvent.change(screen.getByPlaceholderText('+237 6XX XXX XXX'), { target: { value: '670000000' } });
    fireEvent.click(screen.getByText('initiate'));
    await waitFor(() => expect(post).toHaveBeenCalledWith(
      '/payments/purchase',
      expect.objectContaining({ custom_hours: 40, custom_data_gb: 5, custom_device_limit: 3 }),
    ));
    expect(await screen.findByText('backDashboard')).toBeTruthy();
  });

  it('uses real data and duration labels on the public package cards', async () => {
    mockCatalogue();
    render(
      <MemoryRouter>
        <Landing t={t} lang="en" setLang={vi.fn()} theme="dark" setTheme={vi.fn()} />
      </MemoryRouter>,
    );
    expect(await screen.findAllByText(/1 month/)).toBeTruthy();
    expect(screen.getAllByText(/Unlimited/).length).toBeGreaterThan(0);
    expect(screen.queryByText(/0 GB · \/ 30 days/)).toBeNull();
  });
});

describe('volume discount pricing', () => {
  it('shows the reduced price, original price and savings on eligible packages', async () => {
    vi.spyOn(api, 'get').mockImplementation((url: string) => {
      if (url === '/packages') return Promise.resolve([
        { id: 1, slug: 'data-20gb', name: '20 GB', description: '', data_gb: 20, data_label: '20 GB', unlimited: false,
          price_xaf: 4000, price_label: '4,000 FCFA', discount_xaf: 800,
          final_price_xaf: 3200, final_price_label: '3,200 FCFA', duration_days: 30, duration_hours: 720,
          duration_label: '1 month', device_limit: 3, promotional: false, customizable: false },
      ] as any);
      if (url === '/settings') return Promise.resolve({ bulk_discount: { min_xaf: 2000, percent: 20, enabled: true } } as any);
      return Promise.resolve([] as any);
    });

    render(<MemoryRouter><PackagesPage t={t} lang="en" /></MemoryRouter>);
    expect(await screen.findByText('3,200 FCFA')).toBeTruthy();
    expect(screen.getByText('4,000 FCFA')).toBeTruthy();
    expect(screen.getByText(/youSave/)).toBeTruthy();
    expect(screen.getAllByText('bulkOffer').length).toBeGreaterThan(0);
  });

  it('shows the discounted total at checkout for an eligible package', async () => {
    vi.spyOn(api, 'get').mockImplementation((url: string) => {
      if (url === '/packages') return Promise.resolve([
        { id: 2, slug: 'data-10gb', name: '10 GB', description: '', data_gb: 10, data_label: '10 GB', unlimited: false,
          price_xaf: 2000, price_label: '2,000 FCFA', discount_xaf: 400,
          final_price_xaf: 1600, final_price_label: '1,600 FCFA', duration_days: 30, duration_hours: 720,
          duration_label: '1 month', device_limit: 3, promotional: false, customizable: false },
      ] as any);
      if (url === '/settings') return Promise.resolve({ payments: ['manual'] } as any);
      return Promise.resolve([] as any);
    });

    render(<MemoryRouter initialEntries={['/checkout/data-10gb']}><Routes><Route path="/checkout/:slug" element={<CheckoutPage t={t} lang="en" region="cm" />} /></Routes></MemoryRouter>);
    expect(await screen.findByText('1,600 FCFA')).toBeTruthy();
    expect(screen.getByText(/youSave/)).toBeTruthy();
  });
});
