// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { api } from './api';
import { SupportChat } from './components/SupportChat';

const t = (key: string) => key;

describe('AI support chat', () => {
  afterEach(() => { cleanup(); vi.restoreAllMocks(); });

  it('says it is unavailable and links to real tickets when no model is configured', async () => {
    vi.spyOn(api, 'post').mockResolvedValue({
      status: 'unavailable', answer: '', message: 'The AI assistant is not configured yet.',
    });
    render(<MemoryRouter><SupportChat t={t} /></MemoryRouter>);
    fireEvent.change(screen.getByPlaceholderText('aiPlaceholder'), { target: { value: 'How do I pay?' } });
    fireEvent.click(screen.getByRole('button', { name: /aiSend/ }));
    expect(await screen.findByText(/not configured/)).toBeTruthy();
    expect(screen.getByRole('link', { name: 'aiOpenTicket' }).getAttribute('href')).toBe('/support');
  });

  it('shows the model answer without inventing one', async () => {
    vi.spyOn(api, 'post').mockResolvedValue({
      status: 'answered', answer: 'Pay with MTN MoMo or Orange Money.', message: '',
    });
    render(<MemoryRouter><SupportChat t={t} /></MemoryRouter>);
    fireEvent.change(screen.getByPlaceholderText('aiPlaceholder'), { target: { value: 'How do I pay?' } });
    fireEvent.click(screen.getByRole('button', { name: /aiSend/ }));
    expect(await screen.findByText('Pay with MTN MoMo or Orange Money.')).toBeTruthy();
    expect(screen.queryByRole('link', { name: 'aiOpenTicket' })).toBeNull();
  });
});
