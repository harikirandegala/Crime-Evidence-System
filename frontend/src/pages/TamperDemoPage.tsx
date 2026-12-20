import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { ShieldAlert } from 'lucide-react';
import { api, ApiClientError } from '../api/client';
import { StatusBadge } from '../components/StatusBadge';
import type { EvidenceItem } from '../types';

export function TamperDemoPage() {
  const [items, setItems] = useState<EvidenceItem[]>([]);
  const [selectedId, setSelectedId] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<{
    message: string;
    evidence_id: string;
    byte_flipped_index: number;
  } | null>(null);

  useEffect(() => {
    api
      .listEvidence({ per_page: 50 })
      .then((res) => {
        setItems(res.items);
        if (res.items.length > 0) setSelectedId(res.items[0].evidence_id);
      })
      .catch((err) =>
        setError(err instanceof ApiClientError ? err.message : 'Failed to load evidence.'),
      );
  }, []);

  const handleTamper = async () => {
    if (!selectedId) return;
    setBusy(true);
    setError(null);
    setResult(null);
    try {
      const res = await api.simulateTamper(selectedId);
      setResult(res);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : 'Tamper simulation failed.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <div className="alert alert-warning">
        <strong>DEMO MODE ONLY (DEMO_MODE=true):</strong> This page intentionally mutates 1 byte of
        an off-chain encrypted storage file to demonstrate live cryptographic tamper detection. It
        does not alter blockchain records.
      </div>

      <h1 style={{ margin: 0, fontSize: '1.4rem' }}>Live Storage Tamper Demonstration</h1>

      {error && <div className="alert alert-error">{error}</div>}

      <div className="card card-accent">
        <div className="field" style={{ marginBottom: '1rem' }}>
          <label htmlFor="tamper_select">Select Evidence Item to Corrupt (1 Byte Flip)</label>
          <select
            id="tamper_select"
            className="select"
            value={selectedId}
            onChange={(e) => setSelectedId(e.target.value)}
          >
            {items.map((ev) => (
              <option key={ev.evidence_id} value={ev.evidence_id}>
                {ev.evidence_id} — {ev.title} ({ev.status})
              </option>
            ))}
          </select>
        </div>

        <button
          type="button"
          className="btn btn-danger"
          disabled={!selectedId || busy}
          onClick={() => void handleTamper()}
        >
          <ShieldAlert size={16} /> {busy ? 'Mutating Byte...' : 'Flip 1 Byte in Encrypted File'}
        </button>

        {result && (
          <div className="alert alert-error" style={{ marginTop: '1rem' }}>
            <div>
              <strong>{result.message}</strong> (Evidence <span className="mono">{result.evidence_id}</span>,
              byte offset <span className="mono">{result.byte_flipped_index}</span>)
            </div>
            <div style={{ marginTop: '0.6rem', display: 'flex', gap: '0.6rem', flexWrap: 'wrap' }}>
              <Link to="/verify" className="btn btn-warning">
                Go to Verify Integrity (Forensic/Court)
              </Link>
              <Link
                to={`/evidence/${encodeURIComponent(result.evidence_id)}`}
                className="btn btn-ghost"
              >
                View Evidence Detail
              </Link>
            </div>
          </div>
        )}
      </div>

      {items.length > 0 && (
        <div className="card">
          <h2 style={{ marginTop: 0, fontSize: '1.05rem' }}>Current Evidence Status Snapshot</h2>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Evidence ID</th>
                  <th>Title</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {items.map((ev) => (
                  <tr key={ev.evidence_id}>
                    <td className="mono">{ev.evidence_id}</td>
                    <td>{ev.title}</td>
                    <td>
                      <StatusBadge status={ev.status} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </>
  );
}
