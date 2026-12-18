// In development, /api is proxied by Vite to the backend. In a built static
// deployment, set VITE_API_URL to the public API origin.
import { regionFromUrl, storedRegion, type RegionId } from './regions';

const BASE = import.meta.env.VITE_API_URL || '/api';

type Options = RequestInit & { auth?: boolean };

/** The current edition comes from the URL first, not stale browser storage. */
export function currentRegion(): RegionId {
  return regionFromUrl().region || storedRegion() || 'cm';
}

function token(): string | null {
  return sessionStorage.getItem('lowevpn_session');
}

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function request<T>(path: string, options: Options = {}): Promise<T> {
  const headers = new Headers(options.headers);
  const region = currentRegion();
  const storedLang = localStorage.getItem('lowevpn_lang');
  headers.set('Content-Type', 'application/json');
  headers.set('Accept-Language', storedLang || (region === 'cn' ? 'zh' : 'fr'));
  headers.set('X-LoweVPN-Region', region);
  if (options.auth !== false && token()) headers.set('Authorization', `Bearer ${token()}`);
  const response = await fetch(`${BASE}${path}`, { ...options, headers });
  let body: any = null;
  try {
    body = await response.json();
  } catch {
    body = null;
  }
  if (!response.ok) {
    const message = typeof body?.detail === 'string' ? body.detail : `HTTP ${response.status}`;
    throw new ApiError(response.status, message);
  }
  return body as T;
}

type AuthListener = () => void;
const authListeners = new Set<AuthListener>();
function notifyAuthChange() {
  authListeners.forEach((listener) => listener());
}

export const api = {
  get: <T>(path: string, auth = true) => request<T>(path, { method: 'GET', auth }),
  post: <T>(path: string, body?: unknown, auth = true) =>
    request<T>(path, { method: 'POST', body: body === undefined ? undefined : JSON.stringify(body), auth }),
  patch: <T>(path: string, body: unknown, auth = true) =>
    request<T>(path, { method: 'PATCH', body: JSON.stringify(body), auth }),
  delete: <T>(path: string, auth = true) => request<T>(path, { method: 'DELETE', auth }),
  blob: async (path: string): Promise<Blob> => {
    const headers = new Headers();
    const region = currentRegion();
    headers.set('Accept-Language', localStorage.getItem('lowevpn_lang') || (region === 'cn' ? 'zh' : 'fr'));
    headers.set('X-LoweVPN-Region', region);
    if (token()) headers.set('Authorization', `Bearer ${token()}`);
    const response = await fetch(`${BASE}${path}`, { headers });
    if (!response.ok) throw new ApiError(response.status, `HTTP ${response.status}`);
    return response.blob();
  },
  setToken: (value: string) => {
    sessionStorage.setItem('lowevpn_session', value);
    notifyAuthChange();
  },
  clearToken: () => {
    sessionStorage.removeItem('lowevpn_session');
    notifyAuthChange();
  },
  isAuthenticated: () => Boolean(token()),
  onAuthChange: (listener: AuthListener) => {
    authListeners.add(listener);
    return () => authListeners.delete(listener);
  },
};

export type Package = {
  id: number;
  slug: string;
  name: string;
  description: string;
  data_gb: number;
  data_label: string;
  unlimited: boolean;
  price_xaf: number;
  price_cny?: number;
  currency?: string;
  price_label: string;
  purchasable?: boolean;
  discount_xaf?: number;
  final_price_xaf?: number;
  final_price_label?: string;
  duration_days: number;
  duration_hours: number;
  duration_label: string;
  device_limit: number;
  promotional: boolean;
  customizable: boolean;
};

export type PricingRules = {
  xaf_per_hour: number;
  xaf_per_gb: number;
  xaf_per_hour_unlimited: number;
  min_xaf: number;
  max_hours: number;
  max_gb: number;
  max_devices: number;
};

export type Quote = {
  hours: number;
  data_gb: number;
  unlimited: boolean;
  data_label: string;
  device_limit: number;
  price_xaf: number;
  price_label: string;
  discount_xaf?: number;
  final_price_xaf?: number;
  final_price_label?: string;
  duration_label: string;
  rules: PricingRules;
};

export type Subscription = {
  id: number;
  package: string;
  data_total_gb: number;
  data_used_gb: number;
  unlimited: boolean;
  data_label: string;
  data_remaining_gb: number | null;
  expires_at: string;
  status: string;
  device_limit: number;
  connection_state: string;
  telemetry_available: boolean;
};

export type Payment = {
  id: number;
  provider: string;
  amount_xaf: number;
  currency?: string;
  amount_label?: string;
  base_xaf?: number;
  discount_xaf?: number;
  bulk_discount_xaf?: number;
  promo_discount_xaf?: number;
  status: string;
  phone: string;
  created_at: string;
  message: string;
  reference: string;
  proof_status?: string | null;
  proof_note?: string | null;
  proof_file?: string | null;
};

export type FridayOffer = {
  active: boolean;
  id?: string;
  label?: string;
  discount_percent?: number;
  stock?: number;
  remaining?: number;
  ends_at?: string;
};

export type PointsMe = {
  balance: number;
  value_xaf: number;
  referral_code: string;
  referred_by: boolean;
  referred_sales: number;
  can_withdraw: boolean;
  config: Record<string, number>;
  ledger: Array<{ points: number; reason: string; created_at: string }>;
};

export type Withdrawal = {
  id: number;
  user_id: number;
  points: number;
  amount_xaf: number;
  status: string;
  note: string;
  created_at: string;
};

export type CommunityTask = {
  id: string;
  title: string;
  description: string;
  cta: string;
  link: string;
  points: number;
  claimed: boolean;
};

export type PublicSettings = {
  brand: string;
  country: string;
  region?: 'cm' | 'cn';
  region_label?: string;
  currency: string;
  currency_label?: string;
  languages: string[];
  default_language?: string;
  dial_code?: string;
  phone_placeholder?: string;
  server_region?: string;
  server_label?: string;
  terms?: string;
  pricing_note?: string;
  payments_enabled?: boolean;
  payment_methods?: { id: string; label: string; configured: boolean }[];
  support?: { whatsapp?: string; whatsapp_2?: string; email?: string; wechat?: string };
  whatsapp_number: string | null;
  whatsapp_number_2: string | null;
  vpn_mode: string;
  dev_mode: boolean;
  dev_otp: boolean;
  bulk_discount?: { min_xaf: number; percent: number; enabled: boolean };
  deposit_numbers?: { mtn_momo: string; orange_money: string; note: string };
  proof_required?: boolean;
  payments: string[];
  qr_codes?: { wechat?: string; alipay?: string };
};
