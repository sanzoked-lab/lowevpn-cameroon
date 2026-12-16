// @vitest-environment jsdom
import { describe, expect, it } from 'vitest';
import { render } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { Auth } from './pages/Auth';
import { translator } from './i18n';

function authInputs(mode: 'login' | 'register') {
  const { container } = render(
    <MemoryRouter>
      <Auth t={translator('en')} lang="en" setLang={() => undefined} mode={mode} />
    </MemoryRouter>,
  );
  return container;
}

describe('auth field constraints', () => {
  it('allows the short dev staff password at login', () => {
    const container = authInputs('login');
    const input = container.querySelector('input[type="password"]');
    expect(input?.getAttribute('minlength')).toBe('1');
  });

  it('signup asks only for name, number and email - no password', () => {
    const container = authInputs('register');
    expect(container.querySelector('input[type="password"]')).toBeNull();
    expect(container.querySelector('input[type="email"]')).not.toBeNull();
    expect(container.textContent).toContain('The verification code is sent to your email only.');
  });

  it('login identifier accepts name, email or number', () => {
    const container = authInputs('login');
    const identifier = container.querySelector('input[type="text"]');
    expect(identifier?.getAttribute('placeholder')).toBe('Name, email or +237 number');
  });
});
