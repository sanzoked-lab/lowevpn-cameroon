import { useEffect, useState } from 'react';
import { CheckCircle2, Users, Package as PackageIcon, CreditCard, Server, Settings as SettingsIcon, FileText, Shield, LifeBuoy, Tag, Download, Trash2, Eye, Gift } from 'lucide-react';
import { api, type Payment } from '../api';
import { formatDate } from '../utils';
import type { translator } from '../i18n';
import type { Lang } from '../i18n';

type Props = { t: ReturnType<typeof translator>; lang: Lang };
type Tab = 'overview' | 'customers' | 'packages' | 'payments' | 'servers' | 'settings' | 'finance' | 'audit' | 'staff' | 'support' | 'promos' | 'withdrawals';

type Overview = {
  customers: number; active_subscriptions: number; data_sold_gb: number; bandwidth_bytes: number;
  daily_revenue_xaf: number; monthly_revenue_xaf: number; successful_transactions: number;
  failed_transactions: number; pending_payments: number; active_vpn_servers: number; server_health: string;
};

export function AdminPage({ t, lang }: Props) {
  const [tab, setTab] = useState<Tab>('overview');
  const [overview, setOverview] = useState<Overview | null>(null);
  const [customers, setCustomers] = useState<any[]>([]);
  const [packages, setPackages] = useState<any[]>([]);
  const [payments, setPayments] = useState<Payment[]>([]);
  const [servers, setServers] = useState<any[]>([]);
  const [whatsapp, setWhatsapp] = useState('');
  const [whatsapp2, setWhatsapp2] = useState('');
  const [depositMtn, setDepositMtn] = useState('');
  const [depositOrange, setDepositOrange] = useState('');
  const [depositNote, setDepositNote] = useState('');
  const [audit, setAudit] = useState<any[]>([]);
  const [staff, setStaff] = useState<any[]>([]);
  const [tickets, setTickets] = useState<any[]>([]);
  const [promos, setPromos] = useState<any[]>([]);
  const [withdrawals, setWithdrawals] = useState<any[]>([]);
  const [promoCode, setPromoCode] = useState('');
  const [promoDiscount, setPromoDiscount] = useState(500);
  const [error, setError] = useState('');
  const [saved, setSaved] = useState('');
  const [approvalUrl, setApprovalUrl] = useState('');

  async function load() {
    try {
      if (tab === 'overview') setOverview(await api.get('/admin/overview'));
      if (tab === 'customers') setCustomers(await api.get('/admin/customers'));
      if (tab === 'packages') setPackages(await api.get('/admin/packages'));
      if (tab === 'payments') setPayments(await api.get('/admin/payments'));
      if (tab === 'servers') setServers(await api.get('/admin/servers'));
      if (tab === 'finance') setPayments(await api.get('/admin/payments'));
      if (tab === 'audit') setAudit(await api.get('/admin/audit'));
      if (tab === 'staff') setStaff(await api.get('/admin/staff'));
      if (tab === 'support') setTickets(await api.get('/admin/support/tickets'));
      if (tab === 'promos') setPromos(await api.get('/admin/promo-codes'));
      if (tab === 'withdrawals') setWithdrawals(await api.get('/admin/withdrawals'));
      if (tab === 'settings') {
        const [value, value2, deposits] = await Promise.all([
          api.get<{ value: { value?: string } }>('/admin/settings/whatsapp_number'),
          api.get<{ value: { value?: string } }>('/admin/settings/whatsapp_number_2'),
          api.get<{ value: Record<string, string> }>('/admin/settings/deposit_numbers'),
        ]);
        setWhatsapp(value.value?.value || '');
        setWhatsapp2(value2.value?.value || '');
        setDepositMtn(deposits.value?.mtn_momo || '');
        setDepositOrange(deposits.value?.orange_money || '');
        setDepositNote(deposits.value?.note || '');
      }
    } catch (e: any) {
      setError(e.message);
    }
  }

  useEffect(() => { setError(''); setSaved(''); setApprovalUrl(''); load(); }, [tab, lang]);

  async function confirm(paymentId: number) {
    try {
      await api.post(`/admin/payments/${paymentId}/confirm`, { note: 'Confirmed in admin console' });
      await load();
    } catch (e: any) { setError(e.message); }
  }

  async function viewProof(paymentId: number) {
    try {
      const blob = await api.blob(`/admin/payments/${paymentId}/proof/file`);
      const url = URL.createObjectURL(blob);
      window.open(url, '_blank', 'noopener,noreferrer');
      setTimeout(() => URL.revokeObjectURL(url), 60_000);
    } catch (e: any) { setError(e.message); }
  }

  async function savePackage(pkg: any) {
    try {
      await api.patch(`/admin/packages/${pkg.id}`, { price_xaf: Number(pkg.price_xaf), active: pkg.active });
      setSaved(`${pkg.slug} saved`);
      await load();
    } catch (e: any) { setError(e.message); }
  }

  async function saveWhatsapp(event: React.FormEvent) {
    event.preventDefault();
    try {
      await Promise.all([
        api.post('/admin/settings/whatsapp_number', { value: { value: whatsapp } }),
        api.post('/admin/settings/whatsapp_number_2', { value: { value: whatsapp2 } }),
        api.post('/admin/settings/deposit_numbers', {
          value: { mtn_momo: depositMtn, orange_money: depositOrange, note: depositNote },
        }),
      ]);
      setSaved(t('saved'));
    } catch (e: any) { setError(e.message); }
  }

  async function refund(paymentId: number) {
    try {
      await api.post(`/admin/payments/${paymentId}/refund`, { note: 'Refund marked in admin console' });
      await load();
    } catch (e: any) { setError(e.message); }
  }

  async function downloadCsv() {
    try {
      const response = await fetch('/api/admin/reports/transactions.csv', {
        headers: { Authorization: `Bearer ${sessionStorage.getItem('lowevpn_session')}` },
      });
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const blob = await response.blob();
      const url = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url; link.download = 'lowevpn-transactions.csv'; link.click();
      URL.revokeObjectURL(url);
    } catch (e: any) { setError(e.message); }
  }

  async function createPromo(event: React.FormEvent) {
    event.preventDefault();
    try {
      await api.post('/admin/promo-codes', { code: promoCode, discount_xaf: promoDiscount, max_uses: 0 });
      setPromoCode(''); setSaved(t('saved')); await load();
    } catch (e: any) { setError(e.message); }
  }

  async function togglePromo(id: number, active: boolean) {
    try {
      await api.patch(`/admin/promo-codes/${id}?active=${active}`, {});
      await load();
    } catch (e: any) { setError(e.message); }
  }

  async function closeTicket(id: number) {
    try {
      await api.patch(`/admin/support/tickets/${id}?status=closed`, {});
      await load();
    } catch (e: any) { setError(e.message); }
  }

  async function deletePackage(id: number) {
    try {
      await api.delete(`/admin/packages/${id}`);
      await load();
    } catch (e: any) { setError(e.message); }
  }

  const tabs: Array<[Tab, React.ReactNode]> = [
    ['overview', <><CheckCircle2 size={16} /> {t('overview')}</>],
    ['customers', <><Users size={16} /> {t('customers')}</>],
    ['packages', <><PackageIcon size={16} /> {t('packages')}</>],
    ['payments', <><CreditCard size={16} /> {t('payments')}</>],
    ['finance', <><FileText size={16} /> {t('finance')}</>],
    ['servers', <><Server size={16} /> {t('servers')}</>],
    ['support', <><LifeBuoy size={16} /> {t('support')}</>],
    ['promos', <><Tag size={16} /> {t('promoCodes')}</>],
    ['withdrawals', <><Gift size={16} /> {t('withdrawals')}</>],
    ['staff', <><Shield size={16} /> {t('staff')}</>],
    ['audit', <><FileText size={16} /> {t('audit')}</>],
    ['settings', <><SettingsIcon size={16} /> {t('settings')}</>],
  ];

  return (
    <div className="page-stack">
      <div className="page-title">
        <div><p className="eyebrow">{t('operations')}</p><h1>{t('admin')}</h1><p className="muted">{t('liveDataOnly')}</p></div>
      </div>
      {error && <div className="notice error">{error}</div>}
      {saved && <div className="notice success">{saved}</div>}
      {approvalUrl && (
        <div className="notice">
          <a href={approvalUrl} target="_blank" rel="noreferrer">{t('approvalOpen')}</a>
        </div>
      )}
      <div className="tab-row">
        {tabs.map(([id, label]) => <button key={id} className={tab === id ? 'tab active' : 'tab'} onClick={() => setTab(id)}>{label}</button>)}
      </div>

      {tab === 'overview' && overview && (
        <div className="stat-grid">
          <Stat label={t('customers')} value={overview.customers} />
          <Stat label={t('statActiveSubscriptions')} value={overview.active_subscriptions} />
          <Stat label={t('statDataSold')} value={overview.data_sold_gb} />
          <Stat label="Bandwidth (bytes)" value={overview.bandwidth_bytes} />
          <Stat label={t('statTodayFcfa')} value={overview.daily_revenue_xaf} />
          <Stat label={t('statMonthFcfa')} value={overview.monthly_revenue_xaf} />
          <Stat label={t('statSuccessful')} value={overview.successful_transactions} />
          <Stat label={t('statPending')} value={overview.pending_payments} />
          <Stat label={t('statFailed')} value={overview.failed_transactions} />
          <Stat label={t('statServers')} value={overview.active_vpn_servers} hint={overview.server_health} />
        </div>
      )}

      {tab === 'customers' && (
        <section className="panel">
          <table className="data-table">
            <thead><tr><th>#</th><th>{t('colPhone')}</th><th>{t('colName')}</th><th>{t('colRole')}</th><th>{t('colActive')}</th><th>{t('colSubscription')}</th></tr></thead>
            <tbody>{customers.map((c) => (
              <tr key={c.id}>
                <td>{c.id}</td><td>{c.phone}</td><td>{c.full_name || '—'}</td><td>{c.role}</td>
                <td><span className={`pill ${c.is_active ? 'successful' : 'failed'}`}>{c.is_active ? 'yes' : 'no'}</span></td>
                <td>{c.subscription
                  ? `${c.subscription.package} · ${c.subscription.unlimited ? c.subscription.data_label : `${c.subscription.data_remaining_gb} GB left`}`
                  : '—'}</td>
              </tr>
            ))}</tbody>
          </table>
        </section>
      )}

      {tab === 'packages' && (
        <section className="panel">
          <table className="data-table">
            <thead><tr><th>{t('colSlug')}</th><th>{t('colName')}</th><th>GB</th><th>{t('colPrice')}</th><th>{t('colActive')}</th><th></th></tr></thead>
            <tbody>{packages.map((pkg) => (
              <tr key={pkg.id}>
                <td>{pkg.slug}</td><td>{pkg.name}</td><td>{pkg.data_gb}</td>
                <td><input className="table-input" type="number" value={pkg.price_xaf} onChange={(e) => setPackages((all) => all.map((p) => p.id === pkg.id ? { ...p, price_xaf: e.target.value } : p))} /></td>
                <td><input type="checkbox" checked={pkg.active} onChange={(e) => setPackages((all) => all.map((p) => p.id === pkg.id ? { ...p, active: e.target.checked } : p))} /></td>
                <td><button className="ghost-button" onClick={() => savePackage(pkg)}>{t('save')}</button>{' '}
                  <button className="ghost-button tiny" onClick={() => deletePackage(pkg.id)} title={t('withdraw')}><Trash2 size={14} /></button></td>
              </tr>
            ))}</tbody>
          </table>
        </section>
      )}

      {tab === 'payments' && (
        <section className="panel">
          <table className="data-table">
            <thead><tr><th>#</th><th>{t('colProvider')}</th><th>FCFA</th><th>{t('colPhone')}</th><th>{t('colStatus')}</th><th>{t('dateLabel')}</th><th></th></tr></thead>
            <tbody>{payments.map((p) => (
              <tr key={p.id}>
                <td>{p.id}</td><td>{p.provider}</td><td>{(p.amount_label || p.amount_xaf.toLocaleString())}</td><td>{p.phone}</td>
                <td><span className={`pill ${p.status.toLowerCase()}`}>{p.status}</span>
                  {p.proof_status && <small className="muted"> · {p.proof_status}</small>}</td>
                <td>{formatDate(p.created_at, lang)}</td>
                <td>
                  {p.proof_status && <button className="ghost-button tiny" onClick={() => viewProof(p.id)}
                    title={t('viewProof')}><Eye size={14} /> {t('viewProof')}</button>}{' '}
                  {p.status === 'PENDING' && (
                  <>
                    <button className="primary-button tiny" onClick={() => confirm(p.id)}
                      disabled={!p.proof_status} title={!p.proof_status ? t('proofRequired') : ''}>
                      {t('confirmReceipt')}
                    </button>{' '}
                    <button className="ghost-button tiny" disabled={!p.proof_status}
                      onClick={async () => {
                        try {
                          const r = await api.post<{ url: string; email_delivery?: string }>(`/admin/payments/${p.id}/approval-link`);
                          setApprovalUrl(r.url);
                          setSaved(`${t('approvalReady')} · ${r.email_delivery === 'sent' ? t('approvalEmailSent') : t('approvalEmailOffline')}`);
                        } catch (e: any) { setError(e.message); }
                      }}>{t('requestApproval')}</button>{' '}
                    <button className="ghost-button tiny" onClick={async () => {
                      try {
                        await api.post(`/admin/payments/${p.id}/cancel-approval`);
                        setSaved(t('cancelApproval') + ' ✓');
                      } catch (e: any) { setError(e.message); }
                    }}>{t('cancelApproval')}</button>
                  </>
                )}
                  {p.status === 'SUCCESSFUL' && (
                    <button className="ghost-button tiny" onClick={async () => {
                      if (!window.confirm(`${t('revokeVip')} #${p.id}?`)) return;
                      try {
                        await api.post(`/admin/payments/${p.id}/revoke-vip`);
                        setSaved(t('revokeVip') + ' ✓');
                        await load();
                      } catch (e: any) { setError(e.message); }
                    }}>{t('revokeVip')}</button>
                  )}</td>
              </tr>
            ))}</tbody>
          </table>
        </section>
      )}

      {tab === 'withdrawals' && (
        <section className="panel">
          <table className="data-table">
            <thead><tr><th>#</th><th>User</th><th>{t('pointsBalance')}</th><th>FCFA</th><th>{t('colStatus')}</th><th></th></tr></thead>
            <tbody>{withdrawals.map((w) => (
              <tr key={w.id}>
                <td>{w.id}</td><td>#{w.user_id}</td><td>{w.points}</td><td>{w.amount_xaf.toLocaleString()}</td>
                <td>{w.status}</td>
                <td>{w.status === 'PENDING' && (
                  <>
                    <button className="primary-button tiny" onClick={async () => {
                      await api.post(`/admin/withdrawals/${w.id}/decide`, { status: 'PAID' });
                      await load();
                    }}>{t('paid')}</button>{' '}
                    <button className="ghost-button tiny" onClick={async () => {
                      await api.post(`/admin/withdrawals/${w.id}/decide`, { status: 'REJECTED' });
                      await load();
                    }}>{t('rejected')}</button>
                  </>
                )}</td>
              </tr>
            ))}</tbody>
          </table>
        </section>
      )}

      {tab === 'finance' && (
        <section className="panel">
          <div className="panel-head"><h2>{t('downloadCsv')}</h2><button className="ghost-button" onClick={downloadCsv}><Download size={16} /> CSV</button></div>
          <table className="data-table">
            <thead><tr><th>#</th><th>FCFA</th><th>{t('colStatus')}</th><th>{t('dateLabel')}</th><th></th></tr></thead>
            <tbody>{payments.map((p) => (
              <tr key={p.id}><td>{p.id}</td><td>{(p.amount_label || p.amount_xaf.toLocaleString())}</td>
                <td><span className={`pill ${p.status.toLowerCase()}`}>{p.status}</span></td>
                <td>{formatDate(p.created_at, lang)}</td>
                <td>{p.status === 'SUCCESSFUL' && <button className="ghost-button tiny" onClick={() => refund(p.id)}>{t('refund')}</button>}</td>
              </tr>
            ))}</tbody>
          </table>
        </section>
      )}

      {tab === 'support' && (
        <section className="panel">
          {tickets.length ? <table className="data-table">
            <thead><tr><th>#</th><th>{t('colSubject')}</th><th>{t('colUser')}</th><th>{t('colStatus')}</th><th></th></tr></thead>
            <tbody>{tickets.map((ticket) => (
              <tr key={ticket.id}><td>{ticket.id}</td><td>{ticket.subject}</td><td>{ticket.user_id}</td>
                <td><span className={`pill ${ticket.status}`}>{ticket.status}</span></td>
                <td>{ticket.status !== 'closed' && <button className="ghost-button tiny" onClick={() => closeTicket(ticket.id)}>{t('closeTicket')}</button>}</td>
              </tr>
            ))}</tbody>
          </table> : <p className="muted">{t('noTickets')}</p>}
        </section>
      )}

      {tab === 'promos' && (
        <section className="panel">
          <form className="inline-form" onSubmit={createPromo}>
            <input value={promoCode} onChange={(e) => setPromoCode(e.target.value)} placeholder="CODE2026" required />
            <input type="number" value={promoDiscount} onChange={(e) => setPromoDiscount(Number(e.target.value))} min={1} required />
            <button className="primary-button" type="submit"><Tag size={16} /> {t('create')}</button>
          </form>
          <table className="data-table">
            <thead><tr><th>{t('colCode')}</th><th>FCFA</th><th>{t('colUses')}</th><th>{t('colActive')}</th><th></th></tr></thead>
            <tbody>{promos.map((promo) => (
              <tr key={promo.id}><td>{promo.code}</td><td>{promo.discount_xaf}</td>
                <td>{promo.used_count}/{promo.max_uses || '∞'}</td>
                <td>{promo.active ? 'yes' : 'no'}</td>
                <td><button className="ghost-button tiny" onClick={() => togglePromo(promo.id, !promo.active)}>{promo.active ? 'off' : 'on'}</button></td>
              </tr>
            ))}</tbody>
          </table>
        </section>
      )}

      {tab === 'staff' && (
        <section className="panel">
          <table className="data-table">
            <thead><tr><th>#</th><th>{t('colPhone')}</th><th>{t('colName')}</th><th>{t('colRole')}</th><th>{t('twoFactorLabel')}</th></tr></thead>
            <tbody>{staff.map((member) => (
              <tr key={member.id}><td>{member.id}</td><td>{member.phone}</td><td>{member.full_name || '—'}</td>
                <td>{member.role}</td><td>{member.totp_enabled ? 'on' : 'off'}</td></tr>
            ))}</tbody>
          </table>
        </section>
      )}

      {tab === 'audit' && (
        <section className="panel">
          <table className="data-table">
            <thead><tr><th>#</th><th>{t('colActor')}</th><th>{t('colAction')}</th><th>{t('colTarget')}</th><th>{t('dateLabel')}</th></tr></thead>
            <tbody>{audit.map((entry) => (
              <tr key={entry.id}><td>{entry.id}</td><td>{entry.actor}</td><td>{entry.action}</td>
                <td>{entry.target}</td><td>{formatDate(entry.created_at, lang)}</td></tr>
            ))}</tbody>
          </table>
        </section>
      )}

      {tab === 'servers' && (
        <section className="panel">
          {servers.length ? <table className="data-table">
            <thead><tr><th>#</th><th>{t('colName')}</th><th>{t('colRegion')}</th><th>{t('colEndpoint')}</th><th>{t('colStatus')}</th><th>{t('colCapacity')}</th></tr></thead>
            <tbody>{servers.map((s) => (
              <tr key={s.id}><td>{s.id}</td><td>{s.name}</td><td>{s.region}</td><td>{s.endpoint}</td><td>{s.status}</td><td>{s.capacity}</td></tr>
            ))}</tbody>
          </table> : <p className="muted">{t('noVpnServer')}</p>}
        </section>
      )}

      {tab === 'settings' && (
        <section className="panel narrow-panel">
          <form className="form-stack" onSubmit={saveWhatsapp}>
            <label>WhatsApp principal (admin)
              <input value={whatsapp} onChange={(e) => setWhatsapp(e.target.value)} placeholder="+8616670919265" />
            </label>
            <label>WhatsApp secondaire (Cameroun)
              <input value={whatsapp2} onChange={(e) => setWhatsapp2(e.target.value)} placeholder="+237698189294" />
            </label>
            <hr />
            <h3>{t('depositNumbers')}</h3>
            <label>MTN MoMo
              <input value={depositMtn} onChange={(e) => setDepositMtn(e.target.value)} placeholder="+237 6XX XXX XXX" />
            </label>
            <label>Orange Money
              <input value={depositOrange} onChange={(e) => setDepositOrange(e.target.value)} placeholder="+237 6XX XXX XXX" />
            </label>
            <label>{t('receiptReference')}
              <input value={depositNote} onChange={(e) => setDepositNote(e.target.value)} placeholder={t('depositNotePlaceholder')} />
            </label>
            <button className="primary-button wide" type="submit">{t('save')}</button>
          </form>
        </section>
      )}
    </div>
  );
}

function Stat({ label, value, hint }: { label: string; value: number; hint?: string }) {
  return (
    <article className="stat-card">
      <span>{label}</span>
      <strong>{typeof value === 'number' ? value.toLocaleString() : value}</strong>
      {hint && <small>{hint}</small>}
    </article>
  );
}
