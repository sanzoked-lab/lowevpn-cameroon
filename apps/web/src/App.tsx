import { useEffect, useState, type ReactNode } from 'react';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { api, type PublicSettings } from './api';
import { translator, type Lang } from './i18n';
import { themeVariables, type ThemeName } from './theme';
import {
  clearEntry, entryPhone, normalizeLang, regionFromUrl, REGION_PROFILES,
  saveEntry, storedRegion, type RegionId,
} from './regions';
import { Shell } from './components/Shell';
import { Landing } from './pages/Landing';
import { Auth } from './pages/Auth';
import { AdminPage } from './pages/Admin';
import { AssistantPage } from './pages/Assistant';
import { SettingsPage } from './pages/Settings';
import { PhoneGate, Welcome } from './pages/Entry';
import { InstallPage } from './pages/Install';
import {
  CheckoutPage, DashboardPage, DevicesPage, PackagesPage, PaymentsPage, ProfilePage, SupportPage,
} from './pages/Customer';

function Protected({ children, staffOnly, staff, checking }: {
  children: ReactNode; staffOnly?: boolean; staff?: boolean; checking?: boolean;
}) {
  if (!api.isAuthenticated()) return <Navigate to="/login" replace />;
  const t = translator((localStorage.getItem('lowevpn_lang') as Lang) || 'fr');
  if (staffOnly && checking) return <div className="restricted">{t('checkingAccess')}</div>;
  if (staffOnly && staff === false) return <div className="restricted">{t('restrictedAccess')}</div>;
  return <>{children}</>;
}

export default function App() {
  const initial = regionFromUrl();
  const initialRegion = initial.region || storedRegion();
  const [region, setRegion] = useState<RegionId | null>(initialRegion);
  const [prefixed, setPrefixed] = useState(initial.prefixed);
  const [entered, setEntered] = useState(() => Boolean(entryPhone()));
  const [lang, setLangState] = useState<Lang>(() =>
    normalizeLang(initialRegion || 'cm', localStorage.getItem('lowevpn_lang')),
  );
  const [theme, setTheme] = useState<ThemeName>('dark');
  const [settings, setSettings] = useState<PublicSettings | null>(null);
  const [me, setMe] = useState<{ role: string } | null>(null);
  const [authChecking, setAuthChecking] = useState(api.isAuthenticated());
  const t = translator(lang);

  function setLang(value: Lang) {
    const normalized = normalizeLang(region || 'cm', value);
    localStorage.setItem('lowevpn_lang', normalized);
    document.documentElement.lang = normalized;
    setLangState(normalized);
  }

  function chooseRegion(next: RegionId) {
    localStorage.setItem('lowevpn_region', next);
    const host = window.location.hostname.toLowerCase();
    const usePrefix = !(host.startsWith('cm.') || host.startsWith('cn.'));
    window.history.pushState({}, '', usePrefix ? `${REGION_PROFILES[next].path}/` : '/');
    setPrefixed(usePrefix);
    setRegion(next);
    setEntered(false);
    setLangState(normalizeLang(next, localStorage.getItem('lowevpn_lang')));
  }

  function backToRegions() {
    clearEntry();
    window.history.pushState({}, '', '/');
    setPrefixed(false);
    setRegion(null);
    setEntered(false);
  }

  function completeEntry(phone: string) {
    if (!region) return;
    saveEntry(region, phone);
    setEntered(true);
  }

  useEffect(() => {
    document.documentElement.lang = lang;
    document.documentElement.dataset.theme = theme;
    Object.entries(themeVariables[theme]).forEach(([key, value]) => {
      document.documentElement.style.setProperty(key, value);
    });
  }, [lang, theme]);

  useEffect(() => {
    let cancelled = false;
    let activeTimer: ReturnType<typeof setTimeout> | undefined;

    async function loadMe() {
      if (!api.isAuthenticated()) {
        setMe(null);
        setAuthChecking(false);
        return;
      }
      setAuthChecking(true);
      let timer: ReturnType<typeof setTimeout> | undefined;
      const timeout = new Promise<never>((_, reject) => {
        timer = setTimeout(() => reject(new Error('auth check timed out')), 5000);
      });
      activeTimer = timer;
      try {
        const value = await Promise.race([api.get<{ role: string }>('/me'), timeout]);
        if (!cancelled) setMe(value);
      } catch {
        api.clearToken();
        if (!cancelled) setMe(null);
      } finally {
        if (timer) clearTimeout(timer);
        activeTimer = undefined;
        if (!cancelled) setAuthChecking(false);
      }
    }

    api.get<PublicSettings>('/settings', false)
      .then((value) => { if (!cancelled) setSettings(value); })
      .catch(() => undefined);
    loadMe();
    const unsubscribe = api.onAuthChange(loadMe);
    return () => {
      cancelled = true;
      if (activeTimer) clearTimeout(activeTimer);
      unsubscribe();
    };
  }, [region]);

  if (!region) {
    return (
      <BrowserRouter key="welcome">
        <Welcome t={t} pinnedRegion={initial.region} onChoose={chooseRegion} />
      </BrowserRouter>
    );
  }

  if (!entered) {
    return (
      <BrowserRouter key={`gate-${region}`}>
        <PhoneGate t={t} region={region} onDone={completeEntry} onBack={backToRegions} />
      </BrowserRouter>
    );
  }

  const staff = me ? me.role !== 'customer' : false;
  const shell = (content: ReactNode, staffOnly = false) => (
    <Protected staff={me ? staff : undefined} checking={authChecking} staffOnly={staffOnly}>
      <Shell t={t} lang={lang} region={region} setLang={setLang} theme={theme} setTheme={setTheme}
        whatsapp={settings?.whatsapp_number} whatsapp2={settings?.whatsapp_number_2} staff={staff}>
        {content}
      </Shell>
    </Protected>
  );

  return (
    <BrowserRouter key={`${region}-${prefixed ? 'path' : 'host'}`} basename={prefixed ? `/${region}` : '/'}>
      <Routes>
        <Route path="/" element={<Landing t={t} lang={lang} region={region} setLang={setLang} theme={theme} setTheme={setTheme} />} />
        <Route path="/login" element={<Auth t={t} lang={lang} region={region} setLang={setLang} mode="login" />} />
        <Route path="/register" element={<Auth t={t} lang={lang} region={region} setLang={setLang} mode="register" />} />
        <Route path="/recover" element={<Auth t={t} lang={lang} region={region} setLang={setLang} mode="recover" />} />
        <Route path="/install" element={<InstallPage t={t} lang={lang} region={region} setLang={setLang} />} />
        <Route path="/app" element={shell(<DashboardPage t={t} lang={lang} />)} />
        <Route path="/packages" element={shell(<PackagesPage t={t} lang={lang} />)} />
        <Route path="/checkout/:slug" element={shell(<CheckoutPage t={t} lang={lang} region={region} />)} />
        <Route path="/payments" element={shell(<PaymentsPage t={t} lang={lang} />)} />
        <Route path="/devices" element={shell(<DevicesPage t={t} lang={lang} />)} />
        <Route path="/profile" element={shell(<ProfilePage t={t} lang={lang} />)} />
        <Route path="/settings" element={shell(
          <SettingsPage t={t} lang={lang} region={region} setLang={setLang} theme={theme} setTheme={setTheme}
            whatsapp={settings?.whatsapp_number} whatsapp2={settings?.whatsapp_number_2} staff={staff} />,
        )} />
        <Route path="/support" element={shell(<SupportPage t={t} lang={lang} />)} />
        <Route path="/ai-support" element={shell(<AssistantPage t={t} />)} />
        <Route path="/admin" element={shell(<AdminPage t={t} lang={lang} />, true)} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </BrowserRouter>
  );
}
