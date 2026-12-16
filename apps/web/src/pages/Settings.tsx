import { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Bot, ChevronRight, Copy, Gift, Globe2, LogOut, MessageCircle, Moon, Shield, Smartphone, Star, Sun, Users } from 'lucide-react';
import { api, type CommunityTask, type PointsMe } from '../api';
import type { translator, Lang } from '../i18n';
import type { ThemeName } from '../theme';
import { clearEntry, langLabel, nextLang, type RegionId } from '../regions';
import { LOWE_COMMUNITY_URL, SUPPORT_WHATSAPP, whatsappUrl } from '../utils';

type Props = {
  t: ReturnType<typeof translator>;
  lang: Lang;
  region?: RegionId;
  setLang: (lang: Lang) => void;
  theme: ThemeName;
  setTheme: (theme: ThemeName) => void;
  whatsapp?: string | null;
  whatsapp2?: string | null;
  staff?: boolean;
};

/** The Lowe app's Settings tab: a plain, bordered list of real options. */
export function SettingsPage({ t, lang, region = 'cm', setLang, theme, setTheme, whatsapp, whatsapp2, staff }: Props) {
  const navigate = useNavigate();
  const supportNumber = whatsapp || SUPPORT_WHATSAPP.primary;
  const supportNumber2 = whatsapp2 || SUPPORT_WHATSAPP.secondary;
  const [points, setPoints] = useState<PointsMe | null>(null);
  const [withdrawAmount, setWithdrawAmount] = useState('');
  const [pointsMessage, setPointsMessage] = useState('');
  const [tasks, setTasks] = useState<CommunityTask[]>([]);

  useEffect(() => {
    if (staff) return;
    api.get<PointsMe>('/points/me').then(setPoints).catch(() => undefined);
    api.get<CommunityTask[]>('/community/tasks').then(setTasks).catch(() => undefined);
  }, [staff]);

  async function claim(task: CommunityTask) {
    try {
      await api.post(`/community/tasks/${task.id}/claim`, { note: '' });
      setTasks(await api.get<CommunityTask[]>('/community/tasks'));
      setPoints(await api.get<PointsMe>('/points/me'));
    } catch {
      setPointsMessage(t('claimed'));
    }
  }

  async function copyReferral(link: string) {
    const url = `${window.location.origin}${window.location.pathname.replace(/\/$/, '')}${link}`;
    try {
      await navigator.clipboard.writeText(url);
      setPointsMessage(url);
    } catch {
      setPointsMessage(url);
    }
  }

  async function requestWithdrawal(event: React.FormEvent) {
    event.preventDefault();
    setPointsMessage('');
    try {
      await api.post('/points/withdraw', { amount_xaf: Number(withdrawAmount) });
      setPointsMessage(t('requestWithdrawal') + ' ✓');
      setPoints(await api.get<PointsMe>('/points/me'));
    } catch (e: any) {
      setPointsMessage(e.message || t('error'));
    }
  }

  function logout() {
    api.clearToken();
    clearEntry();
    navigate('/');
  }

  const rows = [
    {
      icon: Globe2,
      label: t('language'),
      value: langLabel(lang),
      onClick: () => setLang(nextLang(region, lang)),
    },
    {
      icon: Globe2,
      label: t('changeRegion'),
      value: region.toUpperCase(),
      onClick: () => {
        clearEntry();
        window.location.assign('/');
      },
    },
    {
      icon: theme === 'dark' ? Moon : Sun,
      label: t('theme'),
      value: theme === 'dark' ? t('darkMode') : t('lightMode'),
      onClick: () => setTheme(theme === 'dark' ? 'brand' : 'dark'),
    },
    { to: '/devices', icon: Smartphone, label: t('devices'), value: '' },
    { to: '/support', icon: MessageCircle, label: t('support'), value: '' },
    { to: '/ai-support', icon: Bot, label: t('aiSupport'), value: t('aiBeta') },
    ...(staff ? [{ to: '/admin', icon: Shield, label: t('admin'), value: '' }] : []),
  ];

  return (
    <div className="page-stack narrow">
      <div className="page-title"><div><p className="eyebrow">LOWE VPN</p><h1>{t('settings')}</h1></div></div>

      {!staff && points && (
        <section className="panel points-panel">
          <p className="eyebrow"><Gift size={15} /> {t('lowePoints')}</p>
          <div className="points-grid">
            <div><span>{t('pointsBalance')}</span><strong>{points.balance}</strong></div>
            <div><span>{t('referredSales')}</span><strong>{points.referred_sales}</strong></div>
          </div>
          <p className="muted small">
            {t('referralCode')}: <strong>{points.referral_code}</strong> · /register?ref={points.referral_code}
          </p>
          <form className="points-withdraw" onSubmit={requestWithdrawal}>
            <input value={withdrawAmount} onChange={(e) => setWithdrawAmount(e.target.value)}
              placeholder={t('withdrawAmount')} inputMode="numeric" required />
            <button className="primary-button small" type="submit" disabled={!points.can_withdraw}>{t('requestWithdrawal')}</button>
          </form>
          {pointsMessage && <p className="muted small">{pointsMessage}</p>}
        </section>
      )}

      {!staff && tasks.length > 0 && (
        <section className="panel community-panel">
          <p className="eyebrow"><Users size={15} /> {t('communityTitle')}</p>
          <div className="community-panel-head">
            <div>
              <p className="muted small">{t('communityBody')}</p>
              <a className="whatsapp-link" href={LOWE_COMMUNITY_URL} target="_blank" rel="noreferrer">
                <MessageCircle size={16} /> {t('communityOpen')}
              </a>
            </div>
            <img src="/community/whatsapp.jpg" alt={t('communityQrAlt')} />
          </div>
          <p className="eyebrow community-eyebrow"><Gift size={15} /> {t('communityMissions')}</p>
          <p className="muted small">{t('communityOptional')}</p>
          <div className="community-tasks">
            {tasks.map((task) => (
              <article className="community-task" key={task.id}>
                <div>
                  <strong>{task.title}</strong>
                  <p className="muted small">{task.description}</p>
                  {task.id === 'share_referral' && points && (
                    <button type="button" className="text-button" onClick={() => copyReferral(task.link)}>
                      <Copy size={13} /> /register?ref={points.referral_code}
                    </button>
                  )}
                  {task.id !== 'share_referral' && (task.link.startsWith('http')
                    ? <a href={task.link} target="_blank" rel="noreferrer">{task.cta} ↗</a>
                    : <Link to={task.link}>{task.cta} →</Link>)}
                </div>
                <div className="community-task-side">
                  <span className="points-pill"><Star size={13} /> +{task.points}</span>
                  <button type="button" className="primary-button small" disabled={task.claimed}
                    onClick={() => claim(task)}>
                    {task.claimed ? t('claimed') : t('claim')}
                  </button>
                </div>
              </article>
            ))}
          </div>
          {pointsMessage && <p className="muted small">{pointsMessage}</p>}
        </section>
      )}

      <section className="settings-list">
        {rows.map((row) => {
          const content = (
            <>
              <row.icon size={19} strokeWidth={1.9} />
              <span className="settings-label">{row.label}</span>
              {row.value && <span className="settings-value">{row.value}</span>}
              <ChevronRight size={16} className="settings-chevron" />
            </>
          );
          if ('to' in row && row.to) {
            return <Link key={row.label} to={row.to} className="settings-row">{content}</Link>;
          }
          return <button key={row.label} type="button" className="settings-row" onClick={(row as { onClick?: () => void }).onClick}>{content}</button>;
        })}
      </section>

      <div className="support-links settings-support">
        <a className="settings-help" href={whatsappUrl(supportNumber)} target="_blank" rel="noreferrer">
          <MessageCircle size={18} /> {t('support')}
        </a>
        <a className="settings-help" href={whatsappUrl(supportNumber2)} target="_blank" rel="noreferrer">
          <MessageCircle size={18} /> {t('supportAlt')}
        </a>
      </div>
      <button type="button" className="settings-logout" onClick={logout}><LogOut size={17} /> {t('logout')}</button>
      <p className="settings-version">LoweVPN Cameroon · v1.2.0 · {new Date().getFullYear()}</p>
    </div>
  );
}
