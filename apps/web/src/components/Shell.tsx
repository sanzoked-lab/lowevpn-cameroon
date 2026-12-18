import { useEffect, useState, type ReactNode } from 'react';
import { NavLink, useNavigate } from 'react-router-dom';
import {
  LayoutDashboard, Package, CreditCard, UserRound, Settings, Smartphone, MessageCircle, Bot, Shield,
  LogOut, Moon, Sun, Download,
} from 'lucide-react';
import { api } from '../api';
import type { translator, Lang } from '../i18n';
import type { ThemeName } from '../theme';
import { nextLang, type RegionId } from '../regions';
import { SUPPORT_WHATSAPP, whatsappUrl } from '../utils';
import { LoweHelper } from './LoweHelper';

type T = ReturnType<typeof translator>;

type Props = {
  children: ReactNode;
  t: T;
  lang: Lang;
  region?: RegionId;
  setLang: (lang: Lang) => void;
  theme: ThemeName;
  setTheme: (theme: ThemeName) => void;
  whatsapp?: string | null;
  whatsapp2?: string | null;
  staff?: boolean;
};

/**
 * The LoweVPN app frame: a labelled navigation rail on wide windows, a bottom
 * bar on phones — the same five destinations as the Lowe app (Home, Plans,
 * Payments, Account, Settings). Support links stay reachable from the header.
 */
export function Shell({ children, t, lang, region = 'cm', setLang, theme, setTheme, whatsapp, whatsapp2, staff }: Props) {
  const navigate = useNavigate();
  const supportNumber = whatsapp || SUPPORT_WHATSAPP.primary;
  const supportNumber2 = whatsapp2 || SUPPORT_WHATSAPP.secondary;
  const [plan, setPlan] = useState<{
    name: string; active: boolean; expires_at: string; remaining: number | null; unlimited: boolean;
  } | null>(null);

  useEffect(() => {
    api.get<{
      subscription: {
        package: string; status: string; expires_at: string;
        data_remaining_gb?: number | null; unlimited?: boolean;
      } | null;
    }>('/dashboard')
      .then((d) => {
        const s = d.subscription;
        setPlan(s ? {
          name: s.package,
          active: s.status === 'active' && new Date(s.expires_at).getTime() > Date.now(),
          expires_at: s.expires_at,
          remaining: s.data_remaining_gb ?? null,
          unlimited: Boolean(s.unlimited),
        } : null);
      })
      .catch(() => undefined);
  }, [lang]);

  function logout() {
    api.clearToken();
    navigate('/');
  }

  const destinations = [
    { to: '/app', icon: LayoutDashboard, label: t('dashboard') },
    { to: '/packages', icon: Package, label: t('myPackages') },
    { to: '/payments', icon: CreditCard, label: t('payments') },
    { to: '/profile', icon: UserRound, label: t('profile') },
    { to: '/settings', icon: Settings, label: t('settings') },
  ];

  const planLabel = plan?.active
    ? `${plan.name}${plan.unlimited ? '' : ` · ${plan.remaining ?? 0} GB`}`
    : t('noSubscription');

  return (
    <div className="app-shell">
      <aside className="rail" aria-label={t('mainNavigation')}>
        <NavLink to="/app" className="rail-logo" aria-label={t('vpnHome')}>
          <img src="/brand/lowe-mark.svg" alt="" width={34} height={34} />
        </NavLink>
        <nav className="rail-links">
          {destinations.map(({ to, icon: Icon, label }) => (
            <NavLink key={to} to={to} className={({ isActive }) => `rail-link${isActive ? ' active' : ''}`}>
              <Icon size={21} strokeWidth={1.9} />
              <span>{label}</span>
            </NavLink>
          ))}
        </nav>
        <div className="rail-foot">
          <a className="rail-link" href={whatsappUrl(supportNumber)} target="_blank" rel="noreferrer">
            <MessageCircle size={20} strokeWidth={1.9} /><span>{t('support')}</span>
          </a>
          <a className="rail-link" href={whatsappUrl(supportNumber2)} target="_blank" rel="noreferrer">
            <MessageCircle size={20} strokeWidth={1.9} /><span>{t('supportAlt')}</span>
          </a>
          <NavLink to="/install" className={({ isActive }) => `rail-link${isActive ? ' active' : ''}`}>
            <Download size={20} strokeWidth={1.9} /><span>{t('installTitle')}</span>
          </NavLink>
          <NavLink to="/ai-support" className={({ isActive }) => `rail-link${isActive ? ' active' : ''}`}>
            <Bot size={20} strokeWidth={1.9} /><span>{t('aiSupport')}</span>
          </NavLink>
          {staff && (
            <NavLink to="/admin" className={({ isActive }) => `rail-link${isActive ? ' active' : ''}`}>
              <Shield size={20} strokeWidth={1.9} /><span>{t('admin')}</span>
            </NavLink>
          )}
          <button className="rail-link" onClick={logout} type="button">
            <LogOut size={20} strokeWidth={1.9} /><span>{t('logout')}</span>
          </button>
        </div>
      </aside>

      <div className="app-body">
        <header className="app-header">
          <div className="app-header-brand">
            <img src="/brand/lowe-mark.svg" alt="" width={26} height={26} />
            <strong>Lowe VPN</strong>
          </div>
          <NavLink to="/packages" className={`plan-chip${plan?.active ? ' active' : ''}`}>{planLabel}</NavLink>
          <div className="top-actions">
            <button className="icon-button" onClick={() => setLang(nextLang(region, lang))} title={t('language')}>
              {lang.toUpperCase()}
            </button>
            <button className="icon-button" onClick={() => setTheme(theme === 'dark' ? 'brand' : 'dark')} title={t('theme')}>
              {theme === 'dark' ? <Moon size={18} /> : <Sun size={18} />}
            </button>
            <button className="icon-button logout-button" onClick={logout} title={t('logout')}>
              <LogOut size={18} />
            </button>
          </div>
        </header>
        <main className="shell-main">{children}</main>
      </div>

      <nav className="bottom-nav" aria-label={t('mobileNavigation')}>
        {destinations.map(({ to, icon: Icon, label }) => (
          <NavLink key={to} to={to} className={({ isActive }) => `bottom-link${isActive ? ' active' : ''}`}>
            <Icon size={21} strokeWidth={1.9} />
            <span>{label}</span>
          </NavLink>
        ))}
      </nav>

      <LoweHelper t={t} />
    </div>
  );
}

export const adminIcons = { LayoutDashboard, Package, CreditCard, Shield, Settings };
