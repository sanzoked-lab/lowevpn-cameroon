import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { api } from '../api';
import { Brand } from '../components/Brand';
import { normalizeCameroonPhone } from '../utils';
import type { translator, Lang } from '../i18n';
import { nextLang, REGION_PROFILES, type RegionId } from '../regions';

type Props = {
  t: ReturnType<typeof translator>;
  lang: Lang;
  region?: RegionId;
  setLang: (lang: Lang) => void;
  mode: 'login' | 'register' | 'recover';
};
type SessionResult = { access_token: string; user: { role: string } };

export function Auth({ t, lang, region = 'cm', setLang, mode }: Props) {
  const navigate = useNavigate();
  const profile = REGION_PROFILES[region];
  // `identifier` is the email on register/recover, and a name/email/number on login.
  const [identifier, setIdentifier] = useState('');
  const [phone, setPhone] = useState(region === 'cm' ? localStorage.getItem('lowevpn_entry_phone') || '' : '');
  const [password, setPassword] = useState('');
  const [fullName, setFullName] = useState('');
  const [code, setCode] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [devOtp, setDevOtp] = useState('');
  const [codeSent, setCodeSent] = useState(false);
  const [delivery, setDelivery] = useState('');
  const [emailCodeFlow, setEmailCodeFlow] = useState(false);
  const [done, setDone] = useState('');
  const [pending, setPending] = useState(false);
  const [error, setError] = useState('');
  const refCode = new URLSearchParams(window.location.search).get('ref') || '';

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setError('');
    if (mode === 'register' && !normalizeCameroonPhone(phone)) {
      setError(t('phone'));
      return;
    }
    setPending(true);
    setCodeSent(false);
    try {
      if (mode === 'login') {
        if (!emailCodeFlow) {
          // Name, email or +237 number together with the password.
          const result = await api.post<SessionResult>(
            '/auth/login', { phone: identifier.trim(), password }, false,
          );
          api.setToken(result.access_token);
          navigate(result.user.role === 'customer' ? '/app' : '/admin');
          return;
        }
        const result = await api.post<{ dev_otp?: string; email_delivery?: string }>(
          '/auth/email/request', { email: identifier.trim() }, false,
        );
        setDevOtp(result.dev_otp || '');
        setDelivery(result.email_delivery || '');
        setCodeSent(true);
      } else if (mode === 'recover') {
        const result = await api.post<{ dev_otp?: string; email_delivery?: string }>(
          '/auth/request-otp', { identifier: identifier.trim() }, false,
        );
        setDevOtp(result.dev_otp || '');
        setDelivery(result.email_delivery || '');
        setCodeSent(true);
      } else {
        // Signup: name + number + email only. The code goes to the email.
        const result = await api.post<{ dev_otp?: string; email_delivery?: string }>('/auth/register', {
          phone: normalizeCameroonPhone(phone),
          full_name: fullName.trim(),
          email: identifier.trim(),
          referral_code: refCode || undefined,
        }, false);
        setDevOtp(result.dev_otp || '');
        setDelivery(result.email_delivery || '');
        setCodeSent(true);
      }
    } catch (e: any) {
      setError(e.message || t('error'));
    } finally {
      setPending(false);
    }
  }

  async function verify(event: React.FormEvent) {
    event.preventDefault();
    setError('');
    setPending(true);
    try {
      if (mode === 'recover') {
        await api.post('/auth/reset-password', {
          identifier: identifier.trim(), code, new_password: newPassword,
        }, false);
        setDone(t('recoveryDone'));
        return;
      }
      if (mode === 'register' || (mode === 'login' && emailCodeFlow)) {
        // Email code completes sign-in, binds the number and issues the session.
        const result = await api.post<SessionResult>('/auth/email/login', {
          email: identifier.trim(), code, phone: phone || undefined,
          full_name: fullName || undefined, referral_code: refCode || undefined,
        }, false);
        api.setToken(result.access_token);
        navigate(result.user.role === 'customer' ? '/app' : '/admin');
        return;
      }
      const normalized = normalizeCameroonPhone(phone) || identifier.trim();
      await api.post('/auth/verify-otp', { identifier: normalized, code }, false);
      const result = await api.post<SessionResult>('/auth/login', {
        phone: normalized, password,
      }, false);
      api.setToken(result.access_token);
      navigate('/app');
    } catch (e: any) {
      setError(e.message || t('error'));
    } finally {
      setPending(false);
    }
  }

  const identifierLabel = mode === 'login' && !emailCodeFlow ? t('nameEmailOrPhone') : t('email');
  const identifierPlaceholder = mode === 'login' && !emailCodeFlow
    ? t('identifierPlaceholder')
    : t('emailPlaceholder');

  return (
    <div className="auth-page">
      <div className="auth-panel">
        <div className="auth-topbar">
          <Brand />
          <button type="button" className="ghost-button small" onClick={() => setLang(nextLang(region, lang))}
            title={t('language')} aria-label={t('language')}>{lang.toUpperCase()}</button>
        </div>
        <h1>{mode === 'login' ? t('signIn') : mode === 'recover' ? t('resetPasswordTitle') : t('signUp')}</h1>
        <p className="muted">LOWEVPN · {profile.dialCode} · {profile.currencyLabel}</p>
        {error && <div className="notice error">{error}</div>}
        {done && <div className="notice success">{done} <Link to="/login">{t('signIn')}</Link></div>}
        <form onSubmit={submit} className="form-stack">
          <label>{identifierLabel}
            <input value={identifier} onChange={(e) => setIdentifier(e.target.value)}
              placeholder={identifierPlaceholder}
              type={mode === 'login' && !emailCodeFlow ? 'text' : 'email'} required />
          </label>
          {mode === 'register' && (
            <>
              <label>{t('phone')}
                <input value={phone} onChange={(e) => setPhone(e.target.value)} placeholder={profile.phonePlaceholder} required />
              </label>
              <label>{t('fullName')}
                <input value={fullName} onChange={(e) => setFullName(e.target.value)} required />
              </label>
            </>
          )}
          {(mode === 'login' && !emailCodeFlow) ? (
            <label>{t('password')}
              <input type="password" value={password} onChange={(e) => setPassword(e.target.value)}
                minLength={1} required />
            </label>
          ) : null}
          <button className="primary-button wide" disabled={pending}>
            {pending ? '…' : mode === 'login' ? (emailCodeFlow ? t('sendCode') : t('signIn')) : t('sendCode')}
          </button>
        </form>
        {mode === 'login' && (
          <p className="muted small">
            <button type="button" className="text-button" onClick={() => {
              setEmailCodeFlow(!emailCodeFlow); setIdentifier(''); setDevOtp(''); setCodeSent(false); setDelivery(''); setError('');
            }}>
              {emailCodeFlow ? t('signInWithPassword') : t('signInWithEmailCode')}
            </button>
          </p>
        )}
        {mode === 'register' && <p className="muted small">{t('signupEmailHint')}</p>}
        {codeSent && (
          <form onSubmit={verify} className="form-stack otp-box">
            <p className="eyebrow">{t('devOtp')}: <strong>{devOtp}</strong></p>
            {delivery && delivery !== 'sent' && <p className="muted small">{t('emailDelivery')}: {delivery}</p>}
            <label>{t('otpCode')}
              <input value={code} onChange={(e) => setCode(e.target.value)} maxLength={6} required />
            </label>
            {mode === 'login' && emailCodeFlow && (
              <label>{t('phone')}
                <input value={phone} onChange={(e) => setPhone(e.target.value)} placeholder={profile.phonePlaceholder} />
              </label>
            )}
            {mode === 'recover' && (
              <label>{t('newPassword')}
                <input type="password" value={newPassword} onChange={(e) => setNewPassword(e.target.value)} minLength={8} required />
              </label>
            )}
            <button className="primary-button wide" disabled={pending}>{t('verify')}</button>
          </form>
        )}
        <p className="auth-switch">
          {mode === 'login' ? (
            <><Link to="/recover">{t('forgotPassword')}</Link> · {t('noAccount')} <Link to="/register">{t('signUp')}</Link></>
          ) : (
            <>{t('alreadyRegistered')} <Link to="/login">{t('signIn')}</Link></>
          )}
        </p>
      </div>
      <div className="auth-art">
        <div className="hero-glow" />
        <img src="/brand/lowe-mascot.svg" alt="Lowe mascot" />
      </div>
    </div>
  );
}
