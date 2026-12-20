import React from 'react';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { Layout } from './components/Layout';
import { AuthProvider, useAuth } from './context/AuthContext';
import { AdminPage } from './pages/AdminPage';
import { DashboardPage } from './pages/DashboardPage';
import { EvidenceDetailPage } from './pages/EvidenceDetailPage';
import { EvidenceListPage } from './pages/EvidenceListPage';
import { LoginPage } from './pages/LoginPage';
import { RegisterEvidencePage } from './pages/RegisterEvidencePage';
import { ReportsPage } from './pages/ReportsPage';
import { TamperDemoPage } from './pages/TamperDemoPage';
import { TransferCustodyPage } from './pages/TransferCustodyPage';
import { VerifyIntegrityPage } from './pages/VerifyIntegrityPage';
import type { UserRole } from './types';

function ProtectedRoute({
  children,
  roles,
}: {
  children: React.ReactNode;
  roles?: UserRole[];
}) {
  const { user, loading } = useAuth();
  if (loading) {
    return (
      <div style={{ padding: '2rem', color: 'var(--text-muted)' }}>
        Verifying session...
      </div>
    );
  }
  if (!user) return <Navigate to="/login" replace />;
  if (roles && !roles.includes(user.role)) return <Navigate to="/" replace />;
  return <>{children}</>;
}

export function AppRoutes() {
  const demoMode = import.meta.env.VITE_DEMO_MODE === 'true';

  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route
        element={
          <ProtectedRoute>
            <Layout />
          </ProtectedRoute>
        }
      >
        <Route path="/" element={<DashboardPage />} />
        <Route
          path="/register"
          element={
            <ProtectedRoute roles={['police', 'investigator']}>
              <RegisterEvidencePage />
            </ProtectedRoute>
          }
        />
        <Route path="/evidence" element={<EvidenceListPage />} />
        <Route path="/evidence/:evidenceId" element={<EvidenceDetailPage />} />
        <Route
          path="/transfers"
          element={
            <ProtectedRoute roles={['police', 'investigator', 'forensic', 'court']}>
              <TransferCustodyPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/verify"
          element={
            <ProtectedRoute roles={['forensic', 'court']}>
              <VerifyIntegrityPage />
            </ProtectedRoute>
          }
        />
        <Route path="/reports" element={<ReportsPage />} />
        <Route
          path="/admin"
          element={
            <ProtectedRoute roles={['admin']}>
              <AdminPage />
            </ProtectedRoute>
          }
        />
        {demoMode && <Route path="/demo-tamper" element={<TamperDemoPage />} />}
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}

export default function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <AppRoutes />
      </AuthProvider>
    </BrowserRouter>
  );
}
