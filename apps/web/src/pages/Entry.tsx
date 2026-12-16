import { useState } from 'react';
import { ArrowRight, Globe2, MapPin, ShieldCheck, Smartphone } from 'lucide-react';
import { Brand } from '../components/Brand';
import type { translator } from '../i18n';
import { normalizeEntryPhone, REGION_ORDER, REGION_PROFILES, type RegionId } from '../regions';

export function Welcome({ t, pinnedRegion, onChoose }: {
  t: ReturnType<typeof translator>;
  pinnedRegion: RegionId | null;
  onChoose: (region: RegionId) => void;
}) {
  return (
    <div className="entry-page">
      <div className="entry-orb entry-orb-a" />
      <div className="entry-orb entry-orb-b" />
      <header className="entry-header">
        <Brand />
        <span className="entry-secure"><ShieldCheck size={16} /> {t('secureTunnel')}</span>
      </header>

      <main className="entry-main">
        <p className="eyebrow">{t('chooseRegionEyebrow')}</p>
        <h1>{t('chooseRegionTitle')}</h1>
        <p className="entry-lead">{t('chooseRegionBody')}</p>

        <div className="region-grid">
          {REGION_ORDER.map((id) => {
            const profile = REGION_PROFILES[id];
            return (
              <button
                key={id}
                type="button"
                className={`region-card ${pinnedRegion === id ? 'pinned' : ''}`}
                onClick={() => onChoose(id)}
              >
                <span className="region-flag" aria-hidden="true">{profile.flag}</span>
                <span className="region-card-top">
                  <span className="region-label">{t(profile.labelKey)}</span>
                  <span className="region-host">{profile.host}</span>
                </span>
                <span className="region-desc">{t(profile.descriptionKey)}</span>
                <span className="region-meta">
                  <span><Globe2 size={15} /> {profile.languages.map((l) => l.toUpperCase()).join(' / ')}</span>
                  <span><MapPin size={15} /> {profile.currencyLabel}</span>
                  <span><Smartphone size={15} /> {profile.dialCode}</span>
                </span>
                <span className="region-continue">{t('continueButton')} <ArrowRight size={18} /></span>
              </button>
            );
          })}
        </div>
      </main>

      <footer className="entry-footer">LOWEVPN · {t('chooseRegionEyebrow')}</footer>
    </div>
  );
}

export function PhoneGate({ t, region, onDone, onBack }: {
  t: ReturnType<typeof translator>;
  region: RegionId;
  onDone: (phone: string) => void;
  onBack: () => void;
}) {
  const profile = REGION_PROFILES[region];
  const [value, setValue] = useState('');
  const [error, setError] = useState('');

  function submit(event: React.FormEvent) {
    event.preventDefault();
    const normalized = normalizeEntryPhone(region, value);
    if (!normalized) {
      setError(t('invalidEntryPhone'));
      return;
    }
    onDone(normalized);
  }

  return (
    <div className="entry-page gate-page">
      <div className="entry-orb entry-orb-a" />
      <header className="entry-header">
        <Brand />
        <button type="button" className="ghost-button" onClick={onBack}>{t('changeRegion')}</button>
      </header>

      <main className="gate-card">
        <div className="gate-icon">{profile.flag}</div>
        <p className="eyebrow">{t(profile.serverLabelKey)}</p>
        <h1>{t('enterNumberTitle')}</h1>
        <p className="muted">{t('enterNumberBody')}</p>
        {error && <div className="notice error">{error}</div>}
        <form onSubmit={submit} className="form-stack gate-form">
          <label>{profile.dialCode} {t('number')}
            <input
              autoFocus
              inputMode="tel"
              value={value}
              onChange={(event) => { setValue(event.target.value); setError(''); }}
              placeholder={profile.phonePlaceholder}
              required
            />
          </label>
          <p className="muted small">{region === 'cm' ? t('phoneGateHintCm') : t('phoneGateHintCn')}</p>
          <button type="submit" className="primary-button wide">
            {t('continueButton')} <ArrowRight size={18} />
          </button>
        </form>
      </main>
    </div>
  );
}
