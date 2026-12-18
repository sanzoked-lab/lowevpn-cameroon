import { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { Apple, Check, Copy, Download, ExternalLink, Info, QrCode, ShieldCheck, Smartphone } from 'lucide-react';
import { QRCodeSVG } from 'qrcode.react';
import { Brand } from '../components/Brand';
import type { translator, Lang } from '../i18n';
import { nextLang, type RegionId } from '../regions';

type BeforeInstallPromptEvent = Event & { prompt: () => Promise<void>; userChoice: Promise<{ outcome: string }> };

type Props = {
  t: ReturnType<typeof translator>;
  lang: Lang;
  region: RegionId;
  setLang: (lang: Lang) => void;
};

const WIREGUARD_ANDROID = 'https://play.google.com/store/apps/details?id=com.wireguard.android';
const WIREGUARD_IOS = 'https://apps.apple.com/app/wireguard/id1441195209';
const WIREGUARD_ALL = 'https://www.wireguard.com/install/';

function detectPlatform(): 'ios' | 'android' | 'other' {
  const ua = navigator.userAgent || '';
  if (/iPad|iPhone|iPod/.test(ua) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1)) return 'ios';
  if (/Android/i.test(ua)) return 'android';
  return 'other';
}

function installPageUrl(): string {
  const url = new URL(window.location.href);
  url.search = '';
  url.hash = '';
  return url.toString();
}

export function InstallPage({ t, lang, region, setLang }: Props) {
  const [platform, setPlatform] = useState<'ios' | 'android' | 'other'>('other');
  const [promptEvent, setPromptEvent] = useState<BeforeInstallPromptEvent | null>(null);
  const [installed, setInstalled] = useState(false);
  const [copied, setCopied] = useState(false);
  const qrValue = useMemo(installPageUrl, []);

  useEffect(() => { setPlatform(detectPlatform()); }, []);

  useEffect(() => {
    const onPrompt = (event: Event) => { event.preventDefault(); setPromptEvent(event as BeforeInstallPromptEvent); };
    const onInstalled = () => { setInstalled(true); setPromptEvent(null); };
    window.addEventListener('beforeinstallprompt', onPrompt);
    window.addEventListener('appinstalled', onInstalled);
    return () => {
      window.removeEventListener('beforeinstallprompt', onPrompt);
      window.removeEventListener('appinstalled', onInstalled);
    };
  }, []);

  async function install() {
    if (!promptEvent) return;
    await promptEvent.prompt();
    const choice = await promptEvent.userChoice;
    if (choice.outcome === 'accepted') setInstalled(true);
    setPromptEvent(null);
  }

  async function copyLink() {
    try {
      await navigator.clipboard.writeText(qrValue);
    } catch {
      const input = document.createElement('textarea');
      input.value = qrValue;
      document.body.appendChild(input);
      input.select();
      document.execCommand('copy');
      document.body.removeChild(input);
    }
    setCopied(true);
    window.setTimeout(() => setCopied(false), 2000);
  }

  const wireguardUrl = platform === 'ios' ? WIREGUARD_IOS : WIREGUARD_ANDROID;

  return (
    <div className="landing install-page">
      <header className="landing-nav">
        <Brand />
        <div className="landing-actions">
          <button className="ghost-button" onClick={() => setLang(nextLang(region, lang))}>{lang.toUpperCase()}</button>
          <Link className="ghost-button" to="/login">{t('signIn')}</Link>
          <Link className="primary-button small" to="/app">{t('openDashboard')}</Link>
        </div>
      </header>

      <section className="install-hero">
        <p className="eyebrow">{platform !== 'other' ? `${t('installPlatformDetected')}: ${platform === 'ios' ? 'iOS' : 'Android'}` : 'LOWEVPN'}</p>
        <h1>{t('installTitle')}</h1>
        <p className="lead">{t('installIntro')}</p>
        {promptEvent && !installed && (
          <button className="primary-button" onClick={install}><Download size={18} /> {t('installPwaButton')}</button>
        )}
        {installed && <p className="pill successful">{t('installPwaButton')} ✓</p>}
      </section>

      <section className="install-qr" aria-label={t('installQrTitle')}>
        <div className="install-qr-card">
          <QRCodeSVG value={qrValue} size={172} bgColor="#ffffff" fgColor="#050B18" level="M" />
        </div>
        <div className="install-qr-copy">
          <span className="install-step-icon"><QrCode size={22} /></span>
          <h2>{t('installQrTitle')}</h2>
          <p>{t('installQrBody')}</p>
          <button className="ghost-button small" onClick={copyLink}>
            {copied ? <><Check size={15} /> {t('installQrCopied')}</> : <><Copy size={15} /> {t('installQrCopy')}</>}
          </button>
          <code className="install-qr-url">{qrValue}</code>
        </div>
      </section>

      <section className="install-steps">
        <article className="install-step">
          <span className="install-step-icon"><Smartphone size={22} /></span>
          <h2>{t('stepInstallApp')}</h2>
          <p>{t('stepInstallAppBody')}</p>
          {!promptEvent && <p className="muted small">{t('installNotAndroid')}</p>}
        </article>

        <article className="install-step">
          <span className="install-step-icon"><ShieldCheck size={22} /></span>
          <h2>{t('stepInstallWireguard')}</h2>
          <p>{t('stepInstallWireguardBody')}</p>
          <div className="install-links">
            <a className="primary-button small" href={wireguardUrl} target="_blank" rel="noreferrer">
              {platform === 'ios' ? <Apple size={16} /> : <Smartphone size={16} />}
              {t('installWireguardButton')} <ExternalLink size={14} />
            </a>
            <a className="ghost-button small" href={WIREGUARD_ALL} target="_blank" rel="noreferrer">
              WireGuard.com <ExternalLink size={14} />
            </a>
          </div>
        </article>

        <article className="install-step">
          <span className="install-step-icon"><QrCode size={22} /></span>
          <h2>{t('stepImportConfig')}</h2>
          <p>{t('stepImportConfigBody')}</p>
          <Link className="ghost-button small" to="/app">{t('openDashboard')} <ExternalLink size={14} /></Link>
        </article>
      </section>

      <section className="install-note">
        <Info size={18} />
        <div>
          <p>{t('installDataNote')}</p>
          {(platform === 'ios' || platform === 'other') && <p>{t('installIosNote')}</p>}
        </div>
      </section>
    </div>
  );
}
