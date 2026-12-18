import { useEffect, useState, type ReactNode } from 'react';
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { QRCodeSVG } from 'qrcode.react';
import {
  Activity, AlertCircle, ArrowDown, ArrowUp, BarChart3, CalendarClock, CheckCircle2, CreditCard,
  Download, Gauge, Gift, Globe2, Power, RefreshCw, Route, Smartphone, Trash2, WifiOff,
} from 'lucide-react';
import { api, type FridayOffer, type Package, type Payment, type PointsMe, type PricingRules, type PublicSettings, type Quote, type Subscription } from '../api';
import { statusLabel } from '../i18n';
import { formatDate } from '../utils';
import type { RegionId } from '../regions';
import type { translator } from '../i18n';
import type { Lang } from '../i18n';

type Props = { t: ReturnType<typeof translator>; lang: Lang };
type CheckoutProps = Props & { region: RegionId };

function currencyLabel(region: RegionId | undefined, settings?: PublicSettings | null): string {
  return settings?.currency_label || (region === 'cn' ? 'CNY' : 'FCFA');
}

type DashboardData = {
  user: { full_name: string; phone: string };
  subscription: Subscription | null;
  recent_payments: Payment[];
  devices: Array<{ id: number; label: string; last_seen: string | null }>;
  vpn_config_available: boolean;
  vpn_config_id: number | null;
};

export function DashboardPage({ t, lang }: Props) {
  const [data, setData] = useState<DashboardData | null>(null);
  const [vpnState, setVpnState] = useState('NOT_CONNECTED');
  const [config, setConfig] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  async function load() {
    try {
      const dashboard = await api.get<DashboardData>('/dashboard');
      setData(dashboard);
      setVpnState((await api.get<{ state: string }>('/vpn/status')).state);
      if (dashboard.vpn_config_available && dashboard.vpn_config_id) {
        try {
          const stored = await api.get<{ config_text: string }>(`/vpn/config/${dashboard.vpn_config_id}`);
          setConfig(stored.config_text);
        } catch {
          setConfig('');
        }
      } else {
        setConfig('');
      }
    } catch (e: any) {
      setError(e.message);
    }
  }

  useEffect(() => { load(); }, [lang]);

  async function provision() {
    setBusy(true);
    setError('');
    try {
      const result = await api.post<{ config_text: string }>('/vpn/provision');
      setConfig(result.config_text);
      await load();
    } catch (e: any) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  async function downloadConfig() {
    if (!data?.vpn_config_id) return;
    try {
      const result = await api.get<{ config_text: string }>(`/vpn/config/${data.vpn_config_id}`);
      const blob = new Blob([result.config_text], { type: 'text/plain' });
      const url = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = 'lowevpn-cameroon.conf';
      link.click();
      URL.revokeObjectURL(url);
    } catch (e: any) {
      setError(e.message);
    }
  }

  const sub = data?.subscription;
  const active = Boolean(sub && sub.status === 'active' && new Date(sub.expires_at).getTime() > Date.now());
  const connected = vpnState === 'CONNECTED';
  const usagePercent = sub && sub.data_total_gb > 0
    ? Math.min(100, Math.round((sub.data_used_gb / sub.data_total_gb) * 100)) : 0;

  return (
    <div className="home-page">
      <div className="home-heading">
        <div>
          <p className="eyebrow">LOWE VPN</p>
          <h1>{t('welcome')} {data?.user.full_name || '—'}</h1>
        </div>
        <button className="ghost-button small" onClick={load}><RefreshCw size={15} /> {t('refresh')}</button>
      </div>

      {!active && (
        <section className="trial-banner">
          <span className="trial-banner-icon"><Gift size={22} /></span>
          <div className="trial-banner-copy">
            <strong>{sub ? t('planInactive') : t('noSubscription')}</strong>
            <span>{t('trialBannerBody')}</span>
          </div>
          <Link className="banner-button" to="/packages">{t('seePackages')}</Link>
        </section>
      )}
      {error && <div className="notice error">{error}</div>}

      {/* The one main action: the power ring. It provisions a real WireGuard
          configuration; it never pretends a browser can open a tunnel. */}
      <section className="connect-card">
        <button
          type="button"
          className={`power-ring${connected ? ' connected' : ''}${busy ? ' busy' : ''}`}
          onClick={active ? provision : undefined}
          disabled={!active || busy}
          aria-label={t('connect')}
        >
          <span className="power-core"><Power size={62} strokeWidth={2.2} /></span>
        </button>
        <h2 className={`connect-status${connected ? ' connected' : ''}`}>
          {connected ? t('statusConnected') : busy ? t('statusConnecting') : t('notConnected')}
        </h2>
        <p className="connect-hint">{t('telemetry')}</p>
        <div className="connect-caption">
          <span>{sub ? sub.package : t('noSubscription')}</span>
          <span className="dot">·</span>
          <span>{sub ? formatDate(sub.expires_at, lang) : t('unavailable')}</span>
        </div>
        {active && !config && (
          <button className="ghost-button small" onClick={provision} disabled={busy}>
            {busy ? t('loading') : t('connect')}
          </button>
        )}
      </section>

      <DataQuotaCard sub={sub ?? null} t={t} lang={lang} />

      <div className="dash-grid">
        <DashTile icon={Gauge} title={t('tileSpeed')}>
          <div className="speed-row">
            <span><ArrowDown size={14} /> {t('download')}</span><strong>0 B/s</strong>
            <span><ArrowUp size={14} /> {t('upload')}</span><strong>0 B/s</strong>
          </div>
          <small className="tile-hint">{t('telemetry')}</small>
        </DashTile>

        <DashTile icon={BarChart3} title={t('tileTraffic')} trailing={<Link to="/payments">{t('payments')}</Link>}>
          <div className="traffic-row">
            <span>{t('remaining')}</span><strong>{sub ? (sub.unlimited ? t('unlimited') : `${sub.data_remaining_gb} GB`) : '—'}</strong>
          </div>
          <div className="traffic-bar"><span style={{ width: `${sub?.unlimited ? 0 : usagePercent}%` }} /></div>
          <small className="tile-hint">{sub
            ? (sub.unlimited ? `${sub.data_used_gb} GB ${t('used').toLowerCase()} · ${t('fairUseShort')}` : `${sub.data_used_gb} / ${sub.data_total_gb} GB ${t('used').toLowerCase()}`)
            : t('noSubscription')}</small>
        </DashTile>

        <DashTile icon={Route} title={t('mode')}>
          <div className="mode-pill"><span className="mode-dot" /> {t('modeAutomatic')}</div>
          <small className="tile-hint">{t('modeHint')}</small>
        </DashTile>

        <DashTile icon={Globe2} title={t('tileDetection')}>
          <div className={connected ? 'detect-row ok' : 'detect-row'}>
            {connected ? <CheckCircle2 size={18} /> : <WifiOff size={18} />}
            <strong>{connected ? t('detectOk') : t('detectOff')}</strong>
          </div>
          <small className="tile-hint">{t('detectHint')}</small>
        </DashTile>

        <DashTile icon={CreditCard} title={t('plan')} trailing={<Link to="/packages">{t(sub?.status === 'active' ? 'renew' : 'upgrade')}</Link>}>
          <strong className="tile-lead">{sub ? sub.package : t('noSubscription')}</strong>
          <small className="tile-hint">{sub ? `${t('expires')} ${formatDate(sub.expires_at, lang)}` : t('noSubscription')}</small>
        </DashTile>

        <DashTile icon={Smartphone} title={t('devices')} trailing={<Link to="/devices">{t('devices')}</Link>}>
          <strong className="tile-lead">{data?.devices.length ?? 0} / {sub?.device_limit ?? 0}</strong>
          <small className="tile-hint">{t('devicesHint')}</small>
        </DashTile>
      </div>

      {config && (
        <section className="panel config-panel">
          <div className="panel-head"><h2>{t('vpnConfig')}</h2><span className="pill successful">{t('configReady')}</span></div>
          <div className="config-grid">
            <textarea readOnly value={config} rows={10} aria-label={t('wireGuardConfig')} />
            <div className="qr-card">
              <QRCodeSVG value={config} size={150} bgColor="#ffffff" fgColor="#050B18" />
              <button className="ghost-button" onClick={downloadConfig}><Download size={16} /> .conf</button>
            </div>
          </div>
          <p className="muted small">{t('configHint')}</p>
        </section>
      )}

      <section className="panel">
        <div className="panel-head"><h2>{t('recentPayments')}</h2><Link to="/payments" className="ghost-button small">{t('payments')}</Link></div>
        {data?.recent_payments.length ? (
          <table className="data-table">
            <thead><tr><th>#</th><th>{t('payments')}</th><th>FCFA</th><th>{t('status')}</th><th>Date</th></tr></thead>
            <tbody>
              {data.recent_payments.map((p) => (
                <tr key={p.id}>
                  <td>{p.id}</td><td>{statusLabel(lang, p.provider)}</td><td>{(p.amount_label || p.amount_xaf.toLocaleString())}</td>
                  <td><span className={`pill ${p.status.toLowerCase()}`}>{statusLabel(lang, p.status)}</span></td>
                  <td>{formatDate(p.created_at, lang)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : <p className="muted">{t('noData')}</p>}
      </section>
    </div>
  );
}

function DashTile({ icon: Icon, title, trailing, children }: {
  icon: typeof Gauge; title: string; trailing?: ReactNode; children: ReactNode;
}) {
  return (
    <article className="dash-tile">
      <div className="dash-tile-head">
        <Icon size={18} strokeWidth={1.9} />
        <span>{title}</span>
        {trailing && <span className="dash-tile-trailing">{trailing}</span>}
      </div>
      <div className="dash-tile-body">{children}</div>
    </article>
  );
}

/** Prominent, honest quota readout: server-measured VPN bytes and real expiry. */
function DataQuotaCard({ sub, t, lang }: {
  sub: Subscription | null; t: ReturnType<typeof translator>; lang: Lang;
}) {
  const [, setTick] = useState(0);
  useEffect(() => {
    const id = window.setInterval(() => setTick((value) => value + 1), 60_000);
    return () => window.clearInterval(id);
  }, []);

  const number = new Intl.NumberFormat(
    lang === 'fr' ? 'fr-FR' : lang === 'zh' ? 'zh-CN' : 'en-US',
    { maximumFractionDigits: 2 },
  );

  if (!sub) {
    return (
      <section className="quota-card empty" aria-label={t('dataQuota')}>
        <div className="quota-main">
          <p className="eyebrow">{t('dataQuota')}</p>
          <strong className="quota-value">—</strong>
          <p className="quota-sub">{t('noSubscription')}</p>
        </div>
        <Link className="primary-button small" to="/packages">{t('seePackages')}</Link>
        <p className="quota-note">{t('quotaNote')}</p>
      </section>
    );
  }

  const isActive = sub.status === 'active' && new Date(sub.expires_at).getTime() > Date.now();
  const usedPct = sub.unlimited ? 0 : Math.min(100, Math.round((sub.data_used_gb / Math.max(sub.data_total_gb, 0.001)) * 100));
  const remaining = sub.unlimited ? t('unlimited') : `${number.format(sub.data_remaining_gb ?? 0)} GB`;
  const diff = new Date(sub.expires_at).getTime() - Date.now();
  let countdown = '';
  if (diff > 0) {
    const days = Math.floor(diff / 86_400_000);
    const hours = Math.floor((diff % 86_400_000) / 3_600_000);
    const minutes = Math.floor((diff % 3_600_000) / 60_000);
    countdown = days > 0
      ? `${days}${t('dayShort')} ${hours}${t('hourShort')}`
      : hours > 0
        ? `${hours}${t('hourShort')} ${minutes}${t('minuteShort')}`
        : `${Math.max(1, minutes)}${t('minuteShort')}`;
  }
  const ring = 2 * Math.PI * 46;

  return (
    <section className={`quota-card${isActive ? '' : ' expired'}`} aria-label={t('dataQuota')}>
      <div className="quota-main">
        <p className="eyebrow">{t('dataQuota')}</p>
        <strong className="quota-value">{remaining}</strong>
        <p className="quota-sub">
          {sub.unlimited
            ? `${t('unlimited')} · ${t('fairUseShort')}`
            : `${number.format(sub.data_remaining_gb ?? 0)} ${t('ofTotal')} ${number.format(sub.data_total_gb)} GB · ${number.format(sub.data_used_gb)} GB ${t('quotaUsed')}`}
        </p>
        <div className="quota-meta">
          <span><CalendarClock size={14} /> {t('expires')} {formatDate(sub.expires_at, lang)}</span>
          {countdown && <span className="quota-countdown">{t('expiresIn')} <strong>{countdown}</strong></span>}
          {!isActive && <span className="quota-alert"><AlertCircle size={14} /> {t('planExpired')}</span>}
        </div>
        {!isActive && <Link className="primary-button small" to="/packages">{t('renew')}</Link>}
      </div>
      <div className="quota-side" title={t('quotaUsed')}>
        <svg className="quota-ring-svg" viewBox="0 0 112 112" aria-hidden="true">
          <circle className="quota-ring-track" cx="56" cy="56" r="46" />
          <circle
            className="quota-ring-progress"
            cx="56" cy="56" r="46"
            strokeDasharray={ring}
            strokeDashoffset={ring * (1 - usedPct / 100)}
            transform="rotate(-90 56 56)"
          />
        </svg>
        <div className="quota-ring-center">
          <strong>{sub.unlimited ? '∞' : `${usedPct}%`}</strong>
          <span>{t('quotaUsed')}</span>
        </div>
      </div>
      <p className="quota-note">{t('quotaNote')}</p>
    </section>
  );
}

function PackageCard({ pkg, t }: { pkg: Package; t: (key: string) => string }) {
  const finalPrice = pkg.final_price_label || pkg.price_label;
  return (
    <article className={`package-card${pkg.unlimited ? ' unlimited' : ''}`} key={pkg.id}>
      {pkg.unlimited && <span className="package-badge">{t('unlimited')}</span>}
      {Boolean(pkg.discount_xaf) && <span className="package-discount-badge">{t('bulkOffer')}</span>}
      <p className="package-name">{pkg.name}</p>
      <p className="package-price">
        {finalPrice}
        {Boolean(pkg.discount_xaf) && <><del className="package-old-price">{pkg.price_label}</del><small className="package-save">{t('youSave')} {pkg.discount_xaf?.toLocaleString()} FCFA</small></>}
      </p>
      <p className="package-meta">{pkg.data_label} · {pkg.duration_label} · {pkg.device_limit} {t('devices').toLowerCase()}</p>
      <Link className="primary-button wide" to={`/checkout/${pkg.slug}`}>{t('buy')}</Link>
    </article>
  );
}

export function PackagesPage({ t, lang }: Props) {
  const [packages, setPackages] = useState<Package[]>([]);
  useEffect(() => { api.get<Package[]>('/packages').then(setPackages).catch(() => undefined); }, [lang]);

  const fixed = packages.filter((p) => !p.customizable && !p.unlimited && p.duration_hours >= 720);
  const short = packages.filter((p) => !p.customizable && !p.unlimited && p.duration_hours < 720);
  const unlimited = packages.filter((p) => p.unlimited);

  return (
    <div className="page-stack">
      <div className="page-title"><div><p className="eyebrow">XAF</p><h1>{t('packages')}</h1></div></div>
      <p className="muted">{t('packagesBody')}</p>
      <p className="notice success bulk-offer-banner">{t('bulkOfferLong')}</p>

      <section className="package-section">
        <h2 className="section-label">{t('durationPasses')}</h2>
        <p className="muted small">{t('durationPassesBody')}</p>
        <div className="package-grid">{short.map((pkg) => <PackageCard pkg={pkg} t={t} key={pkg.id} />)}</div>
      </section>

      <section className="package-section">
        <h2 className="section-label">{t('unlimitedPlans')}</h2>
        <p className="muted small">{t('unlimitedBody')}</p>
        <div className="package-grid">{unlimited.map((pkg) => <PackageCard pkg={pkg} t={t} key={pkg.id} />)}</div>
      </section>

      <section className="package-section">
        <h2 className="section-label">{t('monthlyData')}</h2>
        <div className="package-grid">{fixed.map((pkg) => <PackageCard pkg={pkg} t={t} key={pkg.id} />)}</div>
      </section>

      <CustomPlanBuilder t={t} lang={lang} />
    </div>
  );
}

function CustomPlanBuilder({ t, lang }: { t: (key: string) => string; lang: Lang }) {
  const [rules, setRules] = useState<PricingRules | null>(null);
  const [hours, setHours] = useState(24);
  const [gb, setGb] = useState(5);
  const [devices, setDevices] = useState(1);
  const [unlimited, setUnlimited] = useState(false);
  const [quote, setQuote] = useState<Quote | null>(null);
  const [error, setError] = useState('');

  useEffect(() => { api.get<PricingRules>('/pricing-rules').then(setRules).catch(() => undefined); }, [lang]);

  async function calculate(event: React.FormEvent) {
    event.preventDefault();
    setError(''); setQuote(null);
    try {
      setQuote(await api.post<Quote>('/packages/quote', {
        hours, data_gb: unlimited ? 1 : gb, device_limit: devices, unlimited,
      }));
    } catch (e: any) { setError(e.message); }
  }

  return (
    <section className="panel">
      <div className="panel-head"><h2>{t('customPlan')}</h2></div>
      <p className="muted small">{t('customPlanBody')}</p>
      {error && <div className="notice error">{error}</div>}
      <form className="form-stack" onSubmit={calculate}>
        <label>{t('customHours')}<input type="number" min={1} max={rules?.max_hours || 720} value={hours} onChange={(e) => setHours(Number(e.target.value))} required /></label>
        <label className="checkbox-row">
          <input type="checkbox" checked={unlimited} onChange={(e) => setUnlimited(e.target.checked)} />
          {t('customUnlimited')}
        </label>
        {!unlimited && (
          <label>{t('customData')}<input type="number" min={1} max={rules?.max_gb || 500} value={gb} onChange={(e) => setGb(Number(e.target.value))} required /></label>
        )}
        <label>{t('customDevices')}<input type="number" min={1} max={rules?.max_devices || 3} value={devices} onChange={(e) => setDevices(Number(e.target.value))} required /></label>
        <button className="ghost-button" type="submit">{t('getQuote')}</button>
      </form>
      <p className="muted small">{t('quoteRules')}</p>
      {quote && (
        <div className="notice success">
          <strong>{t('quotePrice')}: {quote.final_price_label || quote.price_label}</strong>
          {Boolean(quote.discount_xaf) && <> · <del>{quote.price_label}</del> · {t('youSave')} {(quote.discount_xaf ?? 0).toLocaleString()} FCFA</>}
          {' · '}{quote.duration_label} · {quote.data_label} · {quote.device_limit} {t('devices').toLowerCase()}
          <Link className="primary-button wide" to={`/checkout/pass-custom?hours=${hours}&gb=${unlimited ? 1 : gb}&devices=${devices}&unlim=${unlimited ? 1 : 0}`}>{t('buyCustom')}</Link>
        </div>
      )}
    </section>
  );
}

export function CheckoutPage({ t, lang, region }: CheckoutProps) {
  const { slug } = useParams();
  const [search] = useSearchParams();
  const navigate = useNavigate();
  const customHours = Number(search.get('hours')) || 0;
  const customGb = Number(search.get('gb')) || 0;
  const customDevices = Number(search.get('devices')) || 1;
  const customUnlimited = search.get('unlim') === '1';
  const [packages, setPackages] = useState<Package[]>([]);
  const [settings, setSettings] = useState<PublicSettings | null>(null);
  const [customQuote, setCustomQuote] = useState<Quote | null>(null);
  const [provider, setProvider] = useState('manual');
  const [phone, setPhone] = useState('');
  const [promo, setPromo] = useState('');
  const [result, setResult] = useState<any>(null);
  const [error, setError] = useState('');
  const [proofFile, setProofFile] = useState<File | null>(null);
  const [proofDate, setProofDate] = useState('');
  const [proofAmount, setProofAmount] = useState('');
  const [proofReference, setProofReference] = useState('');
  const [proofStatus, setProofStatus] = useState('');
  const [proofNote, setProofNote] = useState('');
  const [usePoints, setUsePoints] = useState(false);
  const [useFriday, setUseFriday] = useState(false);
  const [points, setPoints] = useState<PointsMe | null>(null);
  const [fridayOffer, setFridayOffer] = useState<FridayOffer | null>(null);

  async function submitProof(event: React.FormEvent) {
    event.preventDefault();
    if (!result || !proofFile) return;
    setError('');
    try {
      const image_base64 = await new Promise<string>((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => resolve(String(reader.result).split(',')[1] || '');
        reader.onerror = reject;
        reader.readAsDataURL(proofFile);
      });
      const response = await api.post<{ status: string; note: string }>(`/payments/${result.id}/proof`, {
        image_base64,
        file_name: proofFile.name,
        amount_xaf: proofAmount ? Number(proofAmount) : result.amount_xaf,
        date_text: proofDate || undefined,
        reference: proofReference || result.reference,
        phone: phone || undefined,
      });
      setProofStatus(response.status);
      setProofNote(response.note || '');
    } catch (e: any) {
      setError(e.message || t('error'));
    }
  }

  useEffect(() => {
    api.get<Package[]>('/packages').then((items) => {
      setPackages(items);
      const p = items.find((i) => i.slug === slug);
      if (p)       if (p) setProvider('manual');
    }).catch(() => undefined);
    api.get<PublicSettings>('/settings').then((s) => {
      setSettings(s);
      if (s.payments.length) setProvider(s.payments[0]);
    }).catch(() => undefined);
    api.get<PointsMe>('/points/me').then(setPoints).catch(() => undefined);
    api.get<FridayOffer>('/promotions/friday', false)
      .then((offer) => setFridayOffer(offer.active ? offer : null)).catch(() => undefined);
  }, [slug, lang]);

  useEffect(() => {
    if (slug !== 'pass-custom' || !customHours) return;
    api.post<Quote>('/packages/quote', {
      hours: customHours,
      data_gb: customUnlimited ? 1 : customGb || 1,
      device_limit: customDevices,
      unlimited: customUnlimited,
    }).then(setCustomQuote).catch(() => setCustomQuote(null));
  }, [slug, lang, customHours, customGb, customDevices, customUnlimited]);

  const pkg = packages.find((p) => p.slug === slug);
  const displayPrice = customQuote?.final_price_label || pkg?.final_price_label || customQuote?.price_label || pkg?.price_label || '—';

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setError('');
    if (!pkg) return;
    if (pkg.customizable && (!customHours || (!customUnlimited && !customGb))) {
      setError(t('noQuote'));
      return;
    }
    try {
      setResult(await api.post('/payments/purchase', {
        package_id: pkg.id, provider, phone, promo_code: promo || undefined,
        use_points: usePoints, friday_promo: useFriday,
        idempotency_key: crypto.randomUUID(),
        ...(pkg.customizable ? {
          custom_hours: customHours,
          custom_data_gb: customGb,
          custom_unlimited: customUnlimited,
          custom_device_limit: customDevices,
        } : {}),
      }));
    } catch (e: any) {
      setError(e.message);
    }
  }

  return (
    <div className="page-stack narrow">
      <div className="page-title"><div><p className="eyebrow">{currencyLabel(region, settings)}</p><h1>{t('checkout')}</h1></div></div>
      {error && <div className="notice error">{error}</div>}
      {!pkg ? <p className="muted">{t('loading')}</p> : (
        <section className="panel">
          <div className="checkout-summary">
            <div><span>{pkg.name}</span><strong>{displayPrice}</strong>
              {Boolean(pkg.discount_xaf || customQuote?.discount_xaf) && (
                <small className="package-save">
                  {t('youSave')} {(customQuote?.discount_xaf ?? pkg.discount_xaf ?? 0).toLocaleString()} {currencyLabel(region, settings)}
                  {' · '}{t('bulkOffer')}
                </small>
              )}
            </div>
            <div><span>{pkg.customizable ? (customUnlimited ? t('unlimited') : `${customGb || '—'} GB`) : pkg.data_label}</span>
              <small>{pkg.customizable
                ? `${customHours || '—'} h · ${customDevices} ${t('devices').toLowerCase()}`
                : `${pkg.duration_label} · ${pkg.device_limit} ${t('devices').toLowerCase()}`}</small></div>
          </div>
          <form className="form-stack" onSubmit={submit}>
            <label>{t('chooseProvider')}
              <select value={provider} onChange={(e) => setProvider(e.target.value)}>
                {(settings?.payments || ['manual']).map((p) => (
                  <option value={p} key={p}>{statusLabel(lang, p)}</option>
                ))}
              </select>
            </label>
            <label>{t('payPhone')}
              <input value={phone} onChange={(e) => setPhone(e.target.value)} placeholder={region === 'cn' ? '+86 138 0000 0000' : '+237 6XX XXX XXX'} required />
            </label>
            <label>{t('promoCode')}
              <input value={promo} onChange={(e) => setPromo(e.target.value)} placeholder="WELCOME500" />
            </label>
            {region === 'cm' && points && points.balance > 0 && (
              <label className="check-row">
                <input type="checkbox" checked={usePoints} onChange={(e) => setUsePoints(e.target.checked)} />
                {t('usePoints')} ({points.balance} · {points.value_xaf.toLocaleString()} FCFA)
              </label>
            )}
            {fridayOffer && (
              <label className="check-row friday-check">
                <input type="checkbox" checked={useFriday} onChange={(e) => setUseFriday(e.target.checked)} />
                {t('fridayFlash')} −{fridayOffer.discount_percent}% · {fridayOffer.remaining} {t('fridayLeft')}
              </label>
            )}
            <button className="primary-button wide" type="submit">{t('initiate')}</button>
          </form>
          {settings && (settings.deposit_numbers?.mtn_momo || settings.deposit_numbers?.orange_money) && (
            <div className="notice">
              <strong>{t('depositNumbers')}</strong>
              {settings.deposit_numbers.mtn_momo && <div>MTN MoMo: {settings.deposit_numbers.mtn_momo}</div>}
              {settings.deposit_numbers.orange_money && <div>Orange Money: {settings.deposit_numbers.orange_money}</div>}
              {settings.deposit_numbers.note && <div className="muted">{settings.deposit_numbers.note}</div>}
            </div>
          )}
          {region === 'cn' ? (
            <div className="qr-payment">
              <p className="muted">{t('qrPaymentNote')}</p>
              <div className="qr-grid">
                {settings?.qr_codes?.alipay && (
                  <div><img src={settings.qr_codes.alipay} alt="Alipay QR" /><span>Alipay</span></div>
                )}
                {settings?.qr_codes?.wechat && (
                  <div><img src={settings.qr_codes.wechat} alt="WeChat Pay QR" /><span>WeChat Pay</span></div>
                )}
              </div>
            </div>
          ) : provider === 'manual' && <p className="notice">{t('manualNote')}</p>}
        </section>
      )}
      {result && (
        <section className="panel success-panel">
          <CreditCard size={28} />
          <h2>{t('pending')}</h2>
          <p>{result.instructions}</p>
          <p className="muted small">Reference: {result.reference} · {result.amount_label || `${result.amount_xaf.toLocaleString()} ${currencyLabel(region, settings)}`}
            {result.discount_xaf ? ` · ${t('totalDiscount')}: ${result.discount_xaf.toLocaleString()} ${currencyLabel(region, settings)}` : ''}
            {result.bulk_discount_xaf ? ` (${t('bulkOffer')})` : ''}</p>
          <form className="form-stack proof-form" onSubmit={submitProof}>
            <h3>{t('attachProof')}</h3>
            <p className="muted small">{t('proofHint')}</p>
            <label>{t('attachProof')}
              <input type="file" accept="image/png,image/jpeg,image/webp"
                onChange={(e) => setProofFile(e.target.files?.[0] || null)} required />
            </label>
            <label>{t('receiptAmount')}
              <input type="number" min="1" value={proofAmount}
                onChange={(e) => setProofAmount(e.target.value)} placeholder={String(result.amount_xaf)} />
            </label>
            <label>{t('receiptDate')}
              <input type="datetime-local" value={proofDate} onChange={(e) => setProofDate(e.target.value)} />
            </label>
            <label>{t('receiptReference')}
              <input value={proofReference} onChange={(e) => setProofReference(e.target.value)}
                placeholder={result.reference} />
            </label>
            <button className="primary-button" type="submit" disabled={!proofFile}>{t('attachProof')}</button>
          </form>
          {proofStatus && (
            <div className={`notice ${proofStatus === 'verified' ? 'success' : ''}`}>
              <strong>{t('proofStatus')}: {proofStatus}</strong>
              {proofNote && <p className="muted small">{proofNote}</p>}
            </div>
          )}
          <button className="ghost-button" onClick={() => navigate('/app')}>{t('backDashboard')}</button>
        </section>
      )}
    </div>
  );
}

export function PaymentsPage({ t, lang, region }: Props & { region?: RegionId }) {
  const [items, setItems] = useState<Payment[]>([]);
  useEffect(() => { api.get<Payment[]>('/payments').then(setItems).catch(() => undefined); }, [lang]);
  return (
    <div className="page-stack">
      <div className="page-title"><div><p className="eyebrow">{t('ledgerEyebrow')}</p><h1>{t('payments')}</h1></div></div>
      {items.length ? (
        <section className="panel">
          <table className="data-table">
            <thead><tr><th>#</th><th>{t('colProvider')}</th><th>{currencyLabel(region)}</th><th>{t('status')}</th><th>{t('dateLabel')}</th></tr></thead>
            <tbody>{items.map((p) => (
              <tr key={p.id}><td>{p.id}</td><td>{statusLabel(lang, p.provider)}</td><td>{(p.amount_label || p.amount_xaf.toLocaleString())}</td>
                <td><span className={`pill ${p.status.toLowerCase()}`}>{statusLabel(lang, p.status)}</span></td><td>{formatDate(p.created_at, lang)}</td></tr>
            ))}</tbody>
          </table>
        </section>
      ) : <p className="muted">{t('noData')}</p>}
    </div>
  );
}

export function DevicesPage({ t, lang }: Props) {
  const [items, setItems] = useState<Array<{ id: number; label: string; public_key: string; active: boolean }>>([]);
  const [key, setKey] = useState('');
  const [error, setError] = useState('');
  async function load() { setItems(await api.get('/devices')); }
  useEffect(() => { load().catch((e) => setError(e.message)); }, [lang]);
  async function add(event: React.FormEvent) {
    event.preventDefault();
    try { await api.post('/devices', { public_key: key, label: 'Android' }); setKey(''); await load(); }
    catch (e: any) { setError(e.message); }
  }
  async function remove(id: number) {
    try { await api.delete(`/devices/${id}`); await load(); }
    catch (e: any) { setError(e.message); }
  }
  return (
    <div className="page-stack">
      <div className="page-title"><div><p className="eyebrow">+237</p><h1>{t('devices')}</h1></div></div>
      {error && <div className="notice error">{error}</div>}
      <section className="panel">
        <form className="inline-form" onSubmit={add}>
          <input value={key} onChange={(e) => setKey(e.target.value)} placeholder={t('wireGuardKey')} required />
          <button className="primary-button" type="submit"><Smartphone size={16} /> {t('add')}</button>
        </form>
        <div className="device-list">
          {items.map((d) => <div key={d.id}><strong>{d.label}</strong><code>{d.public_key.slice(0, 28)}…</code><span className={`pill ${d.active ? 'successful' : 'failed'}`}>{d.active ? t('activeLabel') : t('inactiveLabel')}</span>{d.active && <button className="ghost-button tiny" onClick={() => remove(d.id)} title={t('withdraw')}><Trash2 size={14} /></button>}</div>)}
        </div>
      </section>
    </div>
  );
}

export function ProfilePage({ t, lang }: Props) {
  const [me, setMe] = useState<any>(null);
  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [totpSecret, setTotpSecret] = useState('');
  const [totpCode, setTotpCode] = useState('');
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');

  async function load() {
    try {
      const value = await api.get<any>('/me');
      setMe(value);
      setFullName(value.full_name || '');
      setEmail(value.email || '');
    } catch (e: any) { setError(e.message); }
  }
  useEffect(() => { load(); }, [lang]);

  async function saveProfile(event: React.FormEvent) {
    event.preventDefault();
    setError(''); setMessage('');
    try {
      await api.patch('/me', { full_name: fullName, email: email || null });
      setMessage(t('profileSaved'));
      await load();
    } catch (e: any) { setError(e.message); }
  }

  async function savePassword(event: React.FormEvent) {
    event.preventDefault();
    setError(''); setMessage('');
    try {
      await api.post('/me/password', { current_password: currentPassword, new_password: newPassword });
      setMessage(t('profileSaved'));
      setCurrentPassword(''); setNewPassword('');
    } catch (e: any) { setError(e.message); }
  }

  async function setupTotp() {
    setError(''); setMessage('');
    try {
      const result = await api.post<{ secret: string }>('/me/totp/setup');
      setTotpSecret(result.secret);
    } catch (e: any) { setError(e.message); }
  }

  async function toggleTotp(enable: boolean) {
    setError(''); setMessage('');
    try {
      await api.post(enable ? '/me/totp/enable' : '/me/totp/disable', { code: totpCode });
      setTotpCode(''); setTotpSecret('');
      setMessage(t('saved'));
      await load();
    } catch (e: any) { setError(e.message); }
  }

  return (
    <div className="page-stack narrow">
      <div className="page-title"><div><p className="eyebrow">{t('accountEyebrow')}</p><h1>{t('profile')}</h1></div></div>
      {error && <div className="notice error">{error}</div>}
      {message && <div className="notice success">{message}</div>}
      <section className="panel">
        {!me ? <p className="muted">{t('loading')}</p> : (
          <>
            <dl className="detail-list">
              <div><dt>{t('phoneLabel')}</dt><dd>{me.phone}</dd></div>
              <div><dt>{t('roleLabel')}</dt><dd>{statusLabel(lang, me.role)}</dd></div>
              <div><dt>{t('twoFactorLabel')}</dt><dd>{me.totp_enabled ? t('enabled') : t('disabled')}</dd></div>
            </dl>
            <form className="form-stack" onSubmit={saveProfile}>
              <label>{t('fullName')}<input value={fullName} onChange={(e) => setFullName(e.target.value)} /></label>
              <label>{t('email')}<input type="email" value={email} onChange={(e) => setEmail(e.target.value)} /></label>
              <button className="primary-button" type="submit">{t('save')}</button>
            </form>
          </>
        )}
      </section>
      <section className="panel">
        <h2>{t('changePassword')}</h2>
        <form className="form-stack" onSubmit={savePassword}>
          <label>{t('currentPassword')}<input type="password" value={currentPassword} onChange={(e) => setCurrentPassword(e.target.value)} required /></label>
          <label>{t('newPassword')}<input type="password" value={newPassword} onChange={(e) => setNewPassword(e.target.value)} minLength={8} required /></label>
          <button className="primary-button" type="submit">{t('save')}</button>
        </form>
      </section>
      <section className="panel">
        <h2>{t('twoFactor')}</h2>
        {!totpSecret && !me?.totp_enabled && <button className="ghost-button" onClick={setupTotp}>{t('setupTwoFactor')}</button>}
        {totpSecret && <p className="notice"><strong>{totpSecret}</strong><br />{t('totpHint')}</p>}
        {(totpSecret || me?.totp_enabled) && (
          <form className="form-stack" onSubmit={(e) => { e.preventDefault(); toggleTotp(!me?.totp_enabled); }}>
            <label>{t('otpCode')}<input value={totpCode} onChange={(e) => setTotpCode(e.target.value)} maxLength={6} required /></label>
            <button className="primary-button" type="submit">{me?.totp_enabled ? t('disableTwoFactor') : t('setupTwoFactor')}</button>
          </form>
        )}
      </section>
    </div>
  );
}

export function SupportPage({ t, lang }: Props) {
  const [tickets, setTickets] = useState<any[]>([]);
  const [subject, setSubject] = useState('');
  const [category, setCategory] = useState('general');
  const [body, setBody] = useState('');
  const [selected, setSelected] = useState<number | null>(null);
  const [detail, setDetail] = useState<any>(null);
  const [reply, setReply] = useState('');
  const [error, setError] = useState('');

  async function load() {
    try { setTickets(await api.get<any[]>('/support/tickets')); }
    catch (e: any) { setError(e.message); }
  }
  useEffect(() => { load(); }, [lang]);

  async function open(id: number) {
    setSelected(id);
    try { setDetail(await api.get(`/support/tickets/${id}`)); }
    catch (e: any) { setError(e.message); }
  }

  async function create(event: React.FormEvent) {
    event.preventDefault(); setError('');
    try {
      await api.post('/support/tickets', { subject, category, body });
      setSubject(''); setBody(''); await load();
    } catch (e: any) { setError(e.message); }
  }

  async function sendReply(event: React.FormEvent) {
    event.preventDefault(); setError('');
    if (!selected) return;
    try {
      setDetail(await api.post(`/support/tickets/${selected}/reply`, { body: reply }));
      setReply(''); await load();
    } catch (e: any) { setError(e.message); }
  }

  return (
    <div className="page-stack">
      <div className="page-title"><div><p className="eyebrow">{t('supportEyebrow')}</p><h1>{t('newTicket')}</h1></div></div>
      {error && <div className="notice error">{error}</div>}
      <section className="panel">
        <form className="form-stack" onSubmit={create}>
          <label>{t('subject')}<input value={subject} onChange={(e) => setSubject(e.target.value)} minLength={3} required /></label>
          <label>{t('ticketCategory')}
            <select value={category} onChange={(e) => setCategory(e.target.value)}>
              <option value="general">{t('categoryGeneral')}</option><option value="payment">{t('categoryPayment')}</option>
              <option value="vpn">{t('categoryVpn')}</option><option value="account">{t('categoryAccount')}</option>
            </select>
          </label>
          <label>{t('message')}<textarea value={body} onChange={(e) => setBody(e.target.value)} rows={4} required /></label>
          <button className="primary-button" type="submit">{t('create')}</button>
        </form>
      </section>
      <section className="panel">
        <h2>{t('support')}</h2>
        {tickets.length ? <div className="device-list">{tickets.map((ticket) => (
          <button key={ticket.id} className="ticket-row" onClick={() => open(ticket.id)}>
            <strong>#{ticket.id} {ticket.subject}</strong><span className={`pill ${ticket.status}`}>{statusLabel(lang, ticket.status)}</span>
          </button>
        ))}</div> : <p className="muted">{t('noTickets')}</p>}
        {detail && (
          <div className="ticket-detail">
            {detail.messages.map((m: any) => (
              <div key={m.id} className="ticket-message"><strong>{statusLabel(lang, m.author_role)}</strong><p>{m.body}</p></div>
            ))}
            {detail.status !== 'closed' && (
              <form className="form-stack" onSubmit={sendReply}>
                <label>{t('reply')}<textarea value={reply} onChange={(e) => setReply(e.target.value)} rows={3} required /></label>
                <button className="primary-button" type="submit">{t('reply')}</button>
              </form>
            )}
          </div>
        )}
      </section>
    </div>
  );
}

export function ActivityIcon() { return <Activity size={16} />; }
