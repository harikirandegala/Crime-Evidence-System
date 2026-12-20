import { useCallback, useEffect, useState, type FormEvent } from 'react';
import { useParams } from 'react-router-dom';
import { Download, FileCheck2, FlaskConical, Gavel, Archive, ArrowLeftRight } from 'lucide-react';
import { api, ApiClientError } from '../api/client';
import { StatusBadge } from '../components/StatusBadge';
import { formatUtcToLocal } from '../utils/date';
import { useAuth } from '../context/AuthContext';
import type {
  AccessLogItem,
  CustodyEventItem,
  EvidenceItem,
  ForensicReportItem,
  UserRef,
  VerificationResult,
} from '../types';

export function EvidenceDetailPage() {
  const { evidenceId = '' } = useParams();
  const { user } = useAuth();
  const [ev, setEv] = useState<EvidenceItem | null>(null);
  const [timeline, setTimeline] = useState<CustodyEventItem[]>([]);
  const [reports, setReports] = useState<ForensicReportItem[]>([]);
  const [verifications, setVerifications] = useState<VerificationResult[]>([]);
  const [accessLogs, setAccessLogs] = useState<AccessLogItem[]>([]);
  const [custodians, setCustodians] = useState<UserRef[]>([]);
  const [transferTo, setTransferTo] = useState('');
  const [actionNote, setActionNote] = useState('');
  const [reportFile, setReportFile] = useState<File | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [detail, hist, custList] = await Promise.all([
        api.getEvidence(evidenceId),
        api.getEvidenceHistory(evidenceId),
        api.listCustodians().catch(() => []),
      ]);
      setEv(detail);
      setTimeline(hist.custody_events);
      setReports(hist.forensic_reports);
      setVerifications(hist.verification_logs);
      setAccessLogs(hist.access_logs || []);
      setCustodians(custList);
      if (custList.length > 0 && !transferTo) {
        setTransferTo(custList[0].id);
      }
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : 'Unable to load evidence details.');
    } finally {
      setLoading(false);
    }
  }, [evidenceId, transferTo]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const runAction = async (fn: () => Promise<unknown>, successMsg: string) => {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      await fn();
      setNotice(successMsg);
      setActionNote('');
      setReportFile(null);
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : 'Action failed.');
    } finally {
      setBusy(false);
    }
  };

  if (loading) return <p style={{ color: 'var(--text-muted)' }}>Loading evidence record...</p>;
  if (!ev || !user) return <div className="alert alert-error">{error || 'Evidence not found.'}</div>;

  const isCustodian = ev.current_custodian?.id === user.id;
  const isPendingCustodian = ev.pending_custodian?.id === user.id;
  const canDownload = user.role !== 'admin';
  const canRequestTransfer =
    isCustodian &&
    ['police', 'investigator', 'forensic'].includes(user.role) &&
    (ev.status === 'InCustody' || ev.status === 'Verified');
  const canAcceptOrReject = isPendingCustodian && ev.status === 'InTransit';
  const canStartAnalysis = isCustodian && user.role === 'forensic' && ev.status === 'InCustody';
  const canCompleteAnalysis =
    isCustodian && user.role === 'forensic' && ev.status === 'UnderAnalysis';
  const canVerify =
    (user.role === 'forensic' || user.role === 'court') &&
    ev.status !== 'Archived' &&
    ev.status !== 'Tampered';
  const canPresent = user.role === 'court' && ev.status === 'Verified';
  const canArchive = user.role === 'admin' && ev.status === 'Presented';

  const handleTransferSubmit = (e: FormEvent) => {
    e.preventDefault();
    void runAction(
      () => api.requestTransfer(ev.evidence_id, transferTo, actionNote || 'Custody transfer'),
      'Custody transfer requested on-chain.',
    );
  };

  return (
    <>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.75rem' }}>
        <div>
          <div className="mono" style={{ color: 'var(--accent-cyan)', fontSize: '0.9rem' }}>
            {ev.evidence_id} · {ev.case_ref}
          </div>
          <h1 style={{ margin: '0.2rem 0 0', fontSize: '1.4rem' }}>{ev.title}</h1>
        </div>
        <div style={{ display: 'flex', gap: '0.6rem', alignItems: 'center' }}>
          <StatusBadge status={ev.status} />
          {canDownload && (
            <button
              type="button"
              className="btn btn-ghost"
              onClick={() =>
                void api
                  .downloadBinary(
                    `/evidence/${encodeURIComponent(ev.evidence_id)}/download`,
                    ev.original_filename,
                  )
                  .catch((err) =>
                    setError(err instanceof ApiClientError ? err.message : 'Download failed.'),
                  )
              }
            >
              <Download size={16} /> Decrypt &amp; Download
            </button>
          )}
        </div>
      </div>

      {error && <div className="alert alert-error">{error}</div>}
      {notice && <div className="alert alert-success">{notice}</div>}

      <div className="grid-2">
        <div className="card">
          <h2 style={{ marginTop: 0, fontSize: '1.05rem' }}>Evidence Metadata</h2>
          <div style={{ display: 'grid', gap: '0.55rem', fontSize: '0.88rem' }}>
            <div><strong>Description:</strong> {ev.description}</div>
            <div><strong>Type:</strong> {ev.evidence_type} ({ev.content_type}, {ev.file_size_bytes.toLocaleString()} bytes)</div>
            <div><strong>Location:</strong> {ev.collection_location}</div>
            <div><strong>Collected At:</strong> {formatUtcToLocal(ev.collected_at)}</div>
            <div><strong>Registered By:</strong> {ev.registered_by?.full_name} ({ev.registered_by?.role})</div>
            <div><strong>Current Custodian:</strong> {ev.current_custodian?.full_name} ({ev.current_custodian?.role})</div>
            {ev.pending_custodian && (
              <div><strong>Pending Recipient:</strong> {ev.pending_custodian.full_name}</div>
            )}
          </div>
        </div>

        <div className="card">
          <h2 style={{ marginTop: 0, fontSize: '1.05rem' }}>Cryptographic &amp; On-Chain Proofs</h2>
          <div style={{ display: 'grid', gap: '0.6rem', fontSize: '0.84rem' }}>
            <div>
              <strong>Plaintext SHA-256 (On-Chain):</strong>
              <div className="hash-box">{ev.plaintext_sha256}</div>
            </div>
            <div>
              <strong>Ciphertext SHA-256 (Off-Chain DB):</strong>
              <div className="hash-box">{ev.ciphertext_sha256}</div>
            </div>
            <div>
              <strong>Registration Tx Hash (Block #{ev.block_number}):</strong>
              <div className="hash-box">{ev.tx_hash}</div>
            </div>
            <div>
              <strong>Storage ({ev.storage_provider}):</strong>{' '}
              <span className="mono">{ev.storage_id}</span>
            </div>
          </div>
        </div>
      </div>

      {/* Role-appropriate Action Panel */}
      {(canRequestTransfer ||
        canAcceptOrReject ||
        canStartAnalysis ||
        canCompleteAnalysis ||
        canVerify ||
        canPresent ||
        canArchive) && (
        <div className="card card-accent">
          <h2 style={{ marginTop: 0, fontSize: '1.05rem' }}>Available Actions for Your Role</h2>

          <div className="field" style={{ marginBottom: '0.85rem' }}>
            <label htmlFor="action_note">Action Note / Reference</label>
            <input
              id="action_note"
              className="input"
              value={actionNote}
              onChange={(e) => setActionNote(e.target.value)}
              placeholder="Optional custody or verification note..."
            />
          </div>

          <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.75rem', alignItems: 'center' }}>
            {canAcceptOrReject && (
              <>
                <button
                  type="button"
                  className="btn btn-success"
                  disabled={busy}
                  onClick={() =>
                    void runAction(
                      () => api.acceptTransfer(ev.evidence_id, actionNote || 'Custody accepted'),
                      'Custody transfer accepted.',
                    )
                  }
                >
                  Accept Custody
                </button>
                <button
                  type="button"
                  className="btn btn-danger"
                  disabled={busy}
                  onClick={() =>
                    void runAction(
                      () => api.rejectTransfer(ev.evidence_id, actionNote || 'Custody rejected'),
                      'Custody transfer rejected.',
                    )
                  }
                >
                  Reject Transfer
                </button>
              </>
            )}

            {canStartAnalysis && (
              <button
                type="button"
                className="btn btn-primary"
                disabled={busy}
                onClick={() =>
                  void runAction(
                    () => api.startAnalysis(ev.evidence_id, actionNote || 'Analysis started'),
                    'Marked Under Analysis.',
                  )
                }
              >
                <FlaskConical size={16} /> Mark Under Analysis
              </button>
            )}

            {canVerify && (
              <button
                type="button"
                className="btn btn-success"
                disabled={busy}
                onClick={() =>
                  void runAction(
                    () => api.verifyEvidence(ev.evidence_id),
                    'Integrity verification anchored on-chain.',
                  )
                }
              >
                <FileCheck2 size={16} /> Verify Stored Integrity
              </button>
            )}

            {canPresent && (
              <button
                type="button"
                className="btn btn-primary"
                disabled={busy}
                onClick={() =>
                  void runAction(
                    () => api.markPresented(ev.evidence_id, actionNote || 'Presented in court'),
                    'Marked Presented in court.',
                  )
                }
              >
                <Gavel size={16} /> Mark Presented
              </button>
            )}

            {canArchive && (
              <button
                type="button"
                className="btn btn-warning"
                disabled={busy}
                onClick={() =>
                  void runAction(
                    () => api.archiveEvidence(ev.evidence_id, actionNote || 'Case archived'),
                    'Evidence archived (terminal).',
                  )
                }
              >
                <Archive size={16} /> Archive Evidence
              </button>
            )}
          </div>

          {canCompleteAnalysis && (
            <div style={{ marginTop: '1rem', paddingTop: '1rem', borderTop: '1px solid var(--border-subtle)' }}>
              <div className="field" style={{ marginBottom: '0.6rem' }}>
                <label htmlFor="forensic_report_file">Upload Forensic Report (Optional PDF/TXT/JSON)</label>
                <input
                  id="forensic_report_file"
                  type="file"
                  className="input"
                  onChange={(e) => setReportFile(e.target.files?.[0] || null)}
                />
              </div>
              <button
                type="button"
                className="btn btn-success"
                disabled={busy}
                onClick={() =>
                  void runAction(
                    () =>
                      api.completeAnalysis(
                        ev.evidence_id,
                        actionNote || 'Forensic examination completed',
                        reportFile,
                      ),
                    'Forensic analysis completed.',
                  )
                }
              >
                Complete Analysis &amp; Return to Custody
              </button>
            </div>
          )}

          {canRequestTransfer && custodians.length > 0 && (
            <form
              onSubmit={handleTransferSubmit}
              style={{
                marginTop: '1rem',
                paddingTop: '1rem',
                borderTop: '1px solid var(--border-subtle)',
                display: 'flex',
                gap: '0.75rem',
                alignItems: 'flex-end',
                flexWrap: 'wrap',
              }}
            >
              <div className="field" style={{ flex: 1, minWidth: '220px' }}>
                <label htmlFor="transfer_recipient">Transfer Custody To</label>
                <select
                  id="transfer_recipient"
                  className="select"
                  value={transferTo}
                  onChange={(e) => setTransferTo(e.target.value)}
                >
                  {custodians.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.full_name} ({c.role})
                    </option>
                  ))}
                </select>
              </div>
              <button type="submit" className="btn btn-primary" disabled={busy}>
                <ArrowLeftRight size={16} /> Request Transfer
              </button>
            </form>
          )}
        </div>
      )}

      {/* Chronological Vertical Custody Timeline */}
      <div className="card">
        <h2 style={{ marginTop: 0, fontSize: '1.05rem' }}>Chain-of-Custody Timeline</h2>
        <div className="timeline">
          {timeline.map((ce) => (
            <div className="timeline-item" key={ce.id}>
              <div style={{ display: 'flex', justifyContent: 'space-between', flexWrap: 'wrap', gap: '0.5rem' }}>
                <strong style={{ color: 'var(--accent-cyan)' }}>{ce.action}</strong>
                <span style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>
                  {formatUtcToLocal(ce.event_timestamp)} · Block #{ce.block_number}
                </span>
              </div>
              <div style={{ fontSize: '0.86rem', marginTop: '0.3rem' }}>
                {ce.from_user ? `${ce.from_user.full_name} (${ce.from_user.role})` : 'Origin'} →{' '}
                {ce.to_user ? `${ce.to_user.full_name} (${ce.to_user.role})` : '—'}
              </div>
              {ce.note && (
                <div style={{ fontSize: '0.84rem', color: 'var(--text-secondary)', marginTop: '0.25rem' }}>
                  {ce.note}
                </div>
              )}
              <div className="mono" style={{ fontSize: '0.74rem', color: 'var(--text-muted)', marginTop: '0.25rem' }}>
                Tx: {ce.tx_hash}
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* Forensic Reports & Verifications */}
      {reports.length > 0 && (
        <div className="card">
          <h2 style={{ marginTop: 0, fontSize: '1.05rem' }}>Encrypted Forensic Reports</h2>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>File</th>
                  <th>Uploaded By</th>
                  <th>SHA-256</th>
                  <th>Summary</th>
                  <th>Action</th>
                </tr>
              </thead>
              <tbody>
                {reports.map((rep) => (
                  <tr key={rep.id}>
                    <td>{rep.original_filename}</td>
                    <td>{rep.uploaded_by?.full_name}</td>
                    <td className="mono" style={{ fontSize: '0.78rem' }}>
                      {rep.plaintext_sha256.slice(0, 18)}...
                    </td>
                    <td>{rep.summary}</td>
                    <td>
                      {canDownload && (
                        <button
                          type="button"
                          className="btn btn-ghost"
                          onClick={() =>
                            void api.downloadBinary(
                              `/evidence/${encodeURIComponent(ev.evidence_id)}/forensic-reports/${rep.id}/download`,
                              rep.original_filename,
                            )
                          }
                        >
                          <Download size={14} /> Download
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {verifications.length > 0 && (
        <div className="card">
          <h2 style={{ marginTop: 0, fontSize: '1.05rem' }}>Verification History</h2>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Timestamp</th>
                  <th>Result</th>
                  <th>Ciphertext</th>
                  <th>Plaintext</th>
                  <th>Tx Hash</th>
                </tr>
              </thead>
              <tbody>
                {verifications.map((vl) => (
                  <tr key={vl.id}>
                    <td>{formatUtcToLocal(vl.created_at || vl.verified_at || '')}</td>
                    <td>
                      <span className={`badge ${vl.result === 'INTACT' ? 'badge-green' : 'badge-red'}`}>
                        {vl.result}
                      </span>
                    </td>
                    <td>{vl.ciphertext_intact ? 'Match' : 'Mismatch'}</td>
                    <td>{vl.plaintext_intact ? 'Match' : 'Mismatch'}</td>
                    <td className="mono" style={{ fontSize: '0.76rem' }}>
                      {vl.tx_hash || '—'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {accessLogs.length > 0 && (
        <div className="card">
          <h2 style={{ marginTop: 0, fontSize: '1.05rem' }}>Access Audit Log</h2>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Time</th>
                  <th>User</th>
                  <th>Action</th>
                  <th>HTTP</th>
                </tr>
              </thead>
              <tbody>
                {accessLogs.map((al) => (
                  <tr key={al.id}>
                    <td>{formatUtcToLocal(al.created_at)}</td>
                    <td>{al.user?.username || '—'}</td>
                    <td className="mono">{al.action}</td>
                    <td>{al.status_code}</td>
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
