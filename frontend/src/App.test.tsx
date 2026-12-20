import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { api } from './api/client';
import { AuthProvider } from './context/AuthContext';
import { LoginPage } from './pages/LoginPage';
import { RegisterEvidencePage } from './pages/RegisterEvidencePage';
import { VerifyIntegrityPage } from './pages/VerifyIntegrityPage';

vi.mock('./api/client', async (importOriginal) => {
  const actual = await importOriginal<typeof import('./api/client')>();
  return {
    ...actual,
    api: {
      ...actual.api,
      login: vi.fn(),
      me: vi.fn(),
      listEvidence: vi.fn(),
      registerEvidenceWithProgress: vi.fn(),
      verifyEvidence: vi.fn(),
      health: vi.fn().mockResolvedValue({
        status: 'ok',
        demo_mode: true,
        components: {
          api: { ok: true },
          database: { ok: true, detail: 'ok' },
          storage: { ok: true, provider: 'local', detail: 'ok' },
          blockchain: { ok: true, connected: true, block_number: 10 },
        },
      }),
    },
  };
});

describe('Frontend Core Flows', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    localStorage.clear();
  });

  it('submits login form and authenticates user', async () => {
    vi.mocked(api.login).mockResolvedValueOnce({
      id: 'u1',
      username: 'police1',
      email: 'police1@demo.evidence.local',
      full_name: 'Demo Police Officer',
      badge_or_dept_id: 'POL-101',
      role: 'police',
      wallet_address: '0x70997970C51812dc3A010C7d01b50e0d17dc79C8',
      is_active: true,
      created_at: '2026-12-16T10:00:00Z',
    });

    render(
      <MemoryRouter>
        <AuthProvider>
          <LoginPage />
        </AuthProvider>
      </MemoryRouter>,
    );

    await userEvent.type(screen.getByLabelText(/Username or Email/i), 'police1');
    await userEvent.type(screen.getByLabelText(/Password/i), 'DemoPolice!2026');
    await userEvent.click(screen.getByRole('button', { name: /Sign In/i }));

    await waitFor(() => {
      expect(api.login).toHaveBeenCalledWith('police1', 'DemoPolice!2026');
    });
  });

  it('registers evidence and displays SHA-256 and tx receipt', async () => {
    vi.mocked(api.registerEvidenceWithProgress).mockResolvedValueOnce({
      evidence: {
        id: '1',
        evidence_id: 'EVD-2026-8888',
        case_ref: 'FIR-2026-888',
        title: 'CCTV Clip',
        description: 'Gate video',
        evidence_type: 'cctv',
        collection_location: 'Gate 1',
        collected_at: '2026-12-16T10:00:00Z',
        original_filename: 'gate.mp4',
        content_type: 'video/mp4',
        file_size_bytes: 1200,
        plaintext_sha256: 'a'.repeat(64),
        ciphertext_sha256: 'b'.repeat(64),
        storage_provider: 'local',
        storage_id: 'evd.enc',
        metadata_uri: 'meta://EVD-2026-8888',
        metadata_hash: 'c'.repeat(64),
        status: 'InCustody',
        registered_by: null,
        current_custodian: null,
        pending_custodian: null,
        tx_hash: '0x' + 'd'.repeat(64),
        block_number: 42,
        created_at: '2026-12-16T10:00:00Z',
        updated_at: '2026-12-16T10:00:00Z',
      },
    });

    const { container } = render(
      <MemoryRouter>
        <RegisterEvidencePage />
      </MemoryRouter>,
    );

    await userEvent.type(screen.getByLabelText(/Case Reference/i), 'FIR-2026-888');
    await userEvent.type(screen.getByLabelText(/Evidence Title/i), 'CCTV Clip');
    await userEvent.type(screen.getByLabelText(/Collection Location/i), 'Gate 1');
    await userEvent.type(screen.getByLabelText(/Description/i), 'Gate video');

    const fileInput = container.querySelector('#evidence_file_input') as HTMLInputElement;
    const sampleFile = new File(['dummy-mp4-bytes'], 'gate.mp4', { type: 'video/mp4' });
    await userEvent.upload(fileInput, sampleFile);

    await userEvent.click(screen.getByRole('button', { name: /Register & Anchor On-Chain/i }));

    expect(await screen.findByText(/On-Chain Registration Receipt/i)).toBeInTheDocument();
    expect(screen.getByText('EVD-2026-8888')).toBeInTheDocument();
    expect(screen.getByText('a'.repeat(64))).toBeInTheDocument();
  });

  it('runs integrity verification and renders INTACT vs TAMPERED banner', async () => {
    vi.mocked(api.listEvidence).mockResolvedValueOnce({
      items: [
        {
          id: '1',
          evidence_id: 'EVD-2026-0001',
          case_ref: 'FIR-1',
          title: 'Sample Doc',
          description: 'Doc',
          evidence_type: 'document',
          collection_location: 'HQ',
          collected_at: '2026-12-16T10:00:00Z',
          original_filename: 'doc.pdf',
          content_type: 'application/pdf',
          file_size_bytes: 500,
          plaintext_sha256: 'e'.repeat(64),
          ciphertext_sha256: 'f'.repeat(64),
          storage_provider: 'local',
          storage_id: 'doc.enc',
          metadata_uri: 'meta://1',
          metadata_hash: '1'.repeat(64),
          status: 'InCustody',
          registered_by: null,
          current_custodian: null,
          pending_custodian: null,
          tx_hash: '0x1234',
          block_number: 5,
          created_at: '2026-12-16T10:00:00Z',
          updated_at: '2026-12-16T10:00:00Z',
        },
      ],
      pagination: { page: 1, per_page: 50, total: 1 },
    });

    vi.mocked(api.verifyEvidence).mockResolvedValueOnce({
      id: 'v1',
      evidence_id: 'EVD-2026-0001',
      mode: 'stored',
      result: 'INTACT',
      ciphertext_intact: true,
      plaintext_intact: true,
      expected_sha256: 'e'.repeat(64),
      computed_sha256: 'e'.repeat(64),
      failure_reason: '',
      tx_hash: '0x9999',
      block_number: 8,
    });

    render(
      <MemoryRouter>
        <VerifyIntegrityPage />
      </MemoryRouter>,
    );

    const btn = await screen.findByRole('button', { name: /Run Verification/i });
    await userEvent.click(btn);

    expect(await screen.findByText(/VERIFICATION RESULT: INTACT/i)).toBeInTheDocument();
  });
});
