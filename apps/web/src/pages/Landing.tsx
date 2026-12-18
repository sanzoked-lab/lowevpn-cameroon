import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { ArrowRight, CheckCircle2, LockKeyhole, Radio, Smartphone, MessageCircle, ShieldCheck, Star, Users } from 'lucide-react';
import { api, type FridayOffer, type Package, type PublicSettings } from '../api';
import { Brand } from '../components/Brand';
import type { translator } from '../i18n';
import type { Lang } from '../i18n';
import type { ThemeName } from '../theme';
import { nextLang, REGION_PROFILES, type RegionId } from '../regions';
import { LOWE_COMMUNITY_URL, SUPPORT_WHATSAPP, whatsappUrl } from '../utils';

// The reference LoweVPN hero highlights its final word in seal red.
function highlightLastWord(text: string) {
  const words = text.split(' ');
  if (words.length < 2) return text;
  const last = words.pop()!;
  return <>{words.join(' ')} <span className="hero-highlight">{last}</span></>;
}

type Props = {
  t: ReturnType<typeof translator>;
  lang: Lang;
  region?: RegionId;
  setLang: (lang: Lang) => void;
  theme: ThemeName;
  setTheme: (theme: ThemeName) => void;
  onChooseRegion?: () => void;
};

export function Landing({ t, lang, region = 'cm', setLang, theme, setTheme, onChooseRegion }: Props) {
  const [packages, setPackages] = useState<Package[]>([]);
  const [settings, setSettings] = useState<PublicSettings | null>(null);
  const [friday, setFriday] = useState<FridayOffer | null>(null);
  const [tick, setTick] = useState(0);
  const [error, setError] = useState('');

  useEffect(() => {
    api.get<Package[]>('/packages', false).then(setPackages).catch((e) => setError(e.message));
    api.get<PublicSettings>('/settings', false).then(setSettings).catch(() => undefined);
    api.get<FridayOffer>('/promotions/friday', false)
      .then((offer) => setFriday(offer.active ? offer : null)).catch(() => undefined);
  }, [lang]);

  useEffect(() => {
    if (!friday) return;
    const timer = window.setInterval(() => setTick((value) => value + 1), 1000);
    return () => window.clearInterval(timer);
  }, [friday]);

  void tick; // re-render every second so the countdown moves
  const secondsLeft = friday?.ends_at
    ? Math.max(0, Math.floor((new Date(friday.ends_at).getTime() - Date.now()) / 1000))
    : 0;
  const countdown = `${String(Math.floor(secondsLeft / 3600)).padStart(2, '0')}:${String(Math.floor(secondsLeft % 3600 / 60)).padStart(2, '0')}:${String(secondsLeft % 60).padStart(2, '0')}`;

  const profile = REGION_PROFILES[region];
  const supportNumber = settings?.support?.whatsapp || settings?.whatsapp_number || SUPPORT_WHATSAPP.primary;
  const supportNumber2 = settings?.support?.whatsapp_2 || settings?.whatsapp_number_2 || SUPPORT_WHATSAPP.secondary;
  const isChina = region === 'cn';
  const tagline = isChina ? t('cnTagline') : t('tagline');
  const heroTitle = isChina ? t('cnHeroTitle') : t('heroTitle');
  const heroBody = isChina ? t('cnHeroBody') : t('heroBody');

  return (
    <div className="landing">
      <header className="landing-nav">
        <Brand />
        <div className="landing-actions">
          {onChooseRegion && (
            <button className="ghost-button" onClick={onChooseRegion} title={t('changeRegion')}>
              {REGION_PROFILES[region].flag} {REGION_PROFILES[region].currencyLabel}
            </button>
          )}
          <button className="ghost-button" onClick={() => setLang(nextLang(region, lang))}>{lang.toUpperCase()}</button>
          <button className="ghost-button" onClick={() => setTheme(theme === 'dark' ? 'brand' : 'dark')} title={t('theme')}>
            {theme === 'dark' ? '◐' : '◑'}
          </button>
          <Link className="ghost-button" to="/install">{t('installTitle')}</Link>
          <Link className="ghost-button" to="/login">{t('signIn')}</Link>
          <Link className="primary-button small" to="/register">{t('getStarted')}</Link>
        </div>
      </header>

      <section className="hero">
        <div className="hero-glow" />
        <div className="hero-copy">
          <p className="eyebrow">{tagline}</p>
          <h1>{highlightLastWord(heroTitle)}</h1>
          <p className="lead">{heroBody}</p>
          <div className="hero-cta">
            <Link className="primary-button" to="/register">{t('getStarted')} <ArrowRight size={18} /></Link>
            <a className="ghost-button" href="#packages">{t('seePackages')}</a>
          </div>
          <div className="trust-row">
            <span><ShieldCheck size={16} /> OTP</span>
            <span><Radio size={16} /> WireGuard</span>
            <span><Smartphone size={16} /> {t('androidFirst')}</span>
          </div>
        </div>
        <div className="hero-art">
          <div className="orbit orbit-one" />
          <div className="orbit orbit-two" />
          <div className="mascot-card">
            <img src="/brand/lowe-mascot.svg" alt="Lowe mascot" />
            <div className="mascot-badge"><LockKeyhole size={20} /> {t('secureTunnel')}</div>
          </div>
        </div>
      </section>

      {friday && (
        <section className="friday-banner" aria-label={t('fridayFlash')}>
          <div className="friday-pulse" />
          <div>
            <p className="eyebrow">{t('fridayOnly')}</p>
            <h2>{t('fridayFlash')} −{friday.discount_percent}%</h2>
            <p className="muted">{t('fridayEnds')} · {friday.remaining} {t('fridayLeft')}</p>
          </div>
          <div className="friday-right">
            <span className="friday-clock">{countdown}</span>
            <a className="primary-button" href="#packages">{t('seePackages')} <ArrowRight size={18} /></a>
          </div>
        </section>
      )}

      <section className="section" id="packages">
        <div className="section-head">
          <div>
            <p className="eyebrow">{settings?.currency_label || profile.currencyLabel} · {settings?.region_label || t(profile.labelKey)}</p>
            <h2>{t('packages')}</h2>
            <p className="muted">{t('packagesBody')}</p>
            {settings?.pricing_note && <p className="muted small">{settings.pricing_note}</p>}
          </div>
          {!isChina && (
            <div className="support-links">
              <a className="whatsapp-link" href={whatsappUrl(supportNumber)} target="_blank" rel="noreferrer">
                <MessageCircle size={18} /> {t('support')}
              </a>
              <a className="whatsapp-link" href={whatsappUrl(supportNumber2)} target="_blank" rel="noreferrer">
                <MessageCircle size={18} /> {t('supportAlt')}
              </a>
            </div>
          )}
        </div>
        {error && <div className="notice error">{error}</div>}
        <div className="package-grid">
          {packages.map((pkg) => (
            <article className={`package-card ${pkg.promotional ? 'featured' : ''}`} key={pkg.id}>
              {pkg.promotional && <span className="ribbon">{t('promo')}</span>}
              {!pkg.customizable && Boolean(pkg.discount_xaf) && <span className="package-discount-badge">{t('bulkOffer')}</span>}
              <p className="package-name">{pkg.name}</p>
              <p className="package-price">
                {pkg.customizable ? t('getStarted') : (pkg.final_price_label || pkg.price_label)}
                {!pkg.customizable && Boolean(pkg.discount_xaf) && <><del className="package-old-price">{pkg.price_label}</del><small className="package-save">{t('youSave')} {pkg.discount_xaf?.toLocaleString()} {settings?.currency_label || profile.currencyLabel}</small></>}
              </p>
              <p className="package-meta">{pkg.customizable ? t('customPlan') : `${pkg.data_label} · ${pkg.duration_label}`}</p>
              <p className="muted small">{pkg.description}</p>
              {pkg.purchasable === false ? (
                <button className="primary-button wide" type="button" disabled>{t('cnPurchaseDisabled')}</button>
              ) : (
                <Link className="primary-button wide" to={pkg.customizable ? '/register' : `/checkout/${pkg.slug}`}>
                  {pkg.customizable ? t('getStarted') : t('buy')}
                </Link>
              )}
            </article>
          ))}
        </div>
      </section>

      <section className="section region-config">
        <p className="eyebrow">{settings?.region_label || t(profile.labelKey)}</p>
        <h2>{t('regionNotice')}</h2>
        <div className="region-config-grid">
          <div>
            <p className="config-label">{t('serverLabel')}</p>
            <p>{settings?.server_label || t(profile.serverLabelKey)}</p>
          </div>
          <div>
            <p className="config-label">{t('paymentMethodsLabel')}</p>
            <p>{(settings?.payment_methods || []).map((method) => method.label).join(' · ') || t('unavailable')}</p>
          </div>
          <div>
            <p className="config-label">{t('supportLabel')}</p>
            <p>{isChina
              ? [settings?.support?.wechat, settings?.support?.email].filter(Boolean).join(' · ') || t('unavailable')
              : [supportNumber, supportNumber2].filter(Boolean).join(' · ')}</p>
          </div>
        </div>
        {settings?.terms && <p className="muted small">{settings.terms}</p>}
      </section>

      <section className="section split">
        <div>
          <p className="eyebrow">{t('infrastructureEyebrow')}</p>
          <h2>{t('vpnTitle')}</h2>
          <p className="muted">{t('vpnBody')}</p>
        </div>
        <div className="glass-list">
          {[t('benefit1'), t('benefit2'), t('benefit3'), t('benefit4')].map((item) => (
            <div key={item}><CheckCircle2 size={18} /> <span>{item}</span></div>
          ))}
        </div>
      </section>

      <section className="section faq">
        <p className="eyebrow">FAQ</p>
        <h2>{t('faq')}</h2>
        <div className="faq-grid">
          {[1, 2, 3].map((n) => (
            <details key={n}>
              <summary>{t(`faq${n}q`)}</summary>
              <p>{t(`faq${n}a`)}</p>
            </details>
          ))}
        </div>
      </section>

      <section className="section community-section">
        <div>
          <p className="eyebrow"><Users size={15} /> {t('communityTitle')}</p>
          <h2>{t('communityTitle')}</h2>
          <p className="muted">{t('communityBody')}</p>
          <div className="community-actions">
            <a className="primary-button" href={LOWE_COMMUNITY_URL} target="_blank" rel="noreferrer">
              <MessageCircle size={17} /> {t('communityOpen')} <ArrowRight size={17} />
            </a>
            <span className="community-hint"><Star size={15} /> {t('feedbackTitle')}</span>
          </div>
        </div>
        <a className="community-qr" href={LOWE_COMMUNITY_URL} target="_blank" rel="noreferrer">
          <img src="/community/whatsapp.jpg" alt={t('communityQrAlt')} />
        </a>
      </section>

      <footer className="landing-footer">
        <Brand compact />
        <span>LOWEVPN · {settings?.currency_label || profile.currencyLabel} · {profile.dialCode}</span>
      </footer>
    </div>
  );
}
