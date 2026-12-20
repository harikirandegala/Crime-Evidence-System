import { expect, test } from '@playwright/test';

test('end-to-end evidence lifecycle: register -> transfer -> analyse -> verify -> report', async ({
  page,
}) => {
  // Responsive mobile check on Login
  await page.setViewportSize({ width: 375, height: 812 });
  await page.goto('/login');
  await expect(page.getByText('CHAINVAULT FORENSICS')).toBeVisible();

  await page.setViewportSize({ width: 1280, height: 800 });

  // 1. Police logs in and registers evidence
  await page.getByLabel(/Username or Email/i).fill('police1');
  await page.getByLabel(/Password/i).fill('DemoPolice!2026');
  await page.getByRole('button', { name: /Sign In/i }).click();
  await expect(page.getByText('Operational Dashboard')).toBeVisible();

  await page.getByRole('link', { name: /Register Evidence/i }).click();
  const caseRef = `FIR-E2E-${Date.now()}`;
  await page.getByLabel(/Case Reference/i).fill(caseRef);
  await page.getByLabel(/Evidence Title/i).fill('E2E Gate Telemetry Log');
  await page.getByLabel(/Collection Location/i).fill('Port Gate 2');
  await page.getByLabel(/Description/i).fill('Playwright E2E evidence capture');
  await page.locator('#evidence_file_input').setInputFiles({
    name: 'e2e_evidence.txt',
    mimeType: 'text/plain',
    buffer: Buffer.from('Authentic E2E crime evidence payload bytes\n'),
  });
  await page.getByRole('button', { name: /Register & Anchor On-Chain/i }).click();

  await expect(page.getByText('On-Chain Registration Receipt')).toBeVisible();
  await page.getByRole('link', { name: /Open Evidence Detail/i }).click();

  const detailUrl = page.url();
  const evidenceId = decodeURIComponent(detailUrl.split('/evidence/')[1]);
  await expect(page.getByRole('heading', { name: 'E2E Gate Telemetry Log' })).toBeVisible();

  // 2. Police requests transfer to Forensic Lab
  const transferSelect = page.getByLabel(/Transfer Custody To/i);
  const forensicOpt = await transferSelect
    .locator('option', { hasText: '(forensic)' })
    .first()
    .getAttribute('value');
  if (!forensicOpt) throw new Error('Forensic custodian option not found');
  await transferSelect.selectOption(forensicOpt);
  await page.getByRole('button', { name: /Request Transfer/i }).click();
  await expect(page.getByText('Custody transfer requested on-chain.')).toBeVisible();

  // 3. Forensic logs in, accepts transfer, starts & completes analysis, transfers to Court
  await page.getByRole('button', { name: /Logout/i }).click();
  await page.getByLabel(/Username or Email/i).fill('forensic1');
  await page.getByLabel(/Password/i).fill('DemoForensic!2026');
  await page.getByRole('button', { name: /Sign In/i }).click();
  await expect(page.getByText('Operational Dashboard')).toBeVisible();

  await page.goto(`/evidence/${encodeURIComponent(evidenceId)}`);
  await page.getByRole('button', { name: /Accept Custody/i }).click();
  await expect(page.getByText('Custody transfer accepted.')).toBeVisible();

  await page.getByRole('button', { name: /Mark Under Analysis/i }).click();
  await expect(page.getByText('Marked Under Analysis.')).toBeVisible();

  await page.getByRole('button', { name: /Complete Analysis/i }).click();
  await expect(page.getByText('Forensic analysis completed.')).toBeVisible();

  const courtSelect = page.getByLabel(/Transfer Custody To/i);
  const courtOpt = await courtSelect
    .locator('option', { hasText: '(court)' })
    .first()
    .getAttribute('value');
  if (!courtOpt) throw new Error('Court custodian option not found');
  await courtSelect.selectOption(courtOpt);
  await page.getByRole('button', { name: /Request Transfer/i }).click();
  await expect(page.getByText('Custody transfer requested on-chain.')).toBeVisible();

  // 4. Court logs in, accepts custody, verifies integrity (INTACT), exports report
  await page.getByRole('button', { name: /Logout/i }).click();
  await page.getByLabel(/Username or Email/i).fill('court1');
  await page.getByLabel(/Password/i).fill('DemoCourt!2026');
  await page.getByRole('button', { name: /Sign In/i }).click();
  await expect(page.getByText('Operational Dashboard')).toBeVisible();

  await page.goto(`/evidence/${encodeURIComponent(evidenceId)}`);
  await page.getByRole('button', { name: /Accept Custody/i }).click();
  await expect(page.getByText('Custody transfer accepted.')).toBeVisible();

  await page.getByRole('link', { name: /Verify Integrity/i }).click();
  await page.getByLabel(/Select Evidence Item/i).selectOption(evidenceId);
  await page.getByRole('button', { name: /Run Verification/i }).click();
  await expect(page.getByText('VERIFICATION RESULT: INTACT')).toBeVisible();

  // 5. Generate PDF report from Reports page
  await page.getByRole('link', { name: /^Reports$/i }).click();
  await page.getByLabel(/Select Evidence Item/i).selectOption(evidenceId);
  const [download] = await Promise.all([
    page.waitForEvent('download'),
    page.getByRole('button', { name: /Evidence PDF/i }).click(),
  ]);
  expect(download.suggestedFilename()).toContain(evidenceId);
});
