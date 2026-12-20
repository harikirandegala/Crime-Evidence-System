export type UserRole = 'police' | 'investigator' | 'forensic' | 'court' | 'admin';

export type EvidenceStatus =
  | 'Collected'
  | 'Registered'
  | 'InCustody'
  | 'InTransit'
  | 'UnderAnalysis'
  | 'Verified'
  | 'Presented'
  | 'Archived'
  | 'Tampered';

export type EvidenceType =
  | 'cctv'
  | 'image'
  | 'audio'
  | 'document'
  | 'forensic_report'
  | 'other';

export interface UserRef {
  id: string;
  username: string;
  full_name: string;
  role: UserRole;
  badge_or_dept_id: string;
}

export interface AuthUser extends UserRef {
  email: string;
  wallet_address: string | null;
  is_active: boolean;
  failed_login_attempts?: number;
  locked_until?: string | null;
  created_at: string;
}

export interface EvidenceItem {
  id: string;
  evidence_id: string;
  case_ref: string;
  title: string;
  description: string;
  evidence_type: EvidenceType;
  collection_location: string;
  collected_at: string;
  original_filename: string;
  content_type: string;
  file_size_bytes: number;
  plaintext_sha256: string;
  ciphertext_sha256: string;
  storage_provider: string;
  storage_id: string;
  metadata_uri: string;
  metadata_hash: string;
  status: EvidenceStatus;
  registered_by: UserRef | null;
  current_custodian: UserRef | null;
  pending_custodian: UserRef | null;
  tx_hash: string;
  block_number: number;
  created_at: string;
  updated_at: string;
}

export interface CustodyEventItem {
  id: string;
  action: string;
  from_user: UserRef | null;
  to_user: UserRef | null;
  note: string;
  tx_hash: string;
  block_number: number;
  event_timestamp: string;
}

export interface ForensicReportItem {
  id: string;
  original_filename: string;
  content_type: string;
  file_size_bytes: number;
  plaintext_sha256: string;
  summary: string;
  uploaded_by: UserRef | null;
  created_at: string;
}

export interface VerificationResult {
  id: string;
  evidence_id: string;
  mode: 'stored' | 'uploaded_candidate';
  result: 'INTACT' | 'TAMPERED';
  ciphertext_intact: boolean;
  plaintext_intact: boolean;
  expected_sha256: string;
  computed_sha256: string;
  expected_ciphertext_sha256?: string;
  computed_ciphertext_sha256?: string;
  failure_reason: string;
  status?: EvidenceStatus;
  verified_by?: UserRef | null;
  tx_hash: string | null;
  block_number: number | null;
  verified_at?: string;
  created_at?: string;
}

export interface AccessLogItem {
  id: string;
  user_id?: string | null;
  username?: string | null;
  user_role?: UserRole | null;
  user?: UserRef | null;
  evidence_id: string | null;
  action: string;
  ip_address: string;
  status_code: number;
  details: string;
  created_at: string;
}

export interface HealthResponse {
  status: 'ok' | 'degraded' | 'unhealthy';
  demo_mode: boolean;
  components: {
    api: { ok: boolean };
    database: { ok: boolean; detail: string };
    storage: { ok: boolean; provider: string; detail: string };
    blockchain: {
      ok: boolean;
      connected: boolean;
      chain_id?: number;
      block_number?: number;
      contract_address?: string | null;
      message?: string;
    };
  };
}

export interface PaginatedResponse<T> {
  items: T[];
  pagination: {
    page: number;
    per_page: number;
    total: number;
  };
}
