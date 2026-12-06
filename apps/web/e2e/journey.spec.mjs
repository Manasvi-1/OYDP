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
async function submitAction(page, button) {
  await Promise.all([
    page.waitForResponse(
      (response) => {
        if (response.request().method() !== 'POST') return false
        const headers = response.request().headers()
        return Boolean(headers['next-action'] || headers['Next-Action'])
      },
      { timeout: 30_000 },
    ),
    button.click(),
  ])
}

async function submitAndReloadTab(page, buttonName, tabId, scope = page) {
  const path = new URL(page.url()).pathname
  await submitAction(page, scope.getByRole('button', { name: buttonName }))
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
  await expect(page.getByRole('heading', { name: label })).toBeVisible()
  await submitAction(page, page.getByRole('button', { name: /Sign out/ }))
  await page.goto('/')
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

async function createLifecycleProperty(page, label) {
  await signIn(page, 'alice', tenant, true)
  await page.goto('/properties/new')
  await page.getByLabel('Label').fill(label)
  await page.getByLabel('Jurisdiction').fill('Bengaluru Urban')
  await page.getByRole('button', { name: 'Save candidate' }).click()
  await expect(page.getByRole('heading', { name: label })).toBeVisible()
  return new URL(page.url()).pathname
}

test('collaborator accepts access from diligence and submits evidence for workspace review', async ({ page, browser }) => {
  test.setTimeout(180_000)
  const label = 'Synthetic collaboration property'
  const path = await createLifecycleProperty(page, label)
  await page.goto(path + '?tab=claims')
  await page.getByLabel('Claim statement').fill('Synthetic supporting claim')
  await submitAndReloadTab(page, 'Record unverified claim', 'claims')
  await expect(page.getByRole('article', { name: 'User-submitted claims' }).getByText('Synthetic supporting claim', { exact: true })).toBeVisible()
  await openPropertyTab(page, 'diligence', 'Diligence', (p) => p.getByRole('textbox', { name: 'Request title' }))
  await page.getByRole('textbox', { name: 'Request title' }).fill('Collaboration case')
  await page.getByRole('textbox', { name: 'Request note' }).fill('Collect supporting evidence.')
  await submitAndReloadTab(page, 'Open request', 'diligence')

  await openPropertyTab(page, 'collaboration', 'Collaboration', (p) => p.getByLabel('Invitee subject'))
  await page.getByLabel('Invitee subject').fill('bob')
  await page.getByLabel('Permission scope').selectOption('write')
  await page.getByLabel('Participant role').selectOption('diligence_collaborator')
  await page.getByRole('button', { name: 'Create invitation' }).click()
  const tokenElement = page.getByTestId('invitation-token')
  await expect(tokenElement).toBeVisible()
  const token = await tokenElement.innerText()
  expect(new URL(page.url()).searchParams.has('invite_token')).toBe(false)
  await page.reload()
  await expect(tokenElement).toHaveCount(0)

  const participant = await browser.newContext({ baseURL: new URL(page.url()).origin })
  try {
    const invitee = await participant.newPage()
    await signIn(invitee, 'bob', tenant, true)
    await invitee.goto(path + '?tab=collaboration')
    await expect(invitee.getByRole('heading', { name: 'That page is not available' })).toBeVisible()
    await invitee.goto('/diligence')
    const inbox = invitee.getByRole('region', { name: 'Invitations addressed to you' })
    await inbox.getByLabel('Invitation token').fill('synthetic-wrong-token')
    await inbox.getByRole('button', { name: 'Accept invitation' }).click()
    await expect(inbox.getByRole('alert')).toBeVisible()
    await inbox.getByLabel('Invitation token').fill(token)
    await inbox.getByRole('button', { name: 'Accept invitation' }).click()
    await expect(invitee.getByRole('heading', { name: label })).toBeVisible()

    const description = 'Collect the synthetic supporting claim'
    await page.getByLabel('Diligence request', { exact: true }).selectOption({ label: 'Collaboration case' })
    await page.getByLabel('Evidence request description').fill(description)
    await page.getByLabel('Responsible subject').fill('bob')
    await submitAndReloadTab(page, 'Open evidence request', 'collaboration')
    await expect(page.getByText(description, { exact: true })).toBeVisible()

    await invitee.reload()
    await invitee.getByLabel('Claim for evidence submission').selectOption({ label: 'Synthetic supporting claim' })
    await invitee.getByLabel('Evidence submission note').fill('Synthetic evidence submitted.')
    await submitAndReloadTab(invitee, 'Submit evidence', 'collaboration')
    await expect(invitee.getByText('submitted', { exact: true })).toBeVisible()

    await page.reload()
    await page.getByLabel('Evidence review findings').fill('Synthetic findings for workspace review.')
    await submitAndReloadTab(page, 'Record workspace review', 'collaboration')
    await expect(page.getByText('reviewed', { exact: true })).toBeVisible()
    await submitAndReloadTab(page, 'Close request', 'collaboration')
    const evidence = page.getByRole('region', { name: 'Diligence evidence requests' })
    await expect(evidence.getByText('closed', { exact: true })).toBeVisible()
    await expect(evidence.getByText('Not legally verified', { exact: true })).toBeVisible()
  } finally {
    await participant.close()
  }
})

test('passport creation requires live consent and preserves recorded history', async ({ page }) => {
  test.setTimeout(120_000)
  const path = await createLifecycleProperty(page, 'Synthetic passport property')
  await page.goto(path + '?tab=passport')
  const passport = page.getByRole('region', { name: 'Living property passport' })
  await page.getByRole('button', { name: 'Record passport version' }).click()
  await expect(page.getByText('Export consent required', { exact: true })).toBeVisible()
  await expect(passport.getByText('Version 1', { exact: true })).toHaveCount(0)

  await page.goto(path + '?tab=access')
  await page.getByRole('button', { name: 'Allow packet export' }).click()
  await expect(page.getByText('Export consent was recorded for this property.')).toBeVisible()
  await page.goto(path + '?tab=passport')
  await page.getByRole('button', { name: 'Record passport version' }).click()
  await expect(passport.getByText('Version 1', { exact: true })).toBeVisible()
  await expect(passport.getByText('No ownership assertion', { exact: true })).toBeVisible()

  await page.goto(path + '?tab=access')
  await page.getByRole('button', { name: 'Revoke export consent' }).click()
  await expect(page.getByText('Export consent revocation was submitted.')).toBeVisible()
  await page.goto(path + '?tab=passport')
  await page.getByRole('button', { name: 'Record passport version' }).click()
  await expect(page.getByText('Export consent required', { exact: true })).toBeVisible()
  await page.reload()
  await expect(passport.getByText('Version 1', { exact: true })).toBeVisible()
  await expect(passport.getByText('Version 2', { exact: true })).toHaveCount(0)
})

test('ownership tasks persist completion and cancellation without legal effect', async ({ page }) => {
  test.setTimeout(120_000)
  const path = await createLifecycleProperty(page, 'Synthetic task property')
  await page.goto(path + '?tab=tasks')
  for (const title of ['Gather workspace notes', 'Retire duplicate reminder']) {
    await page.getByLabel('Task title').fill(title)
    await page.getByLabel('Task body').fill('Synthetic workspace follow-up.')
    await submitAndReloadTab(page, 'Open ownership task', 'tasks')
    await expect(page.getByRole('heading', { name: title })).toBeVisible()
  }

  const completed = page.locator('article').filter({ has: page.getByRole('heading', { name: 'Gather workspace notes' }) })
  const cancelled = page.locator('article').filter({ has: page.getByRole('heading', { name: 'Retire duplicate reminder' }) })
  await completed.getByLabel('Completion note', { exact: true }).fill('Workspace notes gathered.')
  await submitAndReloadTab(page, 'Complete task', 'tasks', completed)
  await expect(completed.getByText('completed', { exact: true })).toBeVisible()
  await submitAndReloadTab(page, 'Cancel task', 'tasks', cancelled)
  await expect(cancelled.getByText('cancelled', { exact: true })).toBeVisible()
  await page.reload()
  await expect(completed.getByText('Workspace notes gathered.', { exact: true })).toBeVisible()
  await expect(cancelled.getByText('cancelled', { exact: true })).toBeVisible()
  await expect(cancelled.getByText('Legal effect: none', { exact: true })).toBeVisible()
  await expect(cancelled.getByRole('button', { name: 'Complete task' })).toHaveCount(0)
})
