import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Search } from 'lucide-react';
import { api, ApiClientError } from '../api/client';
import { StatusBadge } from '../components/StatusBadge';
import { formatUtcToLocal } from '../utils/date';
import type { EvidenceItem } from '../types';

export function EvidenceListPage() {
  const [items, setItems] = useState<EvidenceItem[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState('');
  const [status, setStatus] = useState('');
  const [evidenceType, setEvidenceType] = useState('');
  const [caseRef, setCaseRef] = useState('');
  const [dateFrom, setDateFrom] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.listEvidence({
        page,
        per_page: 15,
        search,
        status,
        evidence_type: evidenceType,
        case_ref: caseRef,
        date_from: dateFrom ? `${dateFrom}T00:00:00Z` : undefined,
      });
      setItems(res.items);
      setTotal(res.pagination.total);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : 'Failed to load evidence list.');
    } finally {
      setLoading(false);
    }
  }, [page, search, status, evidenceType, caseRef, dateFrom]);

  useEffect(() => {
    void load();
  }, [load]);

  return (
    <>
      <h1 style={{ margin: 0, fontSize: '1.4rem' }}>Evidence Registry</h1>

      <div className="card">
        <div
          style={{
            display: 'grid',
            gridTemplateColumns: 'repeat(auto-fit, minmax(170px, 1fr))',
            gap: '0.75rem',
          }}
        >
          <div className="field">
            <label htmlFor="search">Search ID / Title / SHA-256</label>
            <input
              id="search"
              className="input"
              value={search}
              onChange={(e) => {
                setPage(1);
                setSearch(e.target.value);
              }}
              placeholder="EVD-..., title, hash"
            />
          </div>
          <div className="field">
            <label htmlFor="status_filter">Status</label>
            <select
              id="status_filter"
              className="select"
              value={status}
              onChange={(e) => {
                setPage(1);
                setStatus(e.target.value);
              }}
            >
              <option value="">All Statuses</option>
              <option value="InCustody">InCustody</option>
              <option value="InTransit">InTransit</option>
              <option value="UnderAnalysis">UnderAnalysis</option>
              <option value="Verified">Verified</option>
              <option value="Presented">Presented</option>
              <option value="Archived">Archived</option>
              <option value="Tampered">Tampered</option>
            </select>
          </div>
          <div className="field">
            <label htmlFor="type_filter">Type</label>
            <select
              id="type_filter"
              className="select"
              value={evidenceType}
              onChange={(e) => {
                setPage(1);
                setEvidenceType(e.target.value);
              }}
            >
              <option value="">All Types</option>
              <option value="cctv">CCTV</option>
              <option value="image">Image</option>
              <option value="audio">Audio</option>
              <option value="document">Document</option>
              <option value="forensic_report">Forensic Report</option>
              <option value="other">Other</option>
            </select>
          </div>
          <div className="field">
            <label htmlFor="case_filter">Case Ref</label>
            <input
              id="case_filter"
              className="input"
              value={caseRef}
              onChange={(e) => {
                setPage(1);
                setCaseRef(e.target.value);
              }}
              placeholder="FIR-2026-101"
            />
          </div>
          <div className="field">
            <label htmlFor="date_filter">Registered From</label>
            <input
              id="date_filter"
              type="date"
              className="input"
              value={dateFrom}
              onChange={(e) => {
                setPage(1);
                setDateFrom(e.target.value);
              }}
            />
          </div>
        </div>
        <div style={{ marginTop: '0.75rem', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
          <span style={{ fontSize: '0.82rem', color: 'var(--text-muted)' }}>
            Showing {items.length} of {total} records
          </span>
          <button type="button" className="btn btn-ghost" onClick={() => void load()}>
            <Search size={15} /> Refresh
          </button>
        </div>
      </div>

      {error && <div className="alert alert-error">{error}</div>}

      <div className="card">
        {loading ? (
          <p style={{ color: 'var(--text-muted)' }}>Querying evidence index...</p>
        ) : items.length === 0 ? (
          <p style={{ color: 'var(--text-muted)' }}>No matching evidence items found.</p>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Evidence ID</th>
                  <th>Case Ref</th>
                  <th>Title</th>
                  <th>Type</th>
                  <th>Status</th>
                  <th>SHA-256 (Prefix)</th>
                  <th>Custodian</th>
                  <th>Created</th>
                </tr>
              </thead>
              <tbody>
                {items.map((ev) => (
                  <tr key={ev.evidence_id}>
                    <td className="mono">
                      <Link to={`/evidence/${encodeURIComponent(ev.evidence_id)}`}>{ev.evidence_id}</Link>
                    </td>
                    <td className="mono">{ev.case_ref}</td>
                    <td>{ev.title}</td>
                    <td>{ev.evidence_type}</td>
                    <td>
                      <StatusBadge status={ev.status} />
                    </td>
                    <td className="mono" style={{ fontSize: '0.78rem' }}>
                      {ev.plaintext_sha256.slice(0, 16)}...
                    </td>
                    <td>{ev.current_custodian?.full_name || '—'}</td>
                    <td style={{ fontSize: '0.82rem', color: 'var(--text-muted)' }}>
                      {formatUtcToLocal(ev.created_at)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {total > 15 && (
          <div style={{ display: 'flex', gap: '0.5rem', marginTop: '1rem' }}>
            <button
              type="button"
              className="btn btn-ghost"
              disabled={page <= 1}
              onClick={() => setPage((p) => p - 1)}
            >
              Previous
            </button>
            <button
              type="button"
              className="btn btn-ghost"
              disabled={page * 15 >= total}
              onClick={() => setPage((p) => p + 1)}
            >
              Next
            </button>
          </div>
        )}
      </div>
    </>
  );
}
