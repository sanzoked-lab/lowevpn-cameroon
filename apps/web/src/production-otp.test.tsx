// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { Auth } from './pages/Auth';
import { translator } from './i18n';

const post = vi.hoisted(() => vi.fn(async (_path: string, _body?: unknown, _auth?: boolean) => ({
  email_delivery: 'sent',
})));
vi.mock('./api', () => ({
  api: {
    post: (path: string, body?: unknown, auth?: boolean) => post(path, body, auth),
    setToken: vi.fn(),
    get: vi.fn(),
    onAuthChange: () => () => undefined,
  },
}));

function renderAuth(mode: 'login' | 'register' | 'recover') {
  return render(
    <MemoryRouter>
      <Auth t={translator('en')} lang="en" setLang={() => undefined} mode={mode} />
    </MemoryRouter>,
  );
}

describe('production OTP flow (no dev_otp returned)', () => {
  beforeEach(() => post.mockClear());
  afterEach(() => cleanup());

  it('shows the OTP input after signup even when the API omits dev_otp', async () => {
    const { container } = renderAuth('register');
    const inputs = container.querySelectorAll('input');
    fireEvent.change(inputs[0], { target: { value: 'customer@example.com' } });
    fireEvent.change(inputs[1], { target: { value: '+237670000123' } });
    fireEvent.change(inputs[2], { target: { value: 'Customer One' } });
    fireEvent.click(screen.getByRole('button', { name: 'Send code' }));

    await waitFor(() => expect(container.querySelector('.otp-box')).not.toBeNull());
    expect(container.querySelector('.otp-box input')?.getAttribute('maxlength')).toBe('6');
  });

  it('shows the OTP input for email-code login without a dev code', async () => {
    const { container } = renderAuth('login');
    fireEvent.click(screen.getByRole('button', { name: 'Sign in with email code' }));
    fireEvent.change(container.querySelector('input[type="email"]')!, {
      target: { value: 'customer@example.com' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Send code' }));

    await waitFor(() => expect(container.querySelector('.otp-box')).not.toBeNull());
  });

  it('keeps password recovery usable when the API omits dev_otp', async () => {
    const { container } = renderAuth('recover');
    fireEvent.change(container.querySelector('input[type="email"]')!, {
      target: { value: 'customer@example.com' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Send code' }));

    await waitFor(() => expect(container.querySelector('.otp-box')).not.toBeNull());
  });
});
