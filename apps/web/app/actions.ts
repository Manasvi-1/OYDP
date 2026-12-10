'use server'

import { revalidatePath } from 'next/cache'
import { redirect } from 'next/navigation'

function refreshProperty(propertyId: string) {
  revalidatePath(`/properties/${propertyId}`)
}
import { ApiError, callPropertyApi, callPropertyUpload, MAX_DOCUMENT_BYTES } from '../lib/api'
import { UUID, academyCertificatesQuery, correctionRequestDecisionPath, parseSessionInput } from '../lib/contract.mjs'
import { parseDedupReviewInput } from '../lib/dedup.mjs'
import { parseDispositionInput } from '../lib/disposition.mjs'
import { clearPendingAuth, readPendingAuth } from '../lib/pending-auth'
import { clearSession, readSession, writeSession } from '../lib/session'

function bounce(path: string, error: unknown): never {
  const message = error instanceof ApiError ? error.message : 'The property service could not complete this request'
  const joiner = path.includes('?') ? '&' : '?'
  redirect(`${path}${joiner}error=${encodeURIComponent(message)}`)
}

export async function connectSession(formData: FormData) {
  const parsed = parseSessionInput({
    apiBase: String(formData.get('apiBase') ?? ''),
    tenantId: String(formData.get('tenantId') ?? ''),
    accessToken: String(formData.get('accessToken') ?? ''),
  })
  if (!parsed.ok) redirect(`/?error=${encodeURIComponent(parsed.error)}`)
  try {
    await callPropertyApi(parsed.session, '/v1/properties?limit=1')
    await writeSession(parsed.session)
    await clearPendingAuth()
  } catch (error) {
    bounce('/', error)
  }
  redirect('/overview')
}

export async function connectTenant(formData: FormData) {
  const pending = await readPendingAuth()
  if (!pending) redirect('/?error=' + encodeURIComponent('Sign in again to choose a tenant'))
  const parsed = parseSessionInput({
    tenantId: String(formData.get('tenantId') ?? ''),
    accessToken: pending.accessToken,
  })
  if (!parsed.ok) redirect(`/connect?error=${encodeURIComponent(parsed.error)}`)
  try {
    await callPropertyApi(parsed.session, '/v1/properties?limit=1')
    await writeSession(parsed.session)
    await clearPendingAuth()
  } catch (error) {
    bounce('/connect', error)
  }
  redirect('/overview')
}

export async function disconnectSession() {
  await clearSession()
  await clearPendingAuth()
  redirect('/')
}

export async function createProperty(formData: FormData) {
  const session = await readSession()
  if (!session) redirect('/')
  let created: { id?: string }
  try {
    created = await callPropertyApi(session, '/v1/properties', {
      method: 'POST',
      body: {
        label: String(formData.get('label') ?? ''),
        jurisdiction: String(formData.get('jurisdiction') ?? ''),
      },
    }) as { id?: string }
  } catch (error) {
    bounce('/properties/new', error)
  }
  if (!created.id || !UUID.test(created.id)) {
    redirect('/properties/new?error=' + encodeURIComponent('Property service returned an unexpected record'))
  }
  redirect(`/properties/${created.id}`)
}

export async function recordClaim(propertyId: string, formData: FormData) {
  if (!UUID.test(propertyId)) redirect('/properties')
  const session = await readSession()
  if (!session) redirect('/')
  const body: { statement: string; source_id?: string } = {
    statement: String(formData.get('statement') ?? ''),
  }
  const sourceId = String(formData.get('sourceId') ?? '').trim()
  if (sourceId) {
    if (!UUID.test(sourceId)) bounce(`/properties/${propertyId}?tab=claims`, new ApiError(422, 'Source ID must be a UUID'))
    body.source_id = sourceId
  }
  try {
    await callPropertyApi(session, `/v1/properties/${propertyId}/claims`, {
      method: 'POST',
      body,
    })
  } catch (error) {
    bounce(`/properties/${propertyId}?tab=claims`, error)
  }
  refreshProperty(propertyId)
}

export async function shareReadAccess(propertyId: string, formData: FormData) {
  if (!UUID.test(propertyId)) redirect('/properties')
  const session = await readSession()
  if (!session) redirect('/')
  const expiry = new Date(String(formData.get('expiresAt') ?? ''))
  if (Number.isNaN(expiry.getTime())) bounce(`/properties/${propertyId}?tab=access`, new ApiError(422, 'Expiry must be a real date'))
  try {
    await callPropertyApi(session, `/v1/properties/${propertyId}/access`, {
      method: 'PUT',
      body: {
        recipient_subject: String(formData.get('recipient') ?? ''),
        expires_at: expiry.toISOString(),
      },
    })
  } catch (error) {
    bounce(`/properties/${propertyId}?tab=access`, error)
  }
  redirect(`/properties/${propertyId}?tab=access&notice=read-access-updated`)
}

export async function correctProperty(propertyId: string, formData: FormData) {
  if (!UUID.test(propertyId)) redirect('/properties')
  const session = await readSession()
  if (!session) redirect('/')
  try {
    await callPropertyApi(session, `/v1/properties/${propertyId}`, {
      method: 'PATCH',
      body: {
        label: String(formData.get('label') ?? ''),
        jurisdiction: String(formData.get('jurisdiction') ?? ''),
      },
    })
  } catch (error) {
    bounce(`/properties/${propertyId}?tab=identity`, error)
  }
  redirect(`/properties/${propertyId}?tab=identity&notice=property-corrected`)
}

export async function requestPropertyCorrection(propertyId: string, formData: FormData) {
  if (!UUID.test(propertyId)) redirect('/properties')
  const session = await readSession()
  if (!session) redirect('/')
  try {
    await callPropertyApi(session, `/v1/properties/${propertyId}/correction-requests`, {
      method: 'POST',
      body: {
        label: String(formData.get('label') ?? ''),
        jurisdiction: String(formData.get('jurisdiction') ?? ''),
        reason: String(formData.get('reason') ?? ''),
      },
    })
  } catch (error) {
    bounce(`/properties/${propertyId}?tab=identity`, error)
  }
  redirect(`/properties/${propertyId}?tab=identity&notice=correction-requested`)
}

export async function decidePropertyCorrection(
  propertyId: string,
  requestId: string,
  formData: FormData,
) {
  if (!UUID.test(propertyId) || !UUID.test(requestId)) redirect('/properties')
  const session = await readSession()
  if (!session) redirect('/')
  const outcome = String(formData.get('outcome') ?? '')
  if (outcome !== 'approve' && outcome !== 'reject') {
    bounce(`/properties/${propertyId}?tab=identity`, new ApiError(422, 'Decision must be approve or reject'))
  }
  try {
    await callPropertyApi(session, correctionRequestDecisionPath(propertyId, requestId), {
      method: 'POST',
      body: {
        outcome,
        reason: String(formData.get('reason') ?? ''),
      },
    })
  } catch (error) {
    bounce(`/properties/${propertyId}?tab=identity`, error)
  }
  redirect(
    `/properties/${propertyId}?tab=identity&notice=${
      outcome === 'approve' ? 'correction-approved' : 'correction-rejected'
    }`,
  )
}

export async function grantWriteAccess(propertyId: string, formData: FormData) {
  if (!UUID.test(propertyId)) redirect('/properties')
  const session = await readSession()
  if (!session) redirect('/')
  const expiry = new Date(String(formData.get('expiresAt') ?? ''))
  if (Number.isNaN(expiry.getTime())) bounce(`/properties/${propertyId}?tab=access`, new ApiError(422, 'Expiry must be a real date'))
  try {
    await callPropertyApi(session, `/v1/properties/${propertyId}/writers`, {
      method: 'PUT',
      body: {
        recipient_subject: String(formData.get('recipient') ?? ''),
        expires_at: expiry.toISOString(),
      },
    })
  } catch (error) {
    bounce(`/properties/${propertyId}?tab=access`, error)
  }
  redirect(`/properties/${propertyId}?tab=access&notice=write-access-updated`)
}

export async function revokeWriteAccess(propertyId: string, formData: FormData) {
  if (!UUID.test(propertyId)) redirect('/properties')
  const session = await readSession()
  if (!session) redirect('/')
  try {
    await callPropertyApi(session, `/v1/properties/${propertyId}/writers`, {
      method: 'DELETE',
      body: { recipient_subject: String(formData.get('recipient') ?? '') },
    })
  } catch (error) {
    bounce(`/properties/${propertyId}?tab=access`, error)
  }
  redirect(`/properties/${propertyId}?tab=access&notice=write-access-revoked`)
}

export async function revokeReadAccess(propertyId: string, formData: FormData) {
  if (!UUID.test(propertyId)) redirect('/properties')
  const session = await readSession()
  if (!session) redirect('/')
  try {
    await callPropertyApi(session, `/v1/properties/${propertyId}/access`, {
      method: 'DELETE',
      body: { recipient_subject: String(formData.get('recipient') ?? '') },
    })
  } catch (error) {
    bounce(`/properties/${propertyId}?tab=access`, error)
  }
  redirect(`/properties/${propertyId}?tab=access&notice=read-access-revoked`)
}

const SCHEMES = new Set(['internal', 'survey', 'municipal', 'khata'])
const ORIGINS = new Set(['user_supplied', 'professional', 'published_notice'])
const PDF = Buffer.from('%PDF-')
const PNG = Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a])
const JPEG = Buffer.from([0xff, 0xd8, 0xff])

function mediaFor(bytes: Buffer) {
  if (bytes.subarray(0, PDF.length).equals(PDF)) return 'application/pdf'
  if (bytes.subarray(0, PNG.length).equals(PNG)) return 'image/png'
  if (bytes.subarray(0, JPEG.length).equals(JPEG)) return 'image/jpeg'
  return ''
}

export async function recordIdentifier(propertyId: string, formData: FormData) {
  if (!UUID.test(propertyId)) redirect('/properties')
  const session = await readSession()
  if (!session) redirect('/')
  const scheme = String(formData.get('scheme') ?? '')
  const identifierValue = String(formData.get('identifierValue') ?? '').trim()
  const resolution = String(formData.get('resolution') ?? '')
  if (!SCHEMES.has(scheme)) bounce(`/properties/${propertyId}?tab=identifiers`, new ApiError(422, 'Invalid identifier'))
  const body: { scheme: string; identifier_value: string; resolution?: string } = {
    scheme,
    identifier_value: identifierValue,
  }
  if (resolution === 'supersede' || resolution === 'conflict') body.resolution = resolution
  try {
    await callPropertyApi(session, `/v1/properties/${propertyId}/identifiers`, { method: 'POST', body })
  } catch (error) {
    bounce(`/properties/${propertyId}?tab=identifiers`, error)
  }
  redirect(`/properties/${propertyId}?tab=identifiers&notice=identifier-recorded`)
}

export async function registerSource(propertyId: string, formData: FormData) {
  if (!UUID.test(propertyId)) redirect('/properties')
  const session = await readSession()
  if (!session) redirect('/')
  const origin = String(formData.get('origin') ?? '')
  if (!ORIGINS.has(origin)) bounce(`/properties/${propertyId}?tab=claims`, new ApiError(422, 'Invalid source'))
  try {
    await callPropertyApi(session, '/v1/sources', {
      method: 'POST',
      body: {
        name: String(formData.get('name') ?? ''),
        origin,
        jurisdiction: String(formData.get('jurisdiction') ?? ''),
      },
    })
  } catch (error) {
    bounce(`/properties/${propertyId}?tab=claims`, error)
  }
  redirect(`/properties/${propertyId}?tab=claims&notice=source-registered`)
}

export async function withdrawSource(propertyId: string, formData: FormData) {
  if (!UUID.test(propertyId)) redirect('/properties')
  const session = await readSession()
  if (!session) redirect('/')
  const sourceId = String(formData.get('sourceId') ?? '')
  if (!UUID.test(sourceId)) bounce(`/properties/${propertyId}?tab=claims`, new ApiError(422, 'Invalid source'))
  try {
    await callPropertyApi(session, `/v1/sources/${sourceId}/withdrawal`, {
      method: 'POST',
      body: { reason: String(formData.get('reason') ?? '') },
    })
  } catch (error) {
    bounce(`/properties/${propertyId}?tab=claims`, error)
  }
  redirect(`/properties/${propertyId}?tab=claims&notice=source-withdrawn`)
}

export async function recordReview(propertyId: string, formData: FormData) {
  if (!UUID.test(propertyId)) redirect('/properties')
  const session = await readSession()
  if (!session) redirect('/')
  const disposition = String(formData.get('disposition') ?? '')
  if (disposition !== 'recorded' && disposition !== 'abstained') {
    bounce(`/properties/${propertyId}?tab=claims`, new ApiError(422, 'A review is recorded or abstained. It is not title.'))
  }
  const body: {
    disposition: string
    statement: string
    source_id?: string
    claim_id?: string
    document_id?: string
    identifier_id?: string
  } = {
    disposition,
    statement: String(formData.get('statement') ?? ''),
  }
  const sourceId = String(formData.get('sourceId') ?? '').trim()
  const claimId = String(formData.get('claimId') ?? '').trim()
  const documentId = String(formData.get('documentId') ?? '').trim()
  const identifierId = String(formData.get('identifierId') ?? '').trim()
  if (sourceId) {
    if (!UUID.test(sourceId)) bounce(`/properties/${propertyId}?tab=claims`, new ApiError(422, 'Source ID must be a UUID'))
    body.source_id = sourceId
  }
  if (claimId) {
    if (!UUID.test(claimId)) bounce(`/properties/${propertyId}?tab=claims`, new ApiError(422, 'Claim ID must be a UUID'))
    body.claim_id = claimId
  }
  if (documentId) {
    if (!UUID.test(documentId)) bounce(`/properties/${propertyId}?tab=claims`, new ApiError(422, 'Document ID must be a UUID'))
    body.document_id = documentId
  }
  if (identifierId) {
    if (!UUID.test(identifierId)) bounce(`/properties/${propertyId}?tab=claims`, new ApiError(422, 'Identifier ID must be a UUID'))
    body.identifier_id = identifierId
  }
  try {
    await callPropertyApi(session, `/v1/properties/${propertyId}/reviews`, { method: 'POST', body })
  } catch (error) {
    bounce(`/properties/${propertyId}?tab=claims`, error)
  }
  redirect(`/properties/${propertyId}?tab=claims&notice=review-recorded`)
}

export async function recordEvidenceConflictDisposition(propertyId: string, formData: FormData) {
  if (!UUID.test(propertyId)) redirect('/properties')
  const session = await readSession()
  if (!session) redirect('/')
  const parsed = parseDispositionInput({
    signalKind: String(formData.get('signalKind') ?? ''),
    signalId: String(formData.get('signalId') ?? ''),
    outcome: String(formData.get('outcome') ?? ''),
    reason: String(formData.get('reason') ?? ''),
  })
  if (!parsed.ok || !('body' in parsed)) {
    const message = 'error' in parsed ? String(parsed.error) : 'Invalid disposition'
    bounce(`/properties/${propertyId}?tab=graph`, new ApiError(422, message))
  }
  try {
    await callPropertyApi(session, `/v1/properties/${propertyId}/evidence-conflict-dispositions`, {
      method: 'POST',
      body: parsed.body,
    })
  } catch (error) {
    bounce(`/properties/${propertyId}?tab=graph`, error)
  }
  redirect(`/properties/${propertyId}?tab=graph&notice=conflict-disposition-recorded`)
}

export async function generateDedupCandidates() {
  const session = await readSession()
  if (!session) redirect('/')
  try {
    await callPropertyApi(session, '/v1/dedup-candidates/generate', { method: 'POST' })
  } catch (error) {
    bounce('/dedup', error)
  }
  redirect('/dedup?notice=dedup-generated')
}

export async function recordDedupReview(formData: FormData) {
  const session = await readSession()
  if (!session) redirect('/')
  const parsed = parseDedupReviewInput({
    candidateId: String(formData.get('candidateId') ?? ''),
    outcome: String(formData.get('outcome') ?? ''),
    reason: String(formData.get('reason') ?? ''),
  })
  if (!parsed.ok || !('body' in parsed) || !('candidateId' in parsed)) {
    const message = 'error' in parsed ? String(parsed.error) : 'Invalid dedup review'
    bounce('/dedup', new ApiError(422, message))
  }
  try {
    await callPropertyApi(session, `/v1/dedup-candidates/${parsed.candidateId}/reviews`, {
      method: 'POST',
      body: parsed.body,
    })
  } catch (error) {
    bounce(`/dedup?candidate=${parsed.candidateId}`, error)
  }
  redirect(`/dedup?candidate=${parsed.candidateId}&notice=dedup-reviewed`)
}

export async function attributeDocument(propertyId: string, documentId: string, formData: FormData) {
  if (!UUID.test(propertyId) || !UUID.test(documentId)) redirect('/properties')
  const session = await readSession()
  if (!session) redirect('/')
  const body: { claim_id?: string; source_id?: string; identifier_id?: string } = {}
  const claimId = String(formData.get('claimId') ?? '').trim()
  const sourceId = String(formData.get('sourceId') ?? '').trim()
  const identifierId = String(formData.get('identifierId') ?? '').trim()
  if (claimId) {
    if (!UUID.test(claimId)) bounce(`/properties/${propertyId}?tab=documents`, new ApiError(422, 'Claim ID must be a UUID'))
    body.claim_id = claimId
  }
  if (sourceId) {
    if (!UUID.test(sourceId)) bounce(`/properties/${propertyId}?tab=documents`, new ApiError(422, 'Source ID must be a UUID'))
    body.source_id = sourceId
  }
  if (identifierId) {
    if (!UUID.test(identifierId)) bounce(`/properties/${propertyId}?tab=documents`, new ApiError(422, 'Identifier ID must be a UUID'))
    body.identifier_id = identifierId
  }
  if (!body.claim_id && !body.source_id && !body.identifier_id) {
    bounce(`/properties/${propertyId}?tab=documents`, new ApiError(422, 'Choose at least one attribution reference'))
  }
  try {
    await callPropertyApi(session, `/v1/properties/${propertyId}/documents/${documentId}/attribution`, {
      method: 'PUT',
      body,
    })
  } catch (error) {
    bounce(`/properties/${propertyId}?tab=documents`, error)
  }
  redirect(`/properties/${propertyId}?tab=documents&notice=document-attributed`)
}

export async function grantExportConsent(propertyId: string) {
  if (!UUID.test(propertyId)) redirect('/properties')
  const session = await readSession()
  if (!session) redirect('/')
  try {
    await callPropertyApi(session, `/v1/properties/${propertyId}/consents`, {
      method: 'POST',
      body: { purpose: 'passport_export' },
    })
  } catch (error) {
    bounce(`/properties/${propertyId}?tab=access`, error)
  }
  redirect(`/properties/${propertyId}?tab=access&notice=consent-recorded`)
}

export async function revokeExportConsent(propertyId: string) {
  if (!UUID.test(propertyId)) redirect('/properties')
  const session = await readSession()
  if (!session) redirect('/')
  try {
    await callPropertyApi(session, `/v1/properties/${propertyId}/consents`, {
      method: 'DELETE',
      body: { purpose: 'passport_export' },
    })
  } catch (error) {
    bounce(`/properties/${propertyId}?tab=access`, error)
  }
  redirect(`/properties/${propertyId}?tab=access&notice=consent-revoked`)
}

export async function uploadDocument(propertyId: string, formData: FormData) {
  if (!UUID.test(propertyId)) redirect('/properties')
  const session = await readSession()
  if (!session) redirect('/')
  const file = formData.get('document')
  if (!(file instanceof File) || file.size < 1 || file.size > MAX_DOCUMENT_BYTES) {
    bounce(`/properties/${propertyId}?tab=documents`, new ApiError(413, 'Document exceeds the size limit'))
  }
  const bytes = Buffer.from(await file.arrayBuffer())
  if (bytes.byteLength < 1 || bytes.byteLength > MAX_DOCUMENT_BYTES) {
    bounce(`/properties/${propertyId}?tab=documents`, new ApiError(413, 'Document exceeds the size limit'))
  }
  const media = mediaFor(bytes)
  if (!media) bounce(`/properties/${propertyId}?tab=documents`, new ApiError(422, 'Document content does not match an allowed type'))
  try {
    await callPropertyUpload(session, `/v1/properties/${propertyId}/documents`, bytes, media)
  } catch (error) {
    bounce(`/properties/${propertyId}?tab=documents`, error)
  }
  refreshProperty(propertyId)
}

export async function requestDocumentScan(
  propertyId: string, documentId: string, _previous: string | null, _formData: FormData,
): Promise<string | null> {
  if (!UUID.test(propertyId) || !UUID.test(documentId)) {
    return 'The document is unavailable.'
  }
  const session = await readSession()
  if (!session) redirect('/')
  try {
    await callPropertyApi(session, `/v1/properties/${propertyId}/documents/${documentId}/scan`, { method: 'POST' })
  } catch (error) {
    return error instanceof ApiError ? error.message : 'The property service could not complete this request'
  }
  refreshProperty(propertyId)
  return null
}

export async function openDiligenceRequest(propertyId: string, formData: FormData) {
  if (!UUID.test(propertyId)) redirect('/properties')
  const session = await readSession()
  if (!session) redirect('/')
  try {
    await callPropertyApi(session, `/v1/properties/${propertyId}/requests`, {
      method: 'POST',
      body: {
        title: String(formData.get('title') ?? ''),
        body: String(formData.get('body') ?? ''),
      },
    })
  } catch (error) {
    bounce(`/properties/${propertyId}?tab=diligence`, error)
  }
  refreshProperty(propertyId)
}

export async function addDiligenceNote(propertyId: string, requestId: string, formData: FormData) {
  if (!UUID.test(propertyId) || !UUID.test(requestId)) redirect('/properties')
  const session = await readSession()
  if (!session) redirect('/')
  try {
    await callPropertyApi(session, `/v1/properties/${propertyId}/requests/${requestId}/notes`, {
      method: 'POST',
      body: { body: String(formData.get('body') ?? '') },
    })
  } catch (error) {
    bounce(`/properties/${propertyId}?tab=diligence`, error)
  }
  refreshProperty(propertyId)
}

export async function closeDiligenceRequest(propertyId: string, requestId: string) {
  if (!UUID.test(propertyId) || !UUID.test(requestId)) redirect('/properties')
  const session = await readSession()
  if (!session) redirect('/')
  try {
    await callPropertyApi(session, `/v1/properties/${propertyId}/requests/${requestId}/close`, {
      method: 'POST',
    })
  } catch (error) {
    bounce(`/properties/${propertyId}?tab=diligence`, error)
  }
  refreshProperty(propertyId)
}

export async function createPassportVersion(propertyId: string) {
  if (!UUID.test(propertyId)) redirect('/properties')
  const session = await readSession()
  if (!session) redirect('/')
  try {
    await callPropertyApi(session, `/v1/properties/${propertyId}/passport-versions`, {
      method: 'POST',
    })
  } catch (error) {
    bounce(`/properties/${propertyId}?tab=passport`, error)
  }
  refreshProperty(propertyId)
}

export async function openTransactionCase(propertyId: string, formData: FormData) {
  if (!UUID.test(propertyId)) redirect('/properties')
  const session = await readSession()
  if (!session) redirect('/')
  const diligenceRaw = String(formData.get('diligence_request_id') ?? '').trim()
  const body: Record<string, string> = {
    title: String(formData.get('title') ?? ''),
    summary: String(formData.get('summary') ?? ''),
  }
  if (diligenceRaw && UUID.test(diligenceRaw)) body.diligence_request_id = diligenceRaw
  try {
    await callPropertyApi(session, `/v1/properties/${propertyId}/transaction-cases`, {
      method: 'POST',
      body,
    })
  } catch (error) {
    bounce(`/properties/${propertyId}?tab=transaction`, error)
  }
  refreshProperty(propertyId)
}

type PassportShareFormState = { error: string } | { shareId: string; retrievalToken: string } | null

export async function createPassportShare(
  propertyId: string,
  _previous: PassportShareFormState,
  formData: FormData,
): Promise<PassportShareFormState> {
  if (!UUID.test(propertyId)) redirect('/properties')
  const session = await readSession()
  if (!session) redirect('/')
  const versionId = String(formData.get('passport_version_id') ?? '').trim()
  const fields = String(formData.get('selected_fields') ?? '')
    .split(',')
    .map((part) => part.trim())
    .filter(Boolean)
  const claimIds = String(formData.get('selected_claim_ids') ?? '')
    .split(',')
    .map((part) => part.trim())
    .filter(Boolean)
  const documentIds = String(formData.get('selected_document_ids') ?? '')
    .split(',')
    .map((part) => part.trim())
    .filter(Boolean)
  try {
    const share = await callPropertyApi(session, `/v1/properties/${propertyId}/passport-shares`, {
      method: 'POST',
      body: {
        passport_version_id: versionId,
        recipient_subject: String(formData.get('recipient_subject') ?? ''),
        purpose: String(formData.get('purpose') ?? 'diligence_review'),
        selected_fields: fields,
        selected_claim_ids: claimIds,
        selected_document_ids: documentIds,
        valid_until: String(formData.get('valid_until') ?? ''),
      },
    }) as { id?: string; retrieval_token?: string }
    if (!share.id || !share.retrieval_token) return { error: 'The API did not return the share credentials.' }
    revalidatePath('/properties/' + propertyId)
    return { shareId: share.id, retrievalToken: share.retrieval_token }
  } catch (error) {
    return { error: error instanceof ApiError ? error.message : 'Passport share could not be created.' }
  }
}

export async function revokePassportShare(propertyId: string, shareId: string) {
  if (!UUID.test(propertyId) || !UUID.test(shareId)) redirect('/properties')
  const session = await readSession()
  if (!session) redirect('/')
  try {
    await callPropertyApi(session, `/v1/properties/${propertyId}/passport-shares/${shareId}/revoke`, {
      method: 'POST',
    })
  } catch (error) {
    bounce(`/properties/${propertyId}?tab=passport`, error)
  }
  redirect(`/properties/${propertyId}?tab=passport&notice=passport-share-revoked`)
}

export async function openPassportLifecycle(propertyId: string, formData: FormData) {
  if (!UUID.test(propertyId)) redirect('/properties')
  const session = await readSession()
  if (!session) redirect('/')
  const kind = String(formData.get('request_kind') ?? '').trim()
  const body: Record<string, string> = {
    request_kind: kind,
    reason: String(formData.get('reason') ?? ''),
  }
  const holdUntil = String(formData.get('hold_until') ?? '').trim()
  if (holdUntil) body.hold_until = holdUntil
  try {
    await callPropertyApi(session, `/v1/properties/${propertyId}/passport-lifecycle-requests`, {
      method: 'POST',
      body,
    })
  } catch (error) {
    bounce(`/properties/${propertyId}?tab=passport`, error)
  }
  redirect(`/properties/${propertyId}?tab=passport&notice=passport-lifecycle-recorded`)
}

export async function decidePassportLifecycle(propertyId: string, requestId: string, formData: FormData) {
  if (!UUID.test(propertyId) || !UUID.test(requestId)) redirect('/properties')
  const session = await readSession()
  if (!session) redirect('/')
  try {
    await callPropertyApi(
      session,
      `/v1/properties/${propertyId}/passport-lifecycle-requests/${requestId}/decide`,
      {
        method: 'POST',
        body: {
          decision: String(formData.get('decision') ?? ''),
          decision_note: String(formData.get('decision_note') ?? ''),
        },
      },
    )
  } catch (error) {
    bounce(`/properties/${propertyId}?tab=passport`, error)
  }
  redirect(`/properties/${propertyId}?tab=passport&notice=passport-lifecycle-decided`)
}

export async function openOwnershipAction(propertyId: string, formData: FormData) {
  if (!UUID.test(propertyId)) redirect('/properties')
  const session = await readSession()
  if (!session) redirect('/')
  const assignee = String(formData.get('assignee_subject') ?? '').trim()
  const dueRaw = String(formData.get('due_at') ?? '').trim()
  const dueTimezone = String(formData.get('due_timezone') ?? '').trim()
  const body: Record<string, string> = {
    title: String(formData.get('title') ?? ''),
    body: String(formData.get('body') ?? ''),
  }
  if (assignee) body.assignee_subject = assignee
  if (dueRaw) body.due_at = dueRaw
  if (dueTimezone) body.due_timezone = dueTimezone
  try {
    await callPropertyApi(session, `/v1/properties/${propertyId}/ownership-actions`, {
      method: 'POST',
      body,
    })
  } catch (error) {
    bounce(`/properties/${propertyId}?tab=tasks`, error)
  }
  refreshProperty(propertyId)
}

export async function completeOwnershipAction(propertyId: string, actionId: string, formData: FormData) {
  if (!UUID.test(propertyId) || !UUID.test(actionId)) redirect('/properties')
  const session = await readSession()
  if (!session) redirect('/')
  const documentId = String(formData.get('completion_document_id') ?? '').trim()
  const body: Record<string, string> = {
    completion_note: String(formData.get('completion_note') ?? ''),
  }
  if (documentId) body.completion_document_id = documentId
  try {
    await callPropertyApi(session, `/v1/properties/${propertyId}/ownership-actions/${actionId}/complete`, {
      method: 'POST',
      body,
    })
  } catch (error) {
    bounce(`/properties/${propertyId}?tab=tasks`, error)
  }
  refreshProperty(propertyId)
}

export async function cancelOwnershipAction(propertyId: string, actionId: string) {
  if (!UUID.test(propertyId) || !UUID.test(actionId)) redirect('/properties')
  const session = await readSession()
  if (!session) redirect('/')
  try {
    await callPropertyApi(session, `/v1/properties/${propertyId}/ownership-actions/${actionId}/cancel`, {
      method: 'POST',
    })
  } catch (error) {
    bounce(`/properties/${propertyId}?tab=tasks`, error)
  }
  refreshProperty(propertyId)
}

export async function createParticipantInvitation(propertyId: string, formData: FormData) {
  if (!UUID.test(propertyId)) redirect('/properties')
  const session = await readSession()
  if (!session) redirect('/')
  let expiresAt = String(formData.get('expires_at') ?? '').trim()
  if (expiresAt && !/[zZ]|[+-]\d{2}:?\d{2}$/.test(expiresAt)) {
    expiresAt = `${expiresAt.length === 16 ? `${expiresAt}:00` : expiresAt}Z`
  }
  let created: { invitation_token?: string }
  try {
    created = await callPropertyApi(session, `/v1/properties/${propertyId}/invitations`, {
      method: 'POST',
      body: {
        invitee_subject: String(formData.get('invitee_subject') ?? ''),
        expires_at: expiresAt,
        permission_scope: String(formData.get('permission_scope') ?? 'read'),
        participant_role: String(formData.get('participant_role') ?? 'viewer'),
      },
    }) as { invitation_token?: string }
  } catch (error) {
    bounce(`/properties/${propertyId}?tab=collaboration`, error)
  }
  const token = typeof created.invitation_token === 'string' ? created.invitation_token : ''
  const tokenQuery = token ? `&invite_token=${encodeURIComponent(token)}` : ''
  redirect(`/properties/${propertyId}?tab=collaboration&notice=invitation-created${tokenQuery}`)
}

export async function revokeParticipantInvitation(propertyId: string, invitationId: string) {
  if (!UUID.test(propertyId) || !UUID.test(invitationId)) redirect('/properties')
  const session = await readSession()
  if (!session) redirect('/')
  try {
    await callPropertyApi(session, `/v1/properties/${propertyId}/invitations/${invitationId}/revoke`, {
      method: 'POST',
    })
  } catch (error) {
    bounce(`/properties/${propertyId}?tab=collaboration`, error)
  }
  refreshProperty(propertyId)
}

export async function acceptParticipantInvitation(formData: FormData) {
  const session = await readSession()
  if (!session) redirect('/')
  const invitationId = String(formData.get('invitation_id') ?? '')
  const propertyId = String(formData.get('property_id') ?? '')
  if (!UUID.test(invitationId)) redirect('/properties')
  try {
    await callPropertyApi(session, `/v1/participant-invitations/${invitationId}/accept`, {
      method: 'POST',
      body: { invitation_token: String(formData.get('invitation_token') ?? '') },
    })
  } catch (error) {
    bounce(UUID.test(propertyId) ? `/properties/${propertyId}?tab=collaboration` : '/properties', error)
  }
  if (UUID.test(propertyId)) refreshProperty(propertyId)
  else redirect('/properties')
}

export async function rejectParticipantInvitation(formData: FormData) {
  const session = await readSession()
  if (!session) redirect('/')
  const invitationId = String(formData.get('invitation_id') ?? '')
  const propertyId = String(formData.get('property_id') ?? '')
  if (!UUID.test(invitationId)) redirect('/properties')
  try {
    await callPropertyApi(session, `/v1/participant-invitations/${invitationId}/reject`, {
      method: 'POST',
      body: { invitation_token: String(formData.get('invitation_token') ?? '') },
    })
  } catch (error) {
    bounce(UUID.test(propertyId) ? `/properties/${propertyId}?tab=collaboration` : '/properties', error)
  }
  if (UUID.test(propertyId)) refreshProperty(propertyId)
  else redirect('/properties')
}

export async function openEvidenceRequest(propertyId: string, formData: FormData) {
  if (!UUID.test(propertyId)) redirect('/properties')
  const session = await readSession()
  if (!session) redirect('/')
  const dueRaw = String(formData.get('due_at') ?? '').trim()
  const body: Record<string, string> = {
    diligence_request_id: String(formData.get('diligence_request_id') ?? ''),
    category: String(formData.get('category') ?? 'other'),
    description: String(formData.get('description') ?? ''),
    responsible_subject: String(formData.get('responsible_subject') ?? ''),
  }
  if (dueRaw) body.due_at = dueRaw
  try {
    await callPropertyApi(session, `/v1/properties/${propertyId}/evidence-requests`, {
      method: 'POST',
      body,
    })
  } catch (error) {
    bounce(`/properties/${propertyId}?tab=collaboration`, error)
  }
  refreshProperty(propertyId)
}

export async function submitEvidenceRequest(propertyId: string, requestId: string, formData: FormData) {
  if (!UUID.test(propertyId) || !UUID.test(requestId)) redirect('/properties')
  const session = await readSession()
  if (!session) redirect('/')
  const documentId = String(formData.get('document_id') ?? '').trim()
  const claimId = String(formData.get('claim_id') ?? '').trim()
  const note = String(formData.get('note') ?? '').trim()
  const body: Record<string, string> = {}
  if (documentId) body.document_id = documentId
  if (claimId) body.claim_id = claimId
  if (note) body.note = note
  try {
    await callPropertyApi(session, `/v1/properties/${propertyId}/evidence-requests/${requestId}/submit`, {
      method: 'POST',
      body,
    })
  } catch (error) {
    bounce(`/properties/${propertyId}?tab=collaboration`, error)
  }
  refreshProperty(propertyId)
}

export async function reviewEvidenceRequest(propertyId: string, requestId: string, formData: FormData) {
  if (!UUID.test(propertyId) || !UUID.test(requestId)) redirect('/properties')
  const session = await readSession()
  if (!session) redirect('/')
  try {
    await callPropertyApi(session, `/v1/properties/${propertyId}/evidence-requests/${requestId}/reviews`, {
      method: 'POST',
      body: {
        findings: String(formData.get('findings') ?? ''),
        review_status: String(formData.get('review_status') ?? 'noted'),
      },
    })
  } catch (error) {
    bounce(`/properties/${propertyId}?tab=collaboration`, error)
  }
  refreshProperty(propertyId)
}

export async function closeEvidenceRequest(propertyId: string, requestId: string) {
  if (!UUID.test(propertyId) || !UUID.test(requestId)) redirect('/properties')
  const session = await readSession()
  if (!session) redirect('/')
  try {
    await callPropertyApi(session, `/v1/properties/${propertyId}/evidence-requests/${requestId}/close`, {
      method: 'POST',
    })
  } catch (error) {
    bounce(`/properties/${propertyId}?tab=collaboration`, error)
  }
  refreshProperty(propertyId)
}

export async function cancelEvidenceRequest(propertyId: string, requestId: string) {
  if (!UUID.test(propertyId) || !UUID.test(requestId)) redirect('/properties')
  const session = await readSession()
  if (!session) redirect('/')
  try {
    await callPropertyApi(session, `/v1/properties/${propertyId}/evidence-requests/${requestId}/cancel`, {
      method: 'POST',
    })
  } catch (error) {
    bounce(`/properties/${propertyId}?tab=collaboration`, error)
  }
  refreshProperty(propertyId)
}

function refreshAcademy() {
  revalidatePath('/academy')
}

export async function completeAcademyLesson(trackId: string, lessonId: string) {
  const session = await readSession()
  if (!session) redirect('/')
  if (!trackId || !lessonId || trackId.includes('/') || lessonId.includes('/')) redirect('/academy')
  try {
    await callPropertyApi(session, `/v1/academy/tracks/${trackId}/lessons/${lessonId}/complete`, {
      method: 'POST',
    })
  } catch (error) {
    bounce('/academy', error)
  }
  refreshAcademy()
  redirect('/academy?completed=' + encodeURIComponent(lessonId))
}

export async function submitAcademyExercise(trackId: string, formData: FormData) {
  const session = await readSession()
  if (!session) redirect('/')
  if (!trackId || trackId.includes('/')) redirect('/academy')
  let result: { passed?: boolean; feedback?: string }
  try {
    result = await callPropertyApi(session, `/v1/academy/tracks/${trackId}/exercise/attempts`, {
      method: 'POST',
      body: { response_text: String(formData.get('response_text') ?? '') },
    }) as { passed?: boolean; feedback?: string }
  } catch (error) {
    bounce('/academy', error)
  }
  refreshAcademy()
  const info = result.passed
    ? 'Exercise passed.'
    : (result.feedback ?? 'Exercise needs another attempt.')
  redirect(`/academy?info=${encodeURIComponent(info)}`)
}

export async function submitAcademyQuiz(trackId: string, formData: FormData) {
  const session = await readSession()
  if (!session) redirect('/')
  if (!trackId || trackId.includes('/')) redirect('/academy')
  const answers: Array<{ question_id: string; choice_id: string }> = []
  for (const [key, value] of formData.entries()) {
    if (!key.startsWith('answer_')) continue
    answers.push({ question_id: key.slice('answer_'.length), choice_id: String(value) })
  }
  let result: { passed?: boolean; score?: number; pass_mark?: number; quiz_attempts_remaining?: number }
  try {
    result = await callPropertyApi(session, `/v1/academy/tracks/${trackId}/quiz/attempts`, {
      method: 'POST',
      body: { answers },
    }) as { passed?: boolean; score?: number; pass_mark?: number; quiz_attempts_remaining?: number }
  } catch (error) {
    bounce('/academy', error)
  }
  refreshAcademy()
  const info = result.passed
    ? `Quiz passed with score ${result.score}/${result.pass_mark}.`
    : `Quiz score ${result.score}/${result.pass_mark}. Attempts remaining: ${result.quiz_attempts_remaining}.`
  redirect(`/academy?info=${encodeURIComponent(info)}`)
}

export async function issueAcademyCompletion(trackId: string) {
  const session = await readSession()
  if (!session) redirect('/')
  if (!trackId || trackId.includes('/')) redirect('/academy')
  try {
    await callPropertyApi(session, `/v1/academy/tracks/${trackId}/completion`, { method: 'POST' })
  } catch (error) {
    bounce('/academy', error)
  }
  refreshAcademy()
  redirect('/academy?info=' + encodeURIComponent('Non-accredited completion recorded.'))
}

export async function issueAcademyCertificate(trackId: string) {
  const session = await readSession()
  if (!session) redirect('/')
  if (!/^[a-z0-9-]{1,64}$/.test(trackId)) redirect('/academy')
  try {
    await callPropertyApi(session, academyCertificatesQuery(trackId), { method: 'POST' })
  } catch (error) {
    bounce('/academy', error)
  }
  refreshAcademy()
  redirect('/academy?info=' + encodeURIComponent('Course-completion certificate issued.'))
}

export async function askAdvisor(formData: FormData) {
  const session = await readSession()
  if (!session) redirect('/')
  const body = {
    question: String(formData.get('question') ?? ''),
    jurisdiction: String(formData.get('jurisdiction') ?? ''),
    geography: String(formData.get('geography') ?? 'bengaluru_urban'),
    property_type: String(formData.get('property_type') ?? 'apartment'),
    locale: String(formData.get('locale') ?? 'en-IN'),
  }
  try {
    await callPropertyApi(session, '/v1/advisor/ask', { method: 'POST', body })
  } catch (error) {
    bounce('/advisor', error)
  }
  redirect('/advisor?asked=1')
}

export async function seedAcademyTracks() {
  const session = await readSession()
  if (!session) redirect('/')
  const result = await callPropertyApi(session, '/v1/academy/editorial/seed', { method: 'POST' }) as {
    seeded: boolean
    track_count: number
    lesson_count: number
    exercise_count: number
  }
  revalidatePath('/academy/editorial')
  return result
}

export async function withdrawAcademyTrack(trackId: string, reason: string) {
  if (!UUID.test(trackId)) redirect('/academy/editorial')
  const session = await readSession()
  if (!session) redirect('/')
  const trimmed = reason.trim()
  if (!trimmed || trimmed.length > 500) {
    throw new ApiError(422, 'Invalid request')
  }
  await callPropertyApi(session, `/v1/academy/editorial/tracks/${trackId}/withdraw`, {
    method: 'POST',
    body: { reason: trimmed },
  })
  revalidatePath('/academy/editorial')
  revalidatePath(`/academy/editorial/${trackId}`)
}
