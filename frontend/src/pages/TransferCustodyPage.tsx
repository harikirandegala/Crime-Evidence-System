import { useCallback, useEffect, useMemo, useState, type FormEvent } from 'react';
import { Link } from 'react-router-dom';
import { ArrowLeftRight, Check, X } from 'lucide-react';
import { api, ApiClientError } from '../api/client';
import { StatusBadge } from '../components/StatusBadge';
import { useAuth } from '../context/AuthContext';
import type { EvidenceItem, UserRef } from '../types';

export function TransferCustodyPage() {
  const { user } = useAuth();
  const [items, setItems] = useState<EvidenceItem[]>([]);
  const [custodians, setCustodians] = useState<UserRef[]>([]);
  const [selectedId, setSelectedId] = useState('');
  const [toUserId, setToUserId] = useState('');
  const [note, setNote] = useState('');
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [evRes, custRes] = await Promise.all([
        api.listEvidence({ per_page: 50 }),
        api.listCustodians(),
      ]);
      setItems(evRes.items);
      setCustodians(custRes);
      if (custRes.length > 0 && !toUserId) setToUserId(custRes[0].id);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : 'Failed to load transfers.');
    } finally {
      setLoading(false);
    }
  }, [toUserId]);

  useEffect(() => {
    void load();
  }, [load]);

  const incoming = user
    ? items.filter((ev) => ev.status === 'InTransit' && ev.pending_custodian?.id === user.id)
    : [];
  const transferable = useMemo(
    () =>
      user
        ? items.filter(
            (ev) =>
              ev.current_custodian?.id === user.id &&
              (ev.status === 'InCustody' || ev.status === 'Verified'),
          )
        : [],
    [items, user],
  );
  const canInitiate = user ? ['police', 'investigator', 'forensic'].includes(user.role) : false;

  useEffect(() => {
    if (transferable.length > 0 && !transferable.some((t) => t.evidence_id === selectedId)) {
      setSelectedId(transferable[0].evidence_id);
    }
  }, [transferable, selectedId]);

  if (!user) return null;

  const handleRequest = async (e: FormEvent) => {
    e.preventDefault();
    if (!selectedId || !toUserId) return;
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const res = await api.requestTransfer(selectedId, toUserId, note || 'Custody transfer');
      setNotice(`Transfer requested on-chain (Tx: ${res.tx_hash.slice(0, 18)}...)`);
      setNote('');
      await load();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : 'Transfer request failed.');
    } finally {
      setBusy(false);
    }
  };

  const handleDecision = async (evidenceId: string, accept: boolean) => {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      if (accept) {
        await api.acceptTransfer(evidenceId, 'Custody accepted via inbox');
        setNotice(`Accepted custody of ${evidenceId}.`);
      } else {
        await api.rejectTransfer(evidenceId, 'Transfer rejected via inbox');
        setNotice(`Rejected transfer of ${evidenceId}.`);
      }
      await load();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : 'Transfer action failed.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <h1 style={{ margin: 0, fontSize: '1.4rem' }}>Custody Transfer Center</h1>

      {error && <div className="alert alert-error">{error}</div>}
      {notice && <div className="alert alert-success">{notice}</div>}

      <div className="card card-accent">
        <h2 style={{ marginTop: 0, fontSize: '1.05rem' }}>
          Incoming Transfer Inbox ({incoming.length})
        </h2>
        {loading ? (
          <p style={{ color: 'var(--text-muted)' }}>Checking pending transfers...</p>
        ) : incoming.length === 0 ? (
          <p style={{ color: 'var(--text-muted)' }}>No incoming transfers awaiting your acceptance.</p>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Evidence ID</th>
                  <th>Title</th>
                  <th>From Custodian</th>
                  <th>Status</th>
                  <th>Decision</th>
                </tr>
              </thead>
              <tbody>
                {incoming.map((ev) => (
                  <tr key={ev.evidence_id}>
                    <td className="mono">
                      <Link to={`/evidence/${encodeURIComponent(ev.evidence_id)}`}>{ev.evidence_id}</Link>
                    </td>
                    <td>{ev.title}</td>
                    <td>
                      {ev.current_custodian?.full_name} ({ev.current_custodian?.role})
                    </td>
                    <td>
                      <StatusBadge status={ev.status} />
                    </td>
                    <td style={{ display: 'flex', gap: '0.5rem' }}>
                      <button
                        type="button"
                        className="btn btn-success"
                        disabled={busy}
                        onClick={() => void handleDecision(ev.evidence_id, true)}
                      >
                        <Check size={15} /> Accept
                      </button>
                      <button
                        type="button"
                        className="btn btn-danger"
                        disabled={busy}
                        onClick={() => void handleDecision(ev.evidence_id, false)}
                      >
                        <X size={15} /> Reject
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {canInitiate && (
        <div className="card">
          <h2 style={{ marginTop: 0, fontSize: '1.05rem' }}>Initiate Outgoing Custody Transfer</h2>
          {transferable.length === 0 ? (
            <p style={{ color: 'var(--text-muted)' }}>
              You currently hold no evidence in <span className="mono">InCustody</span> or{' '}
              <span className="mono">Verified</span> status.
            </p>
          ) : (
            <form onSubmit={handleRequest} style={{ display: 'flex', flexDirection: 'column', gap: '0.9rem' }}>
              <div className="grid-2">
                <div className="field">
                  <label htmlFor="ev_select">Select Evidence Item</label>
                  <select
                    id="ev_select"
                    className="select"
                    value={selectedId}
                    onChange={(e) => setSelectedId(e.target.value)}
                  >
                    {transferable.map((ev) => (
                      <option key={ev.evidence_id} value={ev.evidence_id}>
                        {ev.evidence_id} — {ev.title} ({ev.status})
                      </option>
                    ))}
                  </select>
                </div>

                <div className="field">
                  <label htmlFor="recipient_select">Target Custodian</label>
                  <select
                    id="recipient_select"
                    className="select"
                    value={toUserId}
                    onChange={(e) => setToUserId(e.target.value)}
                  >
                    {custodians.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.full_name} ({c.role})
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div className="field">
                <label htmlFor="transfer_note">Chain-of-Custody Note</label>
                <input
                  id="transfer_note"
                  className="input"
                  value={note}
                  onChange={(e) => setNote(e.target.value)}
                  placeholder="e.g. Dispatched to FSL for forensic authentication"
                />
              </div>

              <div>
                <button type="submit" className="btn btn-primary" disabled={busy}>
                  <ArrowLeftRight size={16} /> Request On-Chain Transfer
                </button>
              </div>
            </form>
          )}
        </div>
      )}
    </>
  );
}
