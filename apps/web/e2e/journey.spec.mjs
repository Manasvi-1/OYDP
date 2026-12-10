import { expect, test } from '@playwright/test'

const tenant = process.env.E2E_TENANT_ID
const otherTenant = process.env.E2E_OTHER_TENANT_ID

async function signIn(page, subject, tenantId, mfa) {
  await page.goto('/')
  await page.getByRole('link', { name: 'Sign in' }).click()
  await expect(page.getByRole('heading', { name: 'Development sign-in' })).toBeVisible()
  await page.getByLabel('Subject').fill(subject)
  if (mfa) await page.getByRole('checkbox', { name: /amr/ }).check()
  else await page.getByRole('checkbox', { name: /amr/ }).uncheck()
  await page.getByRole('button', { name: 'Continue' }).click()
  // Callback may briefly render a same-origin bridge page before /connect.
  await page.waitForURL(/\/(connect|callback)(?:\?|$)/, { timeout: 30_000 })
  if (!page.url().includes('/connect')) {
    const continueLink = page.getByRole('link', { name: 'Continue' })
    if (await continueLink.count()) await continueLink.click()
    await page.waitForURL(/\/connect(?:\?|$)/, { timeout: 30_000 })
  }
  await page.getByLabel('Tenant ID').fill(tenantId)
  await page.getByRole('button', { name: 'Open workspace' }).click()
  await expect(page.getByRole('heading', { name: 'Overview' })).toBeVisible()
}

function workspaceNav(page) {
  return page.getByRole('complementary', { name: 'Workspace navigation' })
}

/** Soft tab links can stall under CI; wait for URL + ready marker, then hard-nav if needed. */
async function openPropertyTab(page, tabId, linkName, ready) {
  const tabs = page.getByRole('navigation', { name: 'Property sections' })
  await expect(tabs.getByRole('link', { name: linkName })).toBeVisible()
  await tabs.getByRole('link', { name: linkName }).click()
  try {
    await page.waitForURL((url) => url.searchParams.get('tab') === tabId, { timeout: 15_000, waitUntil: 'commit' })
  } catch {
    const current = new URL(page.url())
    await page.goto(`${current.pathname}?tab=${tabId}`)
    await page.waitForURL((url) => url.searchParams.get('tab') === tabId, { timeout: 15_000, waitUntil: 'commit' })
  }
  await expect(tabs.getByRole('link', { name: linkName })).toHaveAttribute('aria-current', 'page')
  await expect(ready(page)).toBeVisible({ timeout: 30_000 })
}

/** Server actions call the API from Node, so the browser never sees /v1/*; wait for Next-Action. */
async function submitAndReloadTab(page, buttonName, tabId) {
  const path = new URL(page.url()).pathname
  await Promise.all([
    page.waitForResponse(
      (response) => {
        if (response.request().method() !== 'POST') return false
        const headers = response.request().headers()
        return Boolean(headers['next-action'] || headers['Next-Action'])
      },
      { timeout: 30_000 },
    ),
    page.getByRole('button', { name: buttonName }).click(),
  ])
  await page.goto(`${path}?tab=${tabId}`)
  await page.waitForURL((url) => url.searchParams.get('tab') === tabId, { timeout: 15_000, waitUntil: 'commit' })
}

test.beforeEach(async ({ page }) => {
  await page.context().clearCookies()
})

test('signed-out visit returns to sign-in', async ({ page }) => {
  await page.goto('/properties')
  await expect(page).toHaveURL(/\/$/)
  await expect(page.getByRole('link', { name: 'Sign in' })).toBeVisible()
})

test('create, claim, document quarantine, diligence, audit, and engines', async ({ page }) => {
  test.setTimeout(180_000)
  const label = `Interview candidate ${Date.now()}`
  const statement = `Seller described <img src=x onerror=alert(1)> for ${label}`
  const note = `Packet index incomplete for ${label}`
  let dialog = false
  page.on('dialog', () => { dialog = true })
  await signIn(page, 'alice', tenant, true)
  await page.goto('/properties/new')
  await expect(page.getByRole('heading', { name: 'Create a property record' })).toBeVisible()
  await page.getByLabel('Label').fill(label)
  await page.getByLabel('Jurisdiction').fill('Bengaluru Urban')
  await page.getByRole('button', { name: 'Save candidate' }).click()
  await expect(page.getByRole('heading', { name: label })).toBeVisible()
  await page.waitForURL(/\/properties\/[0-9a-f-]{36}(?:\?|$)/, { timeout: 30_000 })
  await openPropertyTab(page, 'claims', 'Claims / evidence', (p) => p.getByLabel('Claim statement'))
  await page.getByLabel('Claim statement').fill(statement)
  await submitAndReloadTab(page, 'Record unverified claim', 'claims')
  await expect(page.getByText(statement, { exact: true })).toBeVisible({ timeout: 30_000 })
  await expect(page.getByText('unverified', { exact: false }).first()).toBeVisible()
  expect(dialog).toBe(false)
  await openPropertyTab(page, 'identifiers', 'Identifiers', (p) => p.getByRole('textbox', { name: 'Identifier' }))
  await page.getByRole('textbox', { name: 'Identifier' }).fill('12/3')
  await submitAndReloadTab(page, 'Save identifier', 'identifiers')
  await expect(page.getByText('12/3')).toBeVisible({ timeout: 30_000 })
  await page.getByRole('textbox', { name: 'Identifier' }).fill('12/4')
  await page.getByLabel('When the current value changes').selectOption('conflict')
  await submitAndReloadTab(page, 'Save identifier', 'identifiers')
  await openPropertyTab(page, 'graph', 'Evidence graph', (p) => p.getByRole('heading', { name: 'Unresolved evidence signals' }))
  await expect(page.locator('p').filter({ hasText: /^Conflicts with identifier / })).toBeVisible()
  await openPropertyTab(page, 'documents', 'Documents', (p) => p.locator('input[type=file]'))
  await page.locator('input[type=file]').setInputFiles({
    name: 'note.png',
    mimeType: 'image/png',
    buffer: Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a, 0x70, 0x6e, 0x67]),
  })
  await submitAndReloadTab(page, 'Upload document', 'documents')
  await expect(page.getByRole('region', { name: 'Private documents' }).getByText(/Quarantined · Scan unavailable/i)).toBeVisible({ timeout: 30_000 })
  await page.getByRole('button', { name: 'Request malware scan' }).click()
  await expect(page.getByText('Document scanner unavailable', { exact: true })).toBeVisible()
  await expect(page.getByRole('link', { name: 'Download authorized file' })).toHaveCount(0)
  await openPropertyTab(page, 'diligence', 'Diligence', (p) => p.getByRole('textbox', { name: 'Request title' }))
  await page.getByRole('textbox', { name: 'Request title' }).fill('Ask for the packet')
  await page.getByRole('textbox', { name: 'Request note' }).fill('List the papers you hold.')
  await submitAndReloadTab(page, 'Open request', 'diligence')
  await expect(page.getByRole('region', { name: 'Diligence' }).getByRole('heading', { name: 'Ask for the packet' })).toBeVisible({ timeout: 30_000 })
  await page.getByRole('region', { name: 'Diligence' }).getByLabel('Request note').fill(note)
  await submitAndReloadTab(page, 'Add note', 'diligence')
  await expect(page.getByText(note)).toBeVisible({ timeout: 30_000 })
  await submitAndReloadTab(page, 'Close request', 'diligence')
  await expect(page.getByText(/Diligence request closed|closed/i).first()).toBeVisible({ timeout: 30_000 })
  await openPropertyTab(page, 'audit', 'Audit', (p) => p.getByRole('region', { name: 'Audit' }))
  await expect(page.getByRole('region', { name: 'Audit' }).getByText('document.quarantined')).toBeVisible({ timeout: 30_000 })
  await workspaceNav(page).getByRole('link', { name: 'Engine directory', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Engine directory' })).toBeVisible()
  await expect(page.getByText('Property Identity & Evidence Graph')).toBeVisible()
  await workspaceNav(page).getByRole('link', { name: 'Search', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Property candidate search' })).toBeVisible()
  await expect(page.getByText(/blocked pending BB-06/i)).toBeVisible()
  await page.getByLabel('Identifier value').fill('12/3')
  await page.getByLabel('Jurisdiction tag').fill('Bengaluru Urban')
  await page.getByRole('button', { name: 'Search candidates' }).click()
  await expect(page.getByRole('link', { name: label, exact: true })).toBeVisible()
})

test('computes an annual feasibility worksheet from the engine directory', async ({ page }) => {
  await signIn(page, 'alice', tenant, true)
  await page.goto('/engines')
  const engine = page.getByRole('article').filter({ has: page.getByRole('heading', { name: 'Development & Business Feasibility' }) })
  await engine.getByRole('link', { name: 'Open live surface' }).click()
  await expect(page.getByRole('heading', { name: 'Development feasibility' })).toBeVisible()
  await page.getByLabel('Initial capital expenditure').fill('100')
  await page.getByLabel('Revenue', { exact: false }).fill('110')
  await page.getByRole('button', { name: 'Calculate feasibility' }).click()
  const base = page.getByRole('article').filter({ has: page.getByRole('heading', { name: 'Base', exact: true }) })
  await expect(base.getByText('10.0000%')).toBeVisible()
  await expect(base.getByText('₹0.00', { exact: true })).toBeVisible()
  await base.getByText('Annual cash flows').click()
  await expect(base.getByRole('row', { name: '1 ₹110.00 ₹10.00' })).toBeVisible()
})

test('calculates a market range from authorized comparable observations', async ({ page }) => {
  await signIn(page, 'alice', tenant, true)
  await page.goto('/market-comparables')
  await expect(page.getByRole('heading', { name: 'Market comparables' })).toBeVisible()
  const subject = page.getByRole('group', { name: 'Subject and filters' })
  await subject.getByLabel('Market area').fill('Bengaluru Urban / Indiranagar')
  await subject.getByLabel('Subject area', { exact: true }).fill('100')
  await subject.getByLabel('As-of date').fill('2026-04-01')
  for (const [index, price] of ['100000', '200000', '300000'].entries()) {
    const record = page.getByRole('group', { name: `Observation ${index + 1}`, exact: true })
    await record.getByLabel('Price (₹)').fill(price)
    await record.getByLabel('Area', { exact: true }).fill('100')
    await record.getByLabel('Observation date').fill('2026-03-01')
    await record.getByLabel('Source record reference').fill(`Synthetic observation ${index + 1}`)
    await record.getByRole('checkbox').check()
  }
  await page.getByRole('button', { name: 'Calculate indicative range' }).click()
  await expect(page.getByText('3 matched · 0 excluded')).toBeVisible()
  await expect(page.getByText('₹1,50,000.00 to ₹2,50,000.00')).toBeVisible()
  await expect(page.getByText('Sparse sample.', { exact: false })).toBeVisible()
})

test('the Property Advisor abstains when the tenant has no approved corpus', async ({ page }) => {
  await signIn(page, 'alice', tenant, true)
  await page.goto('/advisor')
  await page.getByLabel('Question').fill('Which documents should I gather for an apartment sale agreement?')
  await page.getByRole('button', { name: 'Ask advisor' }).click()
  await expect(page.getByText('abstained', { exact: true })).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Citations' })).toHaveCount(0)
})

test('records a private pin and plots an authorized spatial overlay', async ({ page }) => {
  await signIn(page, 'alice', tenant, true)
  await page.goto('/properties/new')
  await page.getByLabel('Label').fill('Synthetic spatial browser property')
  await page.getByLabel('Jurisdiction').fill('Bengaluru Urban')
  await page.getByRole('button', { name: 'Save candidate' }).click()
  await page.getByRole('link', { name: 'Open SpatialLedger' }).click()
  await page.getByText('Record property pin', { exact: true }).click()
  await page.getByLabel('Latitude').fill('12.935')
  await page.getByLabel('Longitude').fill('77.610')
  await page.getByLabel('Uncertainty (m)').fill('10')
  await page.getByRole('button', { name: 'Save pin' }).click()
  await expect(page.getByRole('img', { name: /Relative map/ })).toBeVisible()
  await expect(page.getByText(/WGS 84 12.935000/)).toBeVisible()

  await page.getByText('Import an authorized overlay layer', { exact: true }).click()
  await page.getByLabel('Layer name').fill('Synthetic map overlay')
  await page.getByRole('combobox', { name: 'Layer type', exact: true }).selectOption('amenity')
  await page.getByLabel('Source name').fill('Tenant-owned synthetic overlay')
  await page.getByLabel('Source date').fill('2026-01-01')
  await page.getByLabel('Accuracy limits').fill('Synthetic mapping estimate')
  await page.getByRole('checkbox').check()
  await page.getByRole('button', { name: 'Import layer' }).click()

  await page.getByText('Synthetic map overlay', { exact: true }).click()
  await page.getByLabel('Feature name').fill('Synthetic nearby point')
  await page.getByLabel('GeoJSON geometry').fill(JSON.stringify({ type: 'Point', coordinates: [77.611, 12.935] }))
  await page.getByRole('button', { name: 'Add feature' }).click()
  await expect(page.getByText('Synthetic nearby point', { exact: true }).last()).toBeVisible()
})

test('another tenant cannot see the candidate', async ({ page }) => {
  test.setTimeout(120_000)
  const label = `Private candidate ${Date.now()}`
  await signIn(page, 'alice', tenant, true)
  await page.goto('/properties/new')
  await expect(page.getByRole('heading', { name: 'Create a property record' })).toBeVisible()
  await page.getByLabel('Label').fill(label)
  await page.getByLabel('Jurisdiction').fill('Hyderabad')
  await page.getByRole('button', { name: 'Save candidate' }).click()
  await page.getByRole('button', { name: /Sign out/ }).click()
  await expect(page.getByRole('link', { name: 'Sign in' })).toBeVisible()
  await signIn(page, 'mallory', otherTenant, true)
  await page.goto('/properties')
  await expect(page.getByRole('heading', { level: 1, name: 'Properties', exact: true })).toBeVisible()
  await expect(page.locator('#workspace-main').getByText(label)).toHaveCount(0)
})

test('a token without the MFA claim cannot create a candidate', async ({ page }) => {
  await signIn(page, 'alice', tenant, false)
  await page.goto('/properties/new')
  await expect(page.getByRole('heading', { name: 'Create a property record' })).toBeVisible()
  await page.getByLabel('Label').fill('Should stay uncreated')
  await page.getByLabel('Jurisdiction').fill('Bengaluru Rural')
  await page.getByRole('button', { name: 'Save candidate' }).click()
  await expect(page.getByText(/MFA access token required|MFA claim does not allow|This session cannot perform/)).toBeVisible()
})
