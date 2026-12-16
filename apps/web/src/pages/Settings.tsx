import { Link, useNavigate } from 'react-router-dom';
import { Bot, ChevronRight, Globe2, LogOut, MessageCircle, Moon, Shield, Smartphone, Sun } from 'lucide-react';
import { api } from '../api';
import type { translator, Lang } from '../i18n';
import type { ThemeName } from '../theme';
import { clearEntry, langLabel, nextLang, type RegionId } from '../regions';
import { SUPPORT_WHATSAPP, whatsappUrl } from '../utils';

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
