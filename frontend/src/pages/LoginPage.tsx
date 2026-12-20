import { useState, type FormEvent } from 'react';
import { useNavigate } from 'react-router-dom';
import { Lock, ShieldCheck } from 'lucide-react';
import { ApiClientError } from '../api/client';
import { useAuth } from '../context/AuthContext';

const DEMO_ACCOUNTS = [
  { label: 'Police Officer', username: 'police1', pass: 'DemoPolice!2026' },
  { label: 'Investigator', username: 'investigator1', pass: 'DemoInvest!2026' },
  { label: 'Forensic Lab', username: 'forensic1', pass: 'DemoForensic!2026' },
  { label: 'Court / Judge', username: 'court1', pass: 'DemoCourt!2026' },
  { label: 'Admin', username: 'admin', pass: 'DemoAdmin!2026' },
];

export function LoginPage() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const demoMode = import.meta.env.VITE_DEMO_MODE === 'true';

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await login(username.trim(), password);
      navigate('/');
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : 'Unable to sign in right now.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div
      style={{
        minHeight: '100vh',
        display: 'grid',
        placeItems: 'center',
        padding: '1.5rem',
        background:
          'radial-gradient(circle at top, rgba(34,211,238,0.12), transparent 55%), var(--bg-canvas)',
      }}
    >
      <div className="card card-accent" style={{ width: '100%', maxWidth: '460px' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem', marginBottom: '1rem' }}>
          <ShieldCheck size={32} color="#22d3ee" />
          <div>
            <h1 style={{ margin: 0, fontSize: '1.25rem', fontFamily: 'var(--font-display)' }}>
              CHAINVAULT FORENSICS
            </h1>
            <p style={{ margin: 0, fontSize: '0.82rem', color: 'var(--text-muted)' }}>
              Blockchain Crime Evidence &amp; Chain-of-Custody Portal
            </p>
          </div>
        </div>

        {error && (
          <div className="alert alert-error" role="alert" style={{ marginBottom: '1rem' }}>
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} style={{ display: 'flex', flexDirection: 'column', gap: '0.9rem' }}>
          <div className="field">
            <label htmlFor="username">Username or Email</label>
            <input
              id="username"
              className="input"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              placeholder="e.g. police1"
              required
              autoComplete="username"
            />
          </div>

          <div className="field">
            <label htmlFor="password">Password</label>
            <input
              id="password"
              type="password"
              className="input"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Enter password"
              required
              autoComplete="current-password"
            />
          </div>

          <button type="submit" className="btn btn-primary" disabled={submitting}>
            <Lock size={16} /> {submitting ? 'Authenticating...' : 'Sign In'}
          </button>
        </form>

        {demoMode && (
          <div style={{ marginTop: '1.25rem', paddingTop: '1rem', borderTop: '1px solid var(--border-subtle)' }}>
            <div style={{ fontSize: '0.76rem', color: 'var(--accent-amber)', fontWeight: 600, marginBottom: '0.5rem' }}>
              DEMO MODE QUICK-FILL (Seeded Local Accounts)
            </div>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.4rem' }}>
              {DEMO_ACCOUNTS.map((acct) => (
                <button
                  key={acct.username}
                  type="button"
                  className="btn btn-ghost"
                  style={{ fontSize: '0.75rem', padding: '0.35rem 0.6rem' }}
                  onClick={() => {
                    setUsername(acct.username);
                    setPassword(acct.pass);
                    setError(null);
                  }}
                >
                  {acct.label}
                </button>
              ))}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
