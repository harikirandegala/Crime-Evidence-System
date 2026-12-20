import { useEffect, useState } from 'react';
import { NavLink, Outlet, useNavigate } from 'react-router-dom';
import {
  Activity,
  ArrowLeftRight,
  FileSpreadsheet,
  FileUp,
  FolderSearch,
  LayoutDashboard,
  LogOut,
  Menu,
  ShieldAlert,
  ShieldCheck,
  UserCog,
  X,
} from 'lucide-react';
import { api } from '../api/client';
import { useAuth } from '../context/AuthContext';
import type { HealthResponse } from '../types';
import { RoleBadge } from './StatusBadge';

export function Layout() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [health, setHealth] = useState<HealthResponse | null>(null);

  useEffect(() => {
    api
      .health()
      .then(setHealth)
      .catch(() => setHealth(null));
  }, []);

  const demoEnabled =
    import.meta.env.VITE_DEMO_MODE === 'true' || health?.demo_mode === true;

  const handleLogout = async () => {
    await logout();
    navigate('/login');
  };

  if (!user) return null;

  const canRegister = user.role === 'police' || user.role === 'investigator';
  const canVerify = user.role === 'forensic' || user.role === 'court';
  const canTransfer = user.role !== 'admin';
  const isAdmin = user.role === 'admin';

  return (
    <div className="app-shell">
      <aside className={`sidebar ${sidebarOpen ? 'open' : ''}`} aria-label="Primary Navigation">
        <div className="brand">
          <ShieldCheck size={26} color="#22d3ee" />
          <div>
            <div className="brand-title">CHAINVAULT</div>
            <div className="brand-sub">Crime Evidence Ledger</div>
          </div>
          <button
            type="button"
            className="mobile-menu-btn"
            style={{ marginLeft: 'auto' }}
            aria-label="Close navigation"
            onClick={() => setSidebarOpen(false)}
          >
            <X size={18} />
          </button>
        </div>

        <nav className="nav-list" onClick={() => setSidebarOpen(false)}>
          <NavLink to="/" end className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}>
            <LayoutDashboard size={17} /> Dashboard
          </NavLink>
          {canRegister && (
            <NavLink
              to="/register"
              className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}
            >
              <FileUp size={17} /> Register Evidence
            </NavLink>
          )}
          <NavLink
            to="/evidence"
            className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}
          >
            <FolderSearch size={17} /> Evidence Registry
          </NavLink>
          {canTransfer && (
            <NavLink
              to="/transfers"
              className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}
            >
              <ArrowLeftRight size={17} /> Transfer Custody
            </NavLink>
          )}
          {canVerify && (
            <NavLink
              to="/verify"
              className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}
            >
              <ShieldCheck size={17} /> Verify Integrity
            </NavLink>
          )}
          <NavLink
            to="/reports"
            className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}
          >
            <FileSpreadsheet size={17} /> Reports
          </NavLink>
          {isAdmin && (
            <NavLink
              to="/admin"
              className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}
            >
              <UserCog size={17} /> Admin & Audit
            </NavLink>
          )}
          {demoEnabled && (
            <NavLink
              to="/demo-tamper"
              className={({ isActive }) =>
                `nav-link demo-link ${isActive ? 'active' : ''}`
              }
            >
              <ShieldAlert size={17} /> Tamper Demo
            </NavLink>
          )}
        </nav>

        <div className="card" style={{ padding: '0.75rem', fontSize: '0.8rem' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.4rem', marginBottom: '0.3rem' }}>
            <Activity size={14} color={health?.components.blockchain.ok ? '#22c55e' : '#f59e0b'} />
            <strong>Ledger Status</strong>
          </div>
          <div style={{ color: 'var(--text-muted)' }}>
            API: {health ? 'Online' : 'Checking'} · Chain:{' '}
            {health?.components.blockchain.ok
              ? `Block #${health.components.blockchain.block_number ?? 0}`
              : 'Offline'}
          </div>
        </div>
      </aside>

      <div className="main-area">
        <header className="topbar">
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem' }}>
            <button
              type="button"
              className="mobile-menu-btn"
              aria-label="Open navigation"
              onClick={() => setSidebarOpen(true)}
            >
              <Menu size={18} />
            </button>
            <div>
              <span style={{ fontWeight: 600 }}>{user.full_name}</span>{' '}
              <span className="mono" style={{ fontSize: '0.78rem', color: 'var(--text-muted)' }}>
                ({user.badge_or_dept_id || user.username})
              </span>
            </div>
            <RoleBadge role={user.role} />
          </div>

          <button type="button" className="btn btn-ghost" onClick={handleLogout}>
            <LogOut size={16} /> Logout
          </button>
        </header>

        <main className="content">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
