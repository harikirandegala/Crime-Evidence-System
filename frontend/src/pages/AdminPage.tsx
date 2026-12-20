import { useCallback, useEffect, useState, type FormEvent } from 'react';
import { UserPlus } from 'lucide-react';
import { api, ApiClientError } from '../api/client';
import { RoleBadge } from '../components/StatusBadge';
import { formatUtcToLocal } from '../utils/date';
import type { AccessLogItem, AuthUser, UserRole } from '../types';

export function AdminPage() {
  const [users, setUsers] = useState<AuthUser[]>([]);
  const [logs, setLogs] = useState<AccessLogItem[]>([]);
  const [username, setUsername] = useState('');
  const [email, setEmail] = useState('');
  const [fullName, setFullName] = useState('');
  const [badge, setBadge] = useState('');
  const [role, setRole] = useState<UserRole>('police');
  const [password, setPassword] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const [uList, aRes] = await Promise.all([
        api.listUsers(),
        api.listAuditLogs({ per_page: 40 }),
      ]);
      setUsers(uList);
      setLogs(aRes.items);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : 'Failed to load admin console.');
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const handleCreateUser = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setNotice(null);
    try {
      await api.createUser({
        username: username.trim(),
        email: email.trim(),
        full_name: fullName.trim(),
        badge_or_dept_id: badge.trim(),
        role,
        password,
      });
      setNotice(`Created user '${username.trim()}'.`);
      setUsername('');
      setEmail('');
      setFullName('');
      setBadge('');
      setPassword('');
      await load();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : 'Failed to create user.');
    }
  };

  return (
    <>
      <h1 style={{ margin: 0, fontSize: '1.4rem' }}>Administrator Console &amp; Audit Viewer</h1>

      {error && <div className="alert alert-error">{error}</div>}
      {notice && <div className="alert alert-success">{notice}</div>}

      <div className="card">
        <h2 style={{ marginTop: 0, fontSize: '1.05rem' }}>Create System User</h2>
        <form onSubmit={handleCreateUser} style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))', gap: '0.75rem', alignItems: 'end' }}>
          <div className="field">
            <label htmlFor="new_username">Username</label>
            <input id="new_username" className="input" value={username} onChange={(e) => setUsername(e.target.value)} required />
          </div>
          <div className="field">
            <label htmlFor="new_email">Email</label>
            <input id="new_email" type="email" className="input" value={email} onChange={(e) => setEmail(e.target.value)} required />
          </div>
          <div className="field">
            <label htmlFor="new_fullname">Full Name</label>
            <input id="new_fullname" className="input" value={fullName} onChange={(e) => setFullName(e.target.value)} required />
          </div>
          <div className="field">
            <label htmlFor="new_badge">Badge / Dept ID</label>
            <input id="new_badge" className="input" value={badge} onChange={(e) => setBadge(e.target.value)} />
          </div>
          <div className="field">
            <label htmlFor="new_role">Role</label>
            <select id="new_role" className="select" value={role} onChange={(e) => setRole(e.target.value as UserRole)}>
              <option value="police">Police Officer</option>
              <option value="investigator">Investigation Officer</option>
              <option value="forensic">Forensic Expert</option>
              <option value="court">Court / Judge</option>
              <option value="admin">Admin</option>
            </select>
          </div>
          <div className="field">
            <label htmlFor="new_password">Password</label>
            <input id="new_password" type="password" className="input" value={password} onChange={(e) => setPassword(e.target.value)} required minLength={8} />
          </div>
          <button type="submit" className="btn btn-primary">
            <UserPlus size={16} /> Create User
          </button>
        </form>
      </div>

      <div className="card">
        <h2 style={{ marginTop: 0, fontSize: '1.05rem' }}>Registered Users ({users.length})</h2>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Username</th>
                <th>Name</th>
                <th>Role</th>
                <th>Status</th>
                <th>Manage</th>
              </tr>
            </thead>
            <tbody>
              {users.map((u) => (
                <tr key={u.id}>
                  <td className="mono">{u.username}</td>
                  <td>{u.full_name}</td>
                  <td>
                    <RoleBadge role={u.role} />
                  </td>
                  <td>{u.is_active ? 'Active' : 'Disabled'}</td>
                  <td style={{ display: 'flex', gap: '0.4rem', flexWrap: 'wrap' }}>
                    <select
                      aria-label={`Role for ${u.username}`}
                      className="select"
                      style={{ width: 'auto', padding: '0.25rem 0.5rem' }}
                      value={u.role}
                      onChange={(e) =>
                        void api
                          .updateUserRole(u.id, e.target.value as UserRole)
                          .then(() => load())
                          .catch((err) =>
                            setError(err instanceof ApiClientError ? err.message : 'Role update failed.'),
                          )
                      }
                    >
                      <option value="police">police</option>
                      <option value="investigator">investigator</option>
                      <option value="forensic">forensic</option>
                      <option value="court">court</option>
                      <option value="admin">admin</option>
                    </select>
                    <button
                      type="button"
                      className="btn btn-ghost"
                      style={{ padding: '0.25rem 0.6rem', fontSize: '0.8rem' }}
                      onClick={() =>
                        void api
                          .updateUserStatus(u.id, !u.is_active, true)
                          .then(() => load())
                          .catch((err) =>
                            setError(err instanceof ApiClientError ? err.message : 'Status update failed.'),
                          )
                      }
                    >
                      {u.is_active ? 'Disable' : 'Enable / Unlock'}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <div className="card">
        <h2 style={{ marginTop: 0, fontSize: '1.05rem' }}>Immutable Audit Log (Latest 40)</h2>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Timestamp</th>
                <th>User</th>
                <th>Action</th>
                <th>Evidence ID</th>
                <th>HTTP</th>
                <th>Details</th>
              </tr>
            </thead>
            <tbody>
              {logs.map((log) => (
                <tr key={log.id}>
                  <td style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>
                    {formatUtcToLocal(log.created_at)}
                  </td>
                  <td className="mono">{log.username || 'anonymous'}</td>
                  <td className="mono">{log.action}</td>
                  <td className="mono">{log.evidence_id || '—'}</td>
                  <td>{log.status_code}</td>
                  <td className="mono" style={{ fontSize: '0.76rem' }}>
                    {log.details || '—'}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </>
  );
}
