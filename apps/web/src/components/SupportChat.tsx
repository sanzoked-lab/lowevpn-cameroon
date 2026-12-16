import { useState } from 'react';
import { Link } from 'react-router-dom';
import { Bot, Send } from 'lucide-react';
import { api } from '../api';

type Props = { t: (key: string) => string };
type Message = { role: 'user' | 'assistant'; text: string };
type ChatResult = { status: string; answer: string; message: string };

export function SupportChat({ t }: Props) {
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState('');
  const [pending, setPending] = useState(false);
  const [escalate, setEscalate] = useState(false);

  async function send(event: React.FormEvent) {
    event.preventDefault();
    const question = input.trim();
    if (!question || pending) return;
    setInput('');
    setPending(true);
    setMessages((current) => [...current, { role: 'user', text: question }]);
    try {
      const result = await api.post<ChatResult>('/support/chat', { message: question });
      if (result.status === 'answered') {
        setMessages((current) => [...current, { role: 'assistant', text: result.answer }]);
        setEscalate(false);
      } else {
        setMessages((current) => [...current, { role: 'assistant', text: result.message || t('aiError') }]);
        setEscalate(true);
      }
    } catch (error: any) {
      setMessages((current) => [...current, { role: 'assistant', text: error?.message || t('aiError') }]);
      setEscalate(true);
    } finally {
      setPending(false);
    }
  }

  return (
    <section className="panel chat-panel">
      <div className="panel-head">
        <h2><Bot size={18} /> {t('aiSupport')}</h2>
        <span className="pill">{t('aiBeta')}</span>
      </div>
      <p className="muted small">{t('aiIntro')}</p>
      <div className="chat-log" aria-live="polite">
        {messages.length === 0 && <p className="muted chat-empty">{t('aiEmpty')}</p>}
        {messages.map((message, index) => (
          <div key={index} className={`chat-bubble ${message.role}`}>{message.text}</div>
        ))}
      </div>
      {escalate && (
        <div className="notice">
          <Link to="/support">{t('aiOpenTicket')}</Link>
        </div>
      )}
      <form className="chat-form" onSubmit={send}>
        <input
          value={input}
          onChange={(event) => setInput(event.target.value)}
          placeholder={t('aiPlaceholder')}
          maxLength={1000}
          required
        />
        <button className="primary-button" type="submit" disabled={pending}>
          <Send size={16} /> {pending ? '…' : t('aiSend')}
        </button>
      </form>
      <p className="muted small">{t('aiDisclaimer')}</p>
    </section>
  );
}
