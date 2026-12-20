import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { ArrowRight, CheckCircle2, Clock, ShieldAlert } from 'lucide-react';
import { api, ApiClientError } from '../api/client';
import { StatusBadge } from '../components/StatusBadge';
import { formatUtcToLocal } from '../utils/date';
import { useAuth } from '../context/AuthContext';
import type { EvidenceItem } from '../types';

export function DashboardPage() {
  const { user } = useAuth();
  const [items, setItems] = useState<EvidenceItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .listEvidence({ per_page: 50 })
      .then((res) => setItems(res.items))
      .catch((err) =>
        setError(err instanceof ApiClientError ? err.message : 'Failed to load dashboard.'),
      )
      .finally(() => setLoading(false));
  }, []);

  if (!user) return null;

  const statusCounts = items.reduce<Record<string, number>>((acc, item) => {
    acc[item.status] = (acc[item.status] || 0) + 1;
    return acc;
  }, {});

  const pendingForMe = items.filter((ev) => ev.pending_custodian?.id === user.id);
  const recent = items.slice(0, 6);

  return (
    <>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.75rem' }}>
        <div>
          <h1 style={{ margin: 0, fontSize: '1.4rem' }}>Operational Dashboard</h1>
          <p style={{ margin: '0.25rem 0 0', color: 'var(--text-muted)', fontSize: '0.88rem' }}>
            Signed in as <strong>{user.full_name}</strong> ({user.role})
          </p>
        </div>
        {(user.role === 'police' || user.role === 'investigator') && (
          <Link to="/register" className="btn btn-primary">
            Register New Evidence <ArrowRight size={16} />
          </Link>
        )}
      </div>

      {error && <div className="alert alert-error">{error}</div>}

      <div className="grid-stats">
        <div className="card">
          <div className="stat-label">Visible Evidence</div>
          <div className="stat-value">{loading ? '—' : items.length}</div>
        </div>
        <div className="card">
          <div className="stat-label">In Custody</div>
          <div className="stat-value" style={{ color: 'var(--accent-cyan)' }}>
            {statusCounts.InCustody || 0}
          </div>
        </div>
        <div className="card">
          <div className="stat-label">In Transit / Analysis</div>
          <div className="stat-value" style={{ color: 'var(--accent-amber)' }}>
            {(statusCounts.InTransit || 0) + (statusCounts.UnderAnalysis || 0)}
          </div>
        </div>
        <div className="card">
          <div className="stat-label">Verified / Presented</div>
          <div className="stat-value" style={{ color: 'var(--accent-green)' }}>
            {(statusCounts.Verified || 0) + (statusCounts.Presented || 0)}
          </div>
        </div>
        <div className="card">
          <div className="stat-label">Tampered Alerts</div>
          <div className="stat-value" style={{ color: 'var(--accent-red)' }}>
            {statusCounts.Tampered || 0}
          </div>
        </div>
      </div>

      {pendingForMe.length > 0 && (
        <div className="card card-accent">
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', marginBottom: '0.75rem' }}>
            <Clock size={18} color="#f59e0b" />
            <h2 style={{ margin: 0, fontSize: '1.05rem' }}>
              Pending Incoming Custody Transfers ({pendingForMe.length})
            </h2>
          </div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: '0.6rem' }}>
            {pendingForMe.map((ev) => (
              <div
                key={ev.evidence_id}
                style={{
                  display: 'flex',
                  justifyContent: 'space-between',
                  alignItems: 'center',
                  flexWrap: 'wrap',
                  gap: '0.5rem',
                  padding: '0.75rem',
                  background: 'var(--bg-elevated)',
                  borderRadius: 'var(--radius-sm)',
                }}
              >
                <div>
                  <span className="mono" style={{ fontWeight: 600 }}>
                    {ev.evidence_id}
                  </span>{' '}
                  — {ev.title}{' '}
                  <span style={{ color: 'var(--text-muted)', fontSize: '0.82rem' }}>
                    (from {ev.current_custodian?.full_name})
                  </span>
                </div>
                <Link to="/transfers" className="btn btn-warning">
                  Review Transfer
                </Link>
              </div>
            ))}
          </div>
        </div>
      )}

      <div className="card">
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.8rem' }}>
          <h2 style={{ margin: 0, fontSize: '1.05rem' }}>Recent Evidence Activity</h2>
          <Link to="/evidence" style={{ fontSize: '0.85rem' }}>
            View all
          </Link>
        </div>

        {loading ? (
          <p style={{ color: 'var(--text-muted)' }}>Loading evidence ledger...</p>
        ) : recent.length === 0 ? (
          <p style={{ color: 'var(--text-muted)' }}>No evidence records accessible for your role yet.</p>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Evidence ID</th>
                  <th>Case Ref</th>
                  <th>Title</th>
                  <th>Status</th>
                  <th>Custodian</th>
                  <th>Updated</th>
                </tr>
              </thead>
              <tbody>
                {recent.map((ev) => (
                  <tr key={ev.evidence_id}>
                    <td className="mono">
                      <Link to={`/evidence/${encodeURIComponent(ev.evidence_id)}`}>{ev.evidence_id}</Link>
                    </td>
                    <td className="mono">{ev.case_ref}</td>
                    <td>{ev.title}</td>
                    <td>
                      <StatusBadge status={ev.status} />
                    </td>
                    <td>{ev.current_custodian?.full_name || '—'}</td>
                    <td style={{ color: 'var(--text-muted)', fontSize: '0.82rem' }}>
                      {formatUtcToLocal(ev.updated_at)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <div className="grid-2">
        <div className="card">
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', marginBottom: '0.4rem' }}>
            <CheckCircle2 size={18} color="#22c55e" />
            <strong>Cryptographic Custody Guarantees</strong>
          </div>
          <p style={{ margin: 0, fontSize: '0.85rem', color: 'var(--text-muted)' }}>
            Files are SHA-256 hashed server-side and encrypted with AES-256-GCM (unique 96-bit
            nonce per file) before off-chain storage. Only hashes and custody transitions are written
            to the smart contract.
          </p>
        </div>
        <div className="card">
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', marginBottom: '0.4rem' }}>
            <ShieldAlert size={18} color="#22d3ee" />
            <strong>Role-Scoped Access Control</strong>
          </div>
          <p style={{ margin: 0, fontSize: '0.85rem', color: 'var(--text-muted)' }}>
            Every read, download, transfer, analysis, and verification action is checked against
            both the Flask API RBAC policy and OpenZeppelin AccessControl on-chain.
          </p>
        </div>
      </div>
    </>
  );
}
