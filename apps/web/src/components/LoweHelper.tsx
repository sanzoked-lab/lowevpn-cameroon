import { useState } from 'react';
import { Link } from 'react-router-dom';
import { Bot, MessageCircle, Send, Star, Users, X } from 'lucide-react';
import { api } from '../api';
import type { translator } from '../i18n';
import { LOWE_COMMUNITY_URL } from '../utils';

type Props = { t: ReturnType<typeof translator> };

/** A closed-by-default helper. It asks for feedback without blocking the app. */
export function LoweHelper({ t }: Props) {
  const [open, setOpen] = useState(false);
  const [stars, setStars] = useState(5);
  const [speedOk, setSpeedOk] = useState<boolean | null>(null);
  const [comment, setComment] = useState('');
  const [message, setMessage] = useState('');
  const signedIn = api.isAuthenticated();

  async function sendFeedback() {
    setMessage('');
    try {
      await api.post('/feedback', { stars, speed_ok: speedOk, comment });
      setMessage(t('feedbackThanks'));
      setComment('');
    } catch {
      setMessage('');
    }
  }

  return (
    <div className="lowe-helper">
      {open && (
        <aside className="lowe-helper-panel" aria-label={t('loweHelper')}>
          <div className="lowe-helper-head">
            <div><Bot size={18} /><strong>{t('loweHelper')}</strong></div>
            <button type="button" className="icon-button" onClick={() => setOpen(false)} aria-label="Close">
              <X size={16} />
            </button>
          </div>

          <div className="lowe-helper-links">
            <Link to="/ai-support" onClick={() => setOpen(false)}><Bot size={16} /> {t('helperAsk')}</Link>
            <Link to="/support" onClick={() => setOpen(false)}><MessageCircle size={16} /> {t('helperReport')}</Link>
            <a href={LOWE_COMMUNITY_URL} target="_blank" rel="noreferrer"><Users size={16} /> {t('helperGroup')}</a>
          </div>

          <div className="helper-community">
            <img src="/community/whatsapp.jpg" alt={t('communityQrAlt')} />
            <div>
              <p className="eyebrow">{t('communityTitle')}</p>
              <a href={LOWE_COMMUNITY_URL} target="_blank" rel="noreferrer">{t('communityOpen')} ↗</a>
            </div>
          </div>

          {signedIn && (
            <form className="helper-feedback" onSubmit={async (event) => {
              event.preventDefault();
              await sendFeedback();
            }}>
              <p className="eyebrow">{t('feedbackTitle')}</p>
              <p className="helper-hint">{t('feedbackBody')}</p>
              <div className="helper-stars" aria-label={t('feedbackTitle')}>
                {[1, 2, 3, 4, 5].map((value) => (
                  <button key={value} type="button" className={value <= stars ? 'star active' : 'star'}
                    onClick={() => setStars(value)} aria-label={`${value} / 5`}>
                    <Star size={20} fill={value <= stars ? 'currentColor' : 'none'} />
                  </button>
                ))}
              </div>
              <div className="helper-speed">
                <span>{t('feedbackSpeed')}</span>
                <button type="button" className={speedOk === true ? 'chip active' : 'chip'}
                  onClick={() => setSpeedOk(true)}>{t('feedbackYes')}</button>
                <button type="button" className={speedOk === false ? 'chip active' : 'chip'}
                  onClick={() => setSpeedOk(false)}>{t('feedbackNo')}</button>
              </div>
              <textarea value={comment} onChange={(event) => setComment(event.target.value)}
                placeholder={t('message')} rows={2} maxLength={500} />
              <button className="primary-button small" type="submit"><Send size={14} /> {t('feedbackSend')}</button>
              {message && <p className="helper-thanks">{message}</p>}
            </form>
          )}
        </aside>
      )}
      <button type="button" className="lowe-helper-launch" onClick={() => setOpen(!open)}
        aria-expanded={open} aria-label={t('loweHelper')}>
        {open ? <X size={20} /> : <Bot size={20} />}
        <span>{t('loweHelper')}</span>
      </button>
    </div>
  );
}
