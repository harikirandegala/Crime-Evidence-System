import type {
  AccessLogItem,
  AuthUser,
  CustodyEventItem,
  EvidenceItem,
  ForensicReportItem,
  HealthResponse,
  PaginatedResponse,
  UserRef,
  UserRole,
  VerificationResult,
} from '../types';

const _viteOrigin = import.meta.env.VITE_API_ORIGIN;
const _viteHost = import.meta.env.VITE_API_HOST;
export const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL ||
  (_viteOrigin
    ? `${_viteOrigin.replace(/\/$/, '')}/api/v1`
    : _viteHost
      ? `https://${_viteHost}/api/v1`
      : '/api/v1');

export class ApiClientError extends Error {
  status: number;
  code: string;

  constructor(status: number, code: string, message: string) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

const ACCESS_KEY = 'ce_access_token';
const REFRESH_KEY = 'ce_refresh_token';

export function getStoredTokens(): { access: string | null; refresh: string | null } {
  return {
    access: localStorage.getItem(ACCESS_KEY),
    refresh: localStorage.getItem(REFRESH_KEY),
  };
}

export function setStoredTokens(access: string, refresh: string): void {
  localStorage.setItem(ACCESS_KEY, access);
  localStorage.setItem(REFRESH_KEY, refresh);
}

export function clearStoredTokens(): void {
  localStorage.removeItem(ACCESS_KEY);
  localStorage.removeItem(REFRESH_KEY);
}

async function parseError(resp: Response): Promise<ApiClientError> {
  try {
    const body = await resp.json();
    if (body?.error?.message) {
      return new ApiClientError(resp.status, body.error.code || 'API_ERROR', body.error.message);
    }
  } catch {
    // Non-JSON error body
  }
  return new ApiClientError(resp.status, 'HTTP_ERROR', `Request failed (${resp.status}).`);
}

let refreshingPromise: Promise<string | null> | null = null;

async function tryRefreshToken(): Promise<string | null> {
  if (refreshingPromise) return refreshingPromise;
  const { refresh } = getStoredTokens();
  if (!refresh) return null;

  refreshingPromise = (async () => {
    try {
      const resp = await fetch(`${API_BASE_URL}/auth/refresh`, {
        method: 'POST',
        headers: { Authorization: `Bearer ${refresh}` },
      });
      if (!resp.ok) {
        clearStoredTokens();
        return null;
      }
      const data = await resp.json();
      setStoredTokens(data.access_token, data.refresh_token);
      return data.access_token as string;
    } catch {
      clearStoredTokens();
      return null;
    } finally {
      refreshingPromise = null;
    }
  })();

  return refreshingPromise;
}

async function request<T>(path: string, init: RequestInit = {}, retryAuth = true): Promise<T> {
  const { access } = getStoredTokens();
  const headers = new Headers(init.headers || {});
  if (access && !headers.has('Authorization')) {
    headers.set('Authorization', `Bearer ${access}`);
  }
  if (!(init.body instanceof FormData) && init.body && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json');
  }

  const resp = await fetch(`${API_BASE_URL}${path}`, { ...init, headers });
  if (resp.status === 401 && retryAuth && !path.startsWith('/auth/')) {
    const newAccess = await tryRefreshToken();
    if (newAccess) {
      return request<T>(path, init, false);
    }
  }
  if (!resp.ok) {
    throw await parseError(resp);
  }
  return (await resp.json()) as T;
}

export const api = {
  health: () => request<HealthResponse>('/health', {}, false),

  login: async (username: string, password: string) => {
    const data = await request<{
      access_token: string;
      refresh_token: string;
      user: AuthUser;
    }>(
      '/auth/login',
      { method: 'POST', body: JSON.stringify({ username, password }) },
      false,
    );
    setStoredTokens(data.access_token, data.refresh_token);
    return data.user;
  },

  logout: async () => {
    const { refresh } = getStoredTokens();
    try {
      await request('/auth/logout', {
        method: 'POST',
        body: JSON.stringify({ refresh_token: refresh }),
      });
    } finally {
      clearStoredTokens();
    }
  },

  me: () => request<{ user: AuthUser }>('/auth/me').then((r) => r.user),

  listCustodians: () =>
    request<{ custodians: (UserRef & { wallet_address: string | null })[] }>('/users/custodians').then(
      (r) => r.custodians,
    ),

  listUsers: () => request<{ users: AuthUser[] }>('/users').then((r) => r.users),

  createUser: (payload: {
    username: string;
    email: string;
    full_name: string;
    badge_or_dept_id: string;
    role: UserRole;
    wallet_address?: string;
    password: string;
  }) =>
    request<{ user: AuthUser }>('/users', {
      method: 'POST',
      body: JSON.stringify(payload),
    }).then((r) => r.user),

  updateUserRole: (id: string, role: UserRole) =>
    request<{ user: AuthUser }>(`/users/${id}/role`, {
      method: 'PATCH',
      body: JSON.stringify({ role }),
    }).then((r) => r.user),

  updateUserStatus: (id: string, is_active: boolean, unlock_account = false) =>
    request<{ user: AuthUser }>(`/users/${id}/status`, {
      method: 'PATCH',
      body: JSON.stringify({ is_active, unlock_account }),
    }).then((r) => r.user),

  listEvidence: (params: Record<string, string | number | undefined> = {}) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== '') qs.set(k, String(v));
    });
    const suffix = qs.toString() ? `?${qs.toString()}` : '';
    return request<PaginatedResponse<EvidenceItem>>(`/evidence${suffix}`);
  },

  getEvidence: (evidenceId: string) =>
    request<{ evidence: EvidenceItem }>(`/evidence/${encodeURIComponent(evidenceId)}`).then(
      (r) => r.evidence,
    ),

  getEvidenceHistory: (evidenceId: string) =>
    request<{
      evidence_id: string;
      custody_events: CustodyEventItem[];
      forensic_reports: ForensicReportItem[];
      verification_logs: VerificationResult[];
      access_logs?: AccessLogItem[];
    }>(`/evidence/${encodeURIComponent(evidenceId)}/history`),

  registerEvidenceWithProgress: (
    formData: FormData,
    idempotencyKey: string,
    onProgress: (pct: number) => void,
  ): Promise<{ evidence: EvidenceItem }> => {
    return new Promise((resolve, reject) => {
      const { access } = getStoredTokens();
      const xhr = new XMLHttpRequest();
      xhr.open('POST', `${API_BASE_URL}/evidence`);
      if (access) xhr.setRequestHeader('Authorization', `Bearer ${access}`);
      xhr.setRequestHeader('Idempotency-Key', idempotencyKey);

      xhr.upload.onprogress = (evt) => {
        if (evt.lengthComputable) {
          onProgress(Math.round((evt.loaded / evt.total) * 100));
        }
      };

      xhr.onload = () => {
        try {
          const parsed = JSON.parse(xhr.responseText);
          if (xhr.status >= 200 && xhr.status < 300) {
            resolve(parsed);
          } else {
            reject(
              new ApiClientError(
                xhr.status,
                parsed?.error?.code || 'UPLOAD_ERROR',
                parsed?.error?.message || 'Evidence upload failed.',
              ),
            );
          }
        } catch {
          reject(new ApiClientError(xhr.status, 'UPLOAD_ERROR', 'Evidence upload failed.'));
        }
      };
      xhr.onerror = () =>
        reject(new ApiClientError(0, 'NETWORK_ERROR', 'Network error while uploading evidence.'));
      xhr.send(formData);
    });
  },

  requestTransfer: (evidenceId: string, to_user_id: string, note: string) =>
    request<{ evidence: EvidenceItem; tx_hash: string }>(
      `/evidence/${encodeURIComponent(evidenceId)}/transfer`,
      { method: 'POST', body: JSON.stringify({ to_user_id, note }) },
    ),

  acceptTransfer: (evidenceId: string, note: string) =>
    request<{ evidence: EvidenceItem; tx_hash: string }>(
      `/evidence/${encodeURIComponent(evidenceId)}/transfer/accept`,
      { method: 'POST', body: JSON.stringify({ note }) },
    ),

  rejectTransfer: (evidenceId: string, note: string) =>
    request<{ evidence: EvidenceItem; tx_hash: string }>(
      `/evidence/${encodeURIComponent(evidenceId)}/transfer/reject`,
      { method: 'POST', body: JSON.stringify({ note }) },
    ),

  startAnalysis: (evidenceId: string, note: string) =>
    request<{ evidence: EvidenceItem; tx_hash: string }>(
      `/evidence/${encodeURIComponent(evidenceId)}/analysis/start`,
      { method: 'POST', body: JSON.stringify({ note }) },
    ),

  completeAnalysis: (evidenceId: string, note: string, reportFile?: File | null) => {
    if (reportFile) {
      const fd = new FormData();
      fd.append('note', note);
      fd.append('report_file', reportFile);
      return request<{ evidence: EvidenceItem; tx_hash: string }>(
        `/evidence/${encodeURIComponent(evidenceId)}/analysis/complete`,
        { method: 'POST', body: fd },
      );
    }
    return request<{ evidence: EvidenceItem; tx_hash: string }>(
      `/evidence/${encodeURIComponent(evidenceId)}/analysis/complete`,
      { method: 'POST', body: JSON.stringify({ note }) },
    );
  },

  verifyEvidence: (evidenceId: string, candidateFile?: File | null) => {
    if (candidateFile) {
      const fd = new FormData();
      fd.append('file', candidateFile);
      return request<{ verification: VerificationResult }>(
        `/evidence/${encodeURIComponent(evidenceId)}/verify`,
        { method: 'POST', body: fd },
      ).then((r) => r.verification);
    }
    return request<{ verification: VerificationResult }>(
      `/evidence/${encodeURIComponent(evidenceId)}/verify`,
      { method: 'POST' },
    ).then((r) => r.verification);
  },

  markPresented: (evidenceId: string, note: string) =>
    request<{ evidence: EvidenceItem; tx_hash: string }>(
      `/evidence/${encodeURIComponent(evidenceId)}/present`,
      { method: 'POST', body: JSON.stringify({ note }) },
    ),

  archiveEvidence: (evidenceId: string, note: string) =>
    request<{ evidence: EvidenceItem; tx_hash: string }>(
      `/evidence/${encodeURIComponent(evidenceId)}/archive`,
      { method: 'POST', body: JSON.stringify({ note }) },
    ),

  listAuditLogs: (params: Record<string, string | number | undefined> = {}) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== '') qs.set(k, String(v));
    });
    const suffix = qs.toString() ? `?${qs.toString()}` : '';
    return request<PaginatedResponse<AccessLogItem>>(`/audit${suffix}`);
  },

  simulateTamper: (evidenceId: string) =>
    request<{ message: string; evidence_id: string; byte_flipped_index: number }>(
      `/demo/tamper/${encodeURIComponent(evidenceId)}`,
      { method: 'POST' },
    ),

  downloadBinary: async (path: string, fallbackFilename: string): Promise<void> => {
    const { access } = getStoredTokens();
    const resp = await fetch(`${API_BASE_URL}${path}`, {
      headers: access ? { Authorization: `Bearer ${access}` } : {},
    });
    if (!resp.ok) {
      throw await parseError(resp);
    }
    const blob = await resp.blob();
    const disp = resp.headers.get('Content-Disposition') || '';
    const match = disp.match(/filename="?([^"]+)"?/i);
    const filename = match ? match[1] : fallbackFilename;
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
  },
};
