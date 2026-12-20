import { useEffect, useState, type FormEvent } from 'react';
import { ShieldAlert, ShieldCheck } from 'lucide-react';
import { api, ApiClientError } from '../api/client';
import type { EvidenceItem, VerificationResult } from '../types';

export function VerifyIntegrityPage() {
  const [items, setItems] = useState<EvidenceItem[]>([]);
  const [selectedId, setSelectedId] = useState('');
  const [candidateFile, setCandidateFile] = useState<File | null>(null);
  const [loading, setLoading] = useState(true);
  const [verifying, setVerifying] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<VerificationResult | null>(null);

  useEffect(() => {
    api
      .listEvidence({ per_page: 50 })
      .then((res) => {
        const verifiable = res.items.filter(
          (i) => i.status !== 'Archived' && i.status !== 'Tampered',
        );
        setItems(res.items);
        if (verifiable.length > 0) setSelectedId(verifiable[0].evidence_id);
        else if (res.items.length > 0) setSelectedId(res.items[0].evidence_id);
      })
      .catch((err) =>
        setError(err instanceof ApiClientError ? err.message : 'Failed to load evidence list.'),
      )
      .finally(() => setLoading(false));
  }, []);

  const handleVerify = async (e: FormEvent) => {
    e.preventDefault();
    if (!selectedId) return;
    setVerifying(true);
    setError(null);
    setResult(null);
    try {
      const res = await api.verifyEvidence(selectedId, candidateFile);
      setResult(res);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : 'Integrity verification failed.');
    } finally {
      setVerifying(false);
    }
  };

  return (
    <>
      <div>
        <h1 style={{ margin: 0, fontSize: '1.4rem' }}>Cryptographic Integrity Verification</h1>
        <p style={{ margin: '0.25rem 0 0', color: 'var(--text-muted)', fontSize: '0.88rem' }}>
          Recomputes SHA-256 on decrypted off-chain storage (or an uploaded candidate file) and
          anchors the comparison against <span className="mono">EvidenceRegistry.sol</span>.
        </p>
      </div>

      {error && (
        <div className="alert alert-error" role="alert">
          {error}
        </div>
      )}

      <div className="card">
        {loading ? (
          <p style={{ color: 'var(--text-muted)' }}>Loading evidence records...</p>
        ) : items.length === 0 ? (
          <p style={{ color: 'var(--text-muted)' }}>No evidence records available to verify.</p>
        ) : (
          <form onSubmit={handleVerify} style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
            <div className="field">
              <label htmlFor="verify_ev_select">Select Evidence Item</label>
              <select
                id="verify_ev_select"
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

            <div className="field">
              <label htmlFor="candidate_file">
                Optional Candidate File (leave blank to decrypt &amp; verify stored off-chain file)
              </label>
              <input
                id="candidate_file"
                type="file"
                className="input"
                onChange={(e) => setCandidateFile(e.target.files?.[0] || null)}
              />
            </div>

            <div>
              <button type="submit" className="btn btn-primary" disabled={verifying}>
                <ShieldCheck size={16} /> {verifying ? 'Verifying On-Chain...' : 'Run Verification'}
              </button>
            </div>
          </form>
        )}
      </div>

      {result && (
        <div className={`verify-banner ${result.result === 'INTACT' ? 'intact' : 'tampered'}`}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.85rem' }}>
            {result.result === 'INTACT' ? (
              <ShieldCheck size={36} color="#22c55e" />
            ) : (
              <ShieldAlert size={36} color="#ef4444" />
            )}
            <div>
              <div style={{ fontFamily: 'var(--font-display)', fontSize: '1.35rem', fontWeight: 700 }}>
                VERIFICATION RESULT: {result.result}
              </div>
              <div style={{ fontSize: '0.88rem', color: 'var(--text-secondary)' }}>
                Ciphertext Check: <strong>{result.ciphertext_intact ? 'PASS' : 'FAIL'}</strong> ·
                Plaintext Check: <strong>{result.plaintext_intact ? 'PASS' : 'FAIL'}</strong>
                {result.failure_reason ? ` · ${result.failure_reason}` : ''}
              </div>
            </div>
          </div>

          <div className="mono" style={{ fontSize: '0.78rem', textAlign: 'right' }}>
            <div>Tx: {result.tx_hash || '—'}</div>
            <div>Block: #{result.block_number ?? '—'}</div>
          </div>
        </div>
      )}

      {result && (
        <div className="grid-2">
          <div className="card">
            <h2 style={{ marginTop: 0, fontSize: '1rem' }}>Expected On-Chain SHA-256</h2>
            <div className="hash-box">{result.expected_sha256}</div>
          </div>
          <div className="card">
            <h2 style={{ marginTop: 0, fontSize: '1rem' }}>Computed Candidate SHA-256</h2>
            <div
              className="hash-box"
              style={{
                borderColor:
                  result.expected_sha256 === result.computed_sha256
                    ? 'var(--accent-green)'
                    : 'var(--accent-red)',
              }}
            >
              {result.computed_sha256}
            </div>
          </div>
        </div>
      )}
    </>
  );
}
