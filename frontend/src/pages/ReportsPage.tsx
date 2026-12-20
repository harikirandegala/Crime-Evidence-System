import { useEffect, useState } from 'react';
import { FileDown } from 'lucide-react';
import { api, ApiClientError } from '../api/client';
import { useAuth } from '../context/AuthContext';
import type { EvidenceItem } from '../types';

export function ReportsPage() {
  const { user } = useAuth();
  const [items, setItems] = useState<EvidenceItem[]>([]);
  const [selectedId, setSelectedId] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    api
      .listEvidence({ per_page: 50 })
      .then((res) => {
        setItems(res.items);
        if (res.items.length > 0) setSelectedId(res.items[0].evidence_id);
      })
      .catch((err) =>
        setError(err instanceof ApiClientError ? err.message : 'Failed to load evidence items.'),
      );
  }, []);

  const triggerDownload = async (path: string, filename: string) => {
    setError(null);
    setNotice(null);
    try {
      await api.downloadBinary(path, filename);
      setNotice(`Generated and downloaded ${filename}.`);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : 'Report export failed.');
    }
  };

  if (!user) return null;
  const canAccessAuditReport = user.role === 'admin' || user.role === 'investigator';

  return (
    <>
      <h1 style={{ margin: 0, fontSize: '1.4rem' }}>Investigation &amp; Audit Reports</h1>

      {error && <div className="alert alert-error">{error}</div>}
      {notice && <div className="alert alert-success">{notice}</div>}

      <div className="grid-2">
        <div className="card">
          <h2 style={{ marginTop: 0, fontSize: '1.05rem' }}>Evidence Chain-of-Custody Report</h2>
          <p style={{ fontSize: '0.86rem', color: 'var(--text-muted)' }}>
            Includes Evidence ID, plaintext &amp; ciphertext SHA-256 digests, blockchain tx IDs,
            chronological custody events, and verification runs.
          </p>
          <div className="field" style={{ marginBottom: '0.85rem' }}>
            <label htmlFor="report_ev_select">Select Evidence Item</label>
            <select
              id="report_ev_select"
              className="select"
              value={selectedId}
              onChange={(e) => setSelectedId(e.target.value)}
            >
              {items.map((ev) => (
                <option key={ev.evidence_id} value={ev.evidence_id}>
                  {ev.evidence_id} — {ev.title}
                </option>
              ))}
            </select>
          </div>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.6rem' }}>
            <button
              type="button"
              className="btn btn-primary"
              disabled={!selectedId}
              onClick={() =>
                void triggerDownload(
                  `/reports/evidence/${encodeURIComponent(selectedId)}?format=pdf`,
                  `${selectedId}_report.pdf`,
                )
              }
            >
              <FileDown size={16} /> Evidence PDF
            </button>
            <button
              type="button"
              className="btn btn-ghost"
              disabled={!selectedId}
              onClick={() =>
                void triggerDownload(
                  `/reports/evidence/${encodeURIComponent(selectedId)}?format=csv`,
                  `${selectedId}_report.csv`,
                )
              }
            >
              <FileDown size={16} /> Evidence CSV
            </button>
            <button
              type="button"
              className="btn btn-ghost"
              disabled={!selectedId}
              onClick={() =>
                void triggerDownload(
                  `/reports/verification/${encodeURIComponent(selectedId)}?format=pdf`,
                  `${selectedId}_verification.pdf`,
                )
              }
            >
              <FileDown size={16} /> Verification PDF
            </button>
          </div>
        </div>

        {canAccessAuditReport && (
          <div className="card">
            <h2 style={{ marginTop: 0, fontSize: '1.05rem' }}>System Access &amp; Audit Log Export</h2>
            <p style={{ fontSize: '0.86rem', color: 'var(--text-muted)' }}>
              Exports chronological authentication, read, download, transfer, and verification audit
              events scoped to your authorization level.
            </p>
            <div style={{ display: 'flex', gap: '0.6rem' }}>
              <button
                type="button"
                className="btn btn-primary"
                onClick={() => void triggerDownload('/reports/access-log?format=pdf', 'access_audit_log.pdf')}
              >
                <FileDown size={16} /> Audit Log PDF
              </button>
              <button
                type="button"
                className="btn btn-ghost"
                onClick={() => void triggerDownload('/reports/access-log?format=csv', 'access_audit_log.csv')}
              >
                <FileDown size={16} /> Audit Log CSV
              </button>
            </div>
          </div>
        )}
      </div>
    </>
  );
}
