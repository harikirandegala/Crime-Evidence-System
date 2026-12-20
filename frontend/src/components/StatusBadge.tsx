import type { EvidenceStatus, UserRole } from '../types';

const STATUS_CLASS: Record<EvidenceStatus, string> = {
  Collected: 'badge-muted',
  Registered: 'badge-muted',
  InCustody: 'badge-cyan',
  InTransit: 'badge-amber',
  UnderAnalysis: 'badge-purple',
  Verified: 'badge-green',
  Presented: 'badge-green',
  Archived: 'badge-muted',
  Tampered: 'badge-red',
};

export function StatusBadge({ status }: { status: EvidenceStatus }) {
  return <span className={`badge ${STATUS_CLASS[status] || 'badge-muted'}`}>{status}</span>;
}

const ROLE_LABELS: Record<UserRole, string> = {
  police: 'Police Officer',
  investigator: 'Investigation Officer',
  forensic: 'Forensic Expert (Lab)',
  court: 'Court / Judge',
  admin: 'System Admin',
};

export function RoleBadge({ role }: { role: UserRole }) {
  return <span className="badge badge-cyan">{ROLE_LABELS[role] || role}</span>;
}
