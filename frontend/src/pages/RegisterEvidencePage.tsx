import { useState, type DragEvent, type FormEvent } from 'react';
import { Link } from 'react-router-dom';
import { CheckCircle2, FileUp } from 'lucide-react';
import { api, ApiClientError } from '../api/client';
import { StatusBadge } from '../components/StatusBadge';
import { formatUtcToLocal } from '../utils/date';
import type { EvidenceItem, EvidenceType } from '../types';

export function RegisterEvidencePage() {
  const [caseRef, setCaseRef] = useState('');
  const [title, setTitle] = useState('');
  const [description, setDescription] = useState('');
  const [evidenceType, setEvidenceType] = useState<EvidenceType>('cctv');
  const [location, setLocation] = useState('');
  const [note, setNote] = useState('Collected at crime scene and sealed');
  const [file, setFile] = useState<File | null>(null);
  const [dragging, setDragging] = useState(false);
  const [progress, setProgress] = useState(0);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [receipt, setReceipt] = useState<EvidenceItem | null>(null);

  const handleDrop = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setDragging(false);
    const dropped = e.dataTransfer.files?.[0];
    if (dropped) setFile(dropped);
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!file) {
      setError('Please select or drop an evidence file.');
      return;
    }
    setError(null);
    setReceipt(null);
    setSubmitting(true);
    setProgress(5);

    const fd = new FormData();
    fd.append('case_ref', caseRef.trim());
    fd.append('title', title.trim());
    fd.append('description', description.trim());
    fd.append('evidence_type', evidenceType);
    fd.append('collection_location', location.trim());
    fd.append('note', note.trim());
    fd.append('file', file);

    const idemKey = crypto.randomUUID ? crypto.randomUUID() : `${Date.now()}-${Math.random()}`;
    try {
      const res = await api.registerEvidenceWithProgress(fd, idemKey, setProgress);
      setReceipt(res.evidence);
      setProgress(100);
    } catch (err) {
      setError(
        err instanceof ApiClientError
          ? err.message
          : 'Failed to register evidence on blockchain.',
      );
      setProgress(0);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <>
      <div>
        <h1 style={{ margin: 0, fontSize: '1.4rem' }}>Register Digital / Physical Evidence</h1>
        <p style={{ margin: '0.25rem 0 0', color: 'var(--text-muted)', fontSize: '0.88rem' }}>
          Computes server-side SHA-256, encrypts with AES-256-GCM off-chain, and writes immutable
          custody proof to <span className="mono">EvidenceRegistry.sol</span>.
        </p>
      </div>

      {error && (
        <div className="alert alert-error" role="alert">
          {error}
        </div>
      )}

      <div className="card">
        <form onSubmit={handleSubmit} style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
          <div className="grid-2">
            <div className="field">
              <label htmlFor="case_ref">Case Reference (FIR / Docket)</label>
              <input
                id="case_ref"
                className="input"
                value={caseRef}
                onChange={(e) => setCaseRef(e.target.value)}
                placeholder="e.g. FIR-2026-204"
                required
              />
            </div>

            <div className="field">
              <label htmlFor="evidence_type">Evidence Category</label>
              <select
                id="evidence_type"
                className="select"
                value={evidenceType}
                onChange={(e) => setEvidenceType(e.target.value as EvidenceType)}
              >
                <option value="cctv">CCTV / Video</option>
                <option value="image">Photograph / Image</option>
                <option value="audio">Audio Recording</option>
                <option value="document">Document / Log</option>
                <option value="forensic_report">Forensic Report</option>
                <option value="other">Other</option>
              </select>
            </div>
          </div>

          <div className="grid-2">
            <div className="field">
              <label htmlFor="title">Evidence Title</label>
              <input
                id="title"
                className="input"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="e.g. Entrance Gate CCTV Clip"
                required
              />
            </div>

            <div className="field">
              <label htmlFor="location">Collection Location</label>
              <input
                id="location"
                className="input"
                value={location}
                onChange={(e) => setLocation(e.target.value)}
                placeholder="e.g. Metro Sector 2 Police Precinct"
                required
              />
            </div>
          </div>

          <div className="field">
            <label htmlFor="description">Description &amp; Context</label>
            <textarea
              id="description"
              className="textarea"
              rows={3}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="Describe collection context, seal number, or device source..."
              required
            />
          </div>

          <div className="field">
            <label htmlFor="note">Initial Custody Note (On-Chain)</label>
            <input
              id="note"
              className="input"
              value={note}
              onChange={(e) => setNote(e.target.value)}
            />
          </div>

          <div
            className={`dropzone ${dragging ? 'dragging' : ''}`}
            onDragOver={(e) => {
              e.preventDefault();
              setDragging(true);
            }}
            onDragLeave={() => setDragging(false)}
            onDrop={handleDrop}
            onClick={() => document.getElementById('evidence_file_input')?.click()}
            role="button"
            tabIndex={0}
            onKeyDown={(e) => {
              if (e.key === 'Enter' || e.key === ' ') {
                document.getElementById('evidence_file_input')?.click();
              }
            }}
          >
            <FileUp size={28} color="#22d3ee" style={{ marginBottom: '0.4rem' }} />
            <div style={{ fontWeight: 600 }}>
              {file ? `${file.name} (${file.size.toLocaleString()} bytes)` : 'Drag & drop evidence file here, or click to browse'}
            </div>
            <div style={{ fontSize: '0.8rem', color: 'var(--text-muted)', marginTop: '0.25rem' }}>
              Allowed: MP4, AVI, MOV, MKV, JPG, PNG, WEBP, WAV, MP3, PDF, TXT, JSON, CSV
            </div>
            <input
              id="evidence_file_input"
              type="file"
              style={{ display: 'none' }}
              onChange={(e) => setFile(e.target.files?.[0] || null)}
            />
          </div>

          {submitting && (
            <div>
              <div style={{ fontSize: '0.82rem', marginBottom: '0.35rem', color: 'var(--accent-cyan)' }}>
                Uploading, hashing, encrypting, and confirming on blockchain... {progress}%
              </div>
              <div className="progress-track">
                <div className="progress-fill" style={{ width: `${progress}%` }} />
              </div>
            </div>
          )}

          <div>
            <button type="submit" className="btn btn-primary" disabled={submitting}>
              <FileUp size={16} /> {submitting ? 'Anchoring Evidence...' : 'Register & Anchor On-Chain'}
            </button>
          </div>
        </form>
      </div>

      {receipt && (
        <div className="card card-accent">
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', marginBottom: '0.85rem' }}>
            <CheckCircle2 size={22} color="#22c55e" />
            <h2 style={{ margin: 0, fontSize: '1.1rem' }}>On-Chain Registration Receipt</h2>
            <StatusBadge status={receipt.status} />
          </div>

          <div style={{ display: 'grid', gap: '0.65rem', fontSize: '0.88rem' }}>
            <div>
              <strong>Evidence ID:</strong> <span className="mono">{receipt.evidence_id}</span>
            </div>
            <div>
              <strong>Server Plaintext SHA-256:</strong>
              <div className="hash-box">{receipt.plaintext_sha256}</div>
            </div>
            <div>
              <strong>Blockchain Transaction Hash:</strong>
              <div className="hash-box">{receipt.tx_hash}</div>
            </div>
            <div style={{ display: 'flex', gap: '1.5rem', flexWrap: 'wrap' }}>
              <div>
                <strong>Block Number:</strong> <span className="mono">{receipt.block_number}</span>
              </div>
              <div>
                <strong>Timestamp:</strong> {formatUtcToLocal(receipt.created_at)}
              </div>
              <div>
                <strong>Storage ID:</strong> <span className="mono">{receipt.storage_id}</span>
              </div>
            </div>
            <div>
              <Link
                to={`/evidence/${encodeURIComponent(receipt.evidence_id)}`}
                className="btn btn-ghost"
              >
                Open Evidence Detail &amp; Timeline
              </Link>
            </div>
          </div>
        </div>
      )}
    </>
  );
}
