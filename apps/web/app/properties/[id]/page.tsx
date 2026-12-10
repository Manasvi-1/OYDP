import { PassportShareForm } from './passport-share-form'
import Link from 'next/link'
import { DocumentScanForm } from './document-scan-form'
import { notFound, redirect } from 'next/navigation'
import {
  acceptParticipantInvitation,
  addDiligenceNote,
  cancelEvidenceRequest,
  closeEvidenceRequest,
  createParticipantInvitation,
  attributeDocument,
  cancelOwnershipAction,
  closeDiligenceRequest,
  completeOwnershipAction,
  correctProperty,
  decidePropertyCorrection,
  createPassportVersion,
  decidePassportLifecycle,
  openPassportLifecycle,
  revokePassportShare,
  requestPropertyCorrection,
  grantExportConsent,
  openDiligenceRequest,
  openEvidenceRequest,
  openOwnershipAction,
  openTransactionCase,
  recordClaim,
  recordIdentifier,
  recordReview,
  registerSource,
  revokeExportConsent,
  revokeReadAccess,
  rejectParticipantInvitation,
  reviewEvidenceRequest,
  revokeParticipantInvitation,
  revokeWriteAccess,
  submitEvidenceRequest,
  uploadDocument,
  withdrawSource,
} from '../../actions'
import {
  DISPOSITION_SUCCESS_NOTICE,
  dispositionOutcomeTone,
  dispositionsForSignal,
  signalHasRecordedDisposition,
  signalKindLabel,
  sortDispositionHistory,
  withdrawnCitationEdges,
} from '../../../lib/disposition.mjs'
import { ApiError, callPropertyApi } from '../../../lib/api'
import {
  auditQuery,
  claimsQuery,
  correctionsQuery,
  correctionRequestsQuery,
  documentsQuery,
  evidenceConflictDispositionsQuery,
  evidenceConflictsQuery,
  evidenceGraphQuery,
  identifiersQuery,
  evidenceRequestsQuery,
  invitationsQuery,
  myInvitationsQuery,
  notesQuery,
  ownershipActionsQuery,
  passportLifecycleQuery,
  passportNotificationsQuery,
  passportSharesQuery,
  passportTimelineQuery,
  passportVersionsQuery,
  requestsQuery,
  reviewsQuery,
  transactionCasesQuery,
  sourcesQuery,
  UUID,
} from '../../../lib/contract.mjs'
import { readSession } from '../../../lib/session'
import { bounded, formatWhen } from '../../components/format'
import { RefreshForm } from '../../components/refresh-form'
import { documentStatusLabel, StatusPill } from '../../components/status-pill'
import { AccessForm } from './access-form'
import { DispositionForm } from './disposition-form'
import { normalizeTab, PropertyTabs } from './tabs'
import { WriterForm } from './writer-form'

export const dynamic = 'force-dynamic'

interface PropertyRecord {
  id: string
  label: string
  jurisdiction: string
  created_at: string
  created_by: string
}

interface PageResult<T> {
  items: T[]
  next_cursor: string | null
}

type LoadedPage<T> = { value: T | null; error: string }

interface ClaimItem {
  id: string
  statement: string
  created_by: string
  recorded_at: string
  verification_status: string
  kind: string
  source_id?: string | null
}

interface CorrectionItem {
  id: string
  previous_label: string
  label: string
  previous_jurisdiction: string
  jurisdiction: string
  actor_subject: string
  recorded_at: string
}

interface CorrectionRequestItem {
  id: string
  requested_label: string
  requested_jurisdiction: string
  request_reason: string
  status: string
  requested_by: string
  requested_at: string
  decided_by: string | null
  decided_at: string | null
  decision_reason: string | null
  applied_correction_id: string | null
  notice?: string
}

interface IdentifierItem {
  id: string
  scheme: string
  identifier_value: string
  jurisdiction_tag: string
  version: number
  status: string
  recorded_by: string
  recorded_at: string
}

interface ReviewItem {
  id: string
  statement: string
  disposition: string
  title_effect: string
  recorded_at: string
  source_id?: string | null
  claim_id?: string | null
  document_id?: string | null
  identifier_id?: string | null
}

interface SourceItem {
  id: string
  name: string
  origin: string
  jurisdiction: string
  rights_status: string
  withdrawn_at: string | null
}

interface DocumentItem {
  id: string
  media_type: string
  byte_size: number
  scan_state: string
  created_at: string
  claim_id?: string | null
  source_id?: string | null
  identifier_id?: string | null
}

interface AuditItem {
  event_type: string
  actor_subject: string
  recorded_at: string
  delivered_at: string
}

interface RequestItem {
  id: string
  title: string
  body: string
  status: string
  created_by: string
  created_at: string
  closed_at: string | null
}

interface EvidenceGraphEdge {
  from_kind: string
  from_id: string
  to_kind: string
  to_id: string
  relation: string
}

interface InvitationItem {
  id: string
  property_id: string
  invitee_subject: string
  invited_by: string
  permission_scope: string
  participant_role: string
  status: string
  expires_at: string
  created_at: string
  responded_at: string | null
  revoked_at: string | null
  invitation_token?: string | null
  notice?: string
}

interface EvidenceRequestItem {
  id: string
  diligence_request_id: string
  category: string
  description: string
  responsible_subject: string
  due_at: string | null
  status: string
  created_by: string
  created_at: string
  submitted_at: string | null
  reviewed_at: string | null
  closed_at: string | null
  cancelled_at: string | null
  legal_verification_claimed: boolean
  notice: string
}

interface PassportVersionItem {
  id: string
  version_number: number
  created_by: string
  created_at: string
  property_label: string
  property_jurisdiction: string
  claim_ids: string[]
  identifier_ids: string[]
  review_ids: string[]
  document_ids: string[]
  source_ids: string[]
  legal_ownership_asserted: boolean
  title_verified: boolean
  notice: string
}

interface TransactionCaseItem {
  id: string
  title: string
  summary: string
  status: string
  diligence_request_id: string | null
  created_by: string
  created_at: string
  legal_binding: boolean
  title_verified: boolean
  notice: string
  actor_visibility: string | null
}


interface PassportTimelineItem {
  occurred_at: string
  event_type: string
  summary: string
  passport_version_number: number | null
  parent_version_number: number | null
  document_id: string | null
  document_scan_state: string | null
  document_sha256: string | null
  provenance: string
}

interface PassportShareItem {
  id: string
  recipient_subject: string
  purpose: string
  selected_fields: string[]
  status: string
  valid_until: string
  created_at: string
  retrieval_token?: string | null
  notice: string
}

interface PassportLifecycleItem {
  id: string
  request_kind: string
  status: string
  reason: string
  created_at: string
  hold_until: string | null
  backup_policy: string
  ciphertext_cleared: number | null
  indices_retained: boolean
  notice: string
}

interface PassportNotificationItem {
  id: string
  event_kind: string
  body: string
  created_at: string
  read_at: string | null
}

interface OwnershipActionItem {
  id: string
  title: string
  body: string
  status: string
  visible_status: string
  assignee_subject: string | null
  due_at: string | null
  due_timezone: string | null
  source_kind: string
  created_by: string
  created_at: string
  completion_note: string | null
  ownership_changed: boolean
  legal_effect: string
  notice: string
}

interface EvidenceGraphPayload {
  property_id: string
  title_verified: boolean
  notice: string
  edges: EvidenceGraphEdge[]
}

interface IdentifierConflictItem {
  id: string
  scheme: string
  identifier_value: string
  version: number
  status: string
  recorded_at: string
}

interface DispositionAnnotation {
  id: string
  signal_kind: string
  signal_id: string
  outcome: string
  recorded_at: string
}

interface DispositionRecord extends DispositionAnnotation {
  reason: string
  recorded_by: string
  title_effect?: string
  verification_unchanged?: boolean
  notice?: string
}

interface EvidenceConflictsPayload {
  property_id: string
  title_verified: boolean
  notice: string
  unresolved: boolean
  open_unverified_claim_count: number
  open_unverified_claim_ids: string[]
  multiple_open_unverified_claims: boolean
  identifier_conflicts: IdentifierConflictItem[]
  claims_citing_withdrawn_sources: string[]
  documents_citing_withdrawn_sources: string[]
  reviews_citing_withdrawn_sources: string[]
  dispositions?: DispositionAnnotation[]
}

export default async function PropertyPage({ params, searchParams }: {
  params: Promise<{ id: string }>
  searchParams: Promise<{ error?: string; notice?: string; cursor?: string; tab?: string; invite_token?: string }>
}) {
  const session = await readSession()
  if (!session) redirect('/')
  const { id } = await params
  if (!UUID.test(id)) notFound()
  const query = await searchParams
  const tab = normalizeTab(query.tab)
  let property: PropertyRecord
  try {
    property = await callPropertyApi(session, `/v1/properties/${id}`) as PropertyRecord
  } catch (error) {
    if (error instanceof ApiError && error.status === 404) notFound()
    const message = error instanceof Error ? error.message : 'Property service unavailable'
    redirect(`/properties?error=${encodeURIComponent(message.slice(0, 300))}`)
  }

  const claims = await loadPage<PageResult<ClaimItem>>(session, claimsQuery(id, query.cursor))
  const corrections = await loadPage<PageResult<CorrectionItem>>(session, correctionsQuery(id, undefined))
  const correctionRequests = tab === 'identity'
    ? await loadPage<PageResult<CorrectionRequestItem>>(session, correctionRequestsQuery(id, undefined))
    : { value: null, error: '' }
  const identifiers = await loadPage<PageResult<IdentifierItem>>(session, identifiersQuery(id, undefined))
  const reviews = await loadPage<PageResult<ReviewItem>>(session, reviewsQuery(id, undefined))
  const sources = await loadPage<PageResult<SourceItem>>(session, sourcesQuery(undefined))
  const documents = await loadPage<PageResult<DocumentItem>>(session, documentsQuery(id, undefined))
  const audit = await loadPage<PageResult<AuditItem>>(session, auditQuery(id, undefined))
  const requests = await loadPage<PageResult<RequestItem>>(session, requestsQuery(id, undefined))
  const passportVersions = tab === 'passport'
    ? await loadPage<PageResult<PassportVersionItem>>(session, passportVersionsQuery(id, undefined))
    : { value: null, error: '' }
  const passportTimeline = tab === 'passport'
    ? await loadPage<PageResult<PassportTimelineItem>>(session, passportTimelineQuery(id))
    : { value: null, error: '' }
  const passportShares = tab === 'passport'
    ? await loadPage<PageResult<PassportShareItem>>(session, passportSharesQuery(id, undefined))
    : { value: null, error: '' }
  const passportLifecycle = tab === 'passport'
    ? await loadPage<PageResult<PassportLifecycleItem>>(session, passportLifecycleQuery(id, undefined))
    : { value: null, error: '' }
  const passportNotifications = tab === 'passport'
    ? await loadPage<PageResult<PassportNotificationItem>>(session, passportNotificationsQuery(undefined))
    : { value: null, error: '' }
  const ownershipActions = tab === 'tasks'
    ? await loadPage<PageResult<OwnershipActionItem>>(session, ownershipActionsQuery(id, undefined))
    : { value: null, error: '' }
  const invitations = tab === 'collaboration'
    ? await loadPage<PageResult<InvitationItem>>(session, invitationsQuery(id, undefined))
    : { value: null, error: '' }
  const myInvitations = tab === 'collaboration'
    ? await loadPage<PageResult<InvitationItem>>(session, myInvitationsQuery(undefined))
    : { value: null, error: '' }
  const evidenceRequests = tab === 'collaboration'
    ? await loadPage<PageResult<EvidenceRequestItem>>(session, evidenceRequestsQuery(id, undefined))
    : { value: null, error: '' }
  const transactionCases = tab === 'transaction'
    ? await loadPage<PageResult<TransactionCaseItem>>(session, transactionCasesQuery(id, undefined))
    : { value: null, error: '' }
  const evidenceGraph = tab === 'graph'
    ? await loadPage<EvidenceGraphPayload>(session, evidenceGraphQuery(id))
    : { value: null, error: '' }
  const evidenceConflicts = tab === 'graph'
    ? await loadPage<EvidenceConflictsPayload>(session, evidenceConflictsQuery(id))
    : { value: null, error: '' }
  const dispositionHistory = tab === 'graph'
    ? await loadPage<PageResult<DispositionRecord>>(session, evidenceConflictDispositionsQuery(id, undefined))
    : { value: null, error: '' }

  const notice = {
    'read-access-updated': 'Read access was updated.',
    'read-access-revoked': 'Read access revocation was submitted.',
    'property-corrected': 'The correction was submitted. The previous label stays in the correction history.',
    'correction-requested': 'Correction request submitted. Only the property creator can approve or reject it.',
    'correction-approved': 'Correction request approved. Prior values remain in correction history.',
    'correction-rejected': 'Correction request rejected. The current label and jurisdiction stay unchanged.',
    'write-access-updated': 'Write delegation was updated.',
    'write-access-revoked': 'Write delegation revocation was submitted.',
    'claim-recorded': 'The claim was recorded as unverified. It is not ownership evidence.',
    'identifier-recorded': 'The identifier was submitted. A repeated value does not create a new version.',
    'review-recorded': 'The review was recorded. A review is not title.',
    'source-registered': 'The source was registered. Its rights status stays unknown.',
    'source-withdrawn': 'The source withdrawal was submitted.',
    'consent-recorded': 'Export consent was recorded for this property.',
    'consent-revoked': 'Export consent revocation was submitted.',
    'document-quarantined': 'The file was quarantined. Download stays blocked until a configured scanner marks it clean.',
    'document-attributed': 'Document attribution was updated. Attribution does not change scan state or title.',
    'diligence-opened': 'Diligence request opened. This is not an offer, payment, or legal agreement.',
    'diligence-noted': 'Diligence note recorded for authorized readers.',
    'diligence-closed': 'Diligence request closed. Closed means workspace status only.',
    'conflict-disposition-recorded': DISPOSITION_SUCCESS_NOTICE,
    'passport-version-recorded': 'Passport version recorded. This is an OYDP-held evidence snapshot, not a title certificate or legal ownership assertion.',
    'passport-share-created': 'Selective passport share created with a signed OYDP-held evidence manifest. Retrieval token is shown once in the API response.',
    'passport-share-revoked': 'Passport share revoked. Fresh retrieval is blocked; prior exports are not re-issued.',
    'passport-lifecycle-recorded': 'Passport lifecycle request recorded. Holds block eligible erasure until released.',
    'passport-lifecycle-decided': 'Passport lifecycle decision recorded. Erasure follows policy and retains audit indices.',
    'ownership-action-opened': 'Ownership action task opened. Workspace tracking only; ownership is unchanged.',
    'ownership-action-completed': 'Ownership action task completed. Completion does not change legal ownership.',
    'ownership-action-cancelled': 'Ownership action task cancelled. Cancellation does not change legal ownership.',
    'transaction-case-opened': 'Transaction case opened. Workspace container only; not a binding contract or payment.',
    'invitation-created': query.invite_token
      ? `Participant invitation created. One-time token (copy now; not stored in plaintext): ${bounded(query.invite_token)}`
      : 'Participant invitation created. Copy the one-time token from the API response; it is not stored in plaintext.',
    'invitation-revoked': 'Participant invitation revoked. Revoked tokens cannot be accepted.',
    'invitation-accepted': 'Invitation accepted. Scoped workspace access was granted via existing grant tables.',
    'invitation-rejected': 'Invitation rejected. No property access was granted.',
    'evidence-request-opened': 'Evidence request opened. Submission or review is not legal verification.',
    'evidence-request-submitted': 'Evidence submitted against the request. Not legally verified.',
    'evidence-request-reviewed': 'Workspace evidence-request review recorded. Not legal certification.',
    'evidence-request-closed': 'Evidence request closed. Closed means workspace status only.',
    'evidence-request-cancelled': 'Evidence request cancelled. Cancellation is not a legal conclusion.',
  }[query.notice ?? ''] ?? ''

  return (
    <section>
      <p><Link href="/properties">All readable properties</Link></p>
      <div className="page-header">
        <div>
          <h1>{property.label}</h1>
          <div className="meta">
            <span>{property.jurisdiction}</span>
            <span>Created {formatWhen(property.created_at)}</span>
            <span className="mono">{property.created_by}</span>
            <StatusPill label="Unverified record" tone="warn" />
          </div>
          <p className="lede lede-follow">
            User-entered identifiers and claims are not official government verification.
          </p>
        </div>
      </div>
      {bounded(query.error) ? <p className="banner" role="alert">{bounded(query.error)}</p> : null}
      {notice ? <p className="notice" role="status">{notice}</p> : null}
      <p><Link className="secondary" href={`/properties/${id}/spatial`}>Open SpatialLedger</Link></p>
      <PropertyTabs propertyId={id} active={tab} />
      {tab === 'overview' ? (
        <OverviewTab
          property={property}
          claimsCount={claims.value?.items.length ?? 0}
          documentsCount={documents.value?.items.length ?? 0}
          openRequests={(requests.value?.items ?? []).filter((item) => item.status === 'open').length}
        />
      ) : null}
      {tab === 'identity' ? (
        <IdentityTab
          propertyId={id}
          property={property}
          corrections={corrections}
          correctionRequests={correctionRequests}
        />
      ) : null}
      {tab === 'identifiers' ? <IdentifiersTab propertyId={id} identifiers={identifiers} /> : null}
      {tab === 'claims' ? (
        <ClaimsTab
          propertyId={id}
          claims={claims}
          reviews={reviews}
          sources={sources}
          documents={documents}
          identifiers={identifiers}
        />
      ) : null}
      {tab === 'graph' ? (
        <GraphTab
          propertyId={id}
          graph={evidenceGraph}
          conflicts={evidenceConflicts}
          dispositionHistory={dispositionHistory}
        />
      ) : null}
      {tab === 'documents' ? (
        <DocumentsTab
          propertyId={id}
          documents={documents}
          claims={claims}
          sources={sources}
          identifiers={identifiers}
        />
      ) : null}
      {tab === 'access' ? <AccessTab propertyId={id} /> : null}
      {tab === 'diligence' ? <DiligenceTab propertyId={id} session={session} requests={requests} /> : null}
      {tab === 'transaction' ? (
        <TransactionTab propertyId={id} cases={transactionCases} />
      ) : null}
      {tab === 'collaboration' ? (
        <CollaborationTab
          propertyId={id}
          invitations={invitations}
          myInvitations={myInvitations}
          evidenceRequests={evidenceRequests}
          diligenceRequests={requests}
          claims={claims}
        />
      ) : null}
      {tab === 'passport' ? (
        <PassportTab
          propertyId={id}
          versions={passportVersions}
          timeline={passportTimeline}
          shares={passportShares}
          lifecycle={passportLifecycle}
          notifications={passportNotifications}
        />
      ) : null}
      {tab === 'tasks' ? <OwnershipTasksTab propertyId={id} actions={ownershipActions} /> : null}
      {tab === 'audit' ? <AuditTab audit={audit} /> : null}
    </section>
  )
}

function OverviewTab({ property, claimsCount, documentsCount, openRequests }: {
  property: PropertyRecord
  claimsCount: number
  documentsCount: number
  openRequests: number
}) {
  return (
    <div className="metric-grid">
      <article className="metric-card">
        <div className="metric-label">Jurisdiction</div>
        <div className="metric-value metric-value-detail">{property.jurisdiction}</div>
        <div className="metric-note">User-entered. Not a cadastral confirmation.</div>
      </article>
      <article className="metric-card">
        <div className="metric-label">Claims on this page</div>
        <div className="metric-value">{claimsCount}</div>
        <div className="metric-note">Unverified user statements only.</div>
      </article>
      <article className="metric-card">
        <div className="metric-label">Documents on this page</div>
        <div className="metric-value">{documentsCount}</div>
        <div className="metric-note">Encrypted quarantine until a real scanner passes.</div>
      </article>
      <article className="metric-card">
        <div className="metric-label">Open diligence</div>
        <div className="metric-value">{openRequests}</div>
        <div className="metric-note">Workspace requests, not legal transactions.</div>
      </article>
    </div>
  )
}

function IdentityTab({ propertyId, property, corrections, correctionRequests }: {
  propertyId: string
  property: PropertyRecord
  corrections: LoadedPage<PageResult<CorrectionItem>>
  correctionRequests: LoadedPage<PageResult<CorrectionRequestItem>>
}) {
  const openRequests = (correctionRequests.value?.items ?? []).filter((item) => item.status === 'requested')
  return (
    <div className="workspace">
      <div className="stack">
        <article className="panel">
          <h2>Identity summary</h2>
          <p className="muted">Private candidate metadata. Corrections keep prior values in history.</p>
          <div className="meta">
            <span>Label: {property.label}</span>
            <span>Jurisdiction: {property.jurisdiction}</span>
            <span>Created {formatWhen(property.created_at)}</span>
          </div>
        </article>
        <article className="panel stack">
          <h2>Correction requests</h2>
          <p className="muted">
            Delegates can request changes. Only the property creator approves or rejects. Not title verification.
          </p>
          {correctionRequests.error ? <p className="banner">{correctionRequests.error}</p> : null}
          <div className="grid">
            {(correctionRequests.value?.items ?? []).length ? (
              correctionRequests.value!.items.map((request) => (
                <article key={request.id} className="card stack">
                  <p>
                    {request.requested_label} · {request.requested_jurisdiction}
                  </p>
                  <p className="muted">{request.request_reason}</p>
                  <div className="meta">
                    <StatusPill label={request.status} />
                    <span>{request.requested_by}</span>
                    <span>{formatWhen(request.requested_at)}</span>
                  </div>
                  {request.status !== 'requested' && request.decision_reason ? (
                    <p className="muted">
                      Decision: {request.decision_reason}
                      {request.decided_by ? ` · ${request.decided_by}` : ''}
                    </p>
                  ) : null}
                  {request.status === 'requested' ? (
                    <form className="stack" action={decidePropertyCorrection.bind(null, propertyId, request.id)}>
                      <label>
                        Decision reason
                        <textarea name="reason" required maxLength={500} rows={2} />
                      </label>
                      <div className="form-actions">
                        <button className="primary" type="submit" name="outcome" value="approve">
                          Approve request
                        </button>
                        <button type="submit" name="outcome" value="reject">
                          Reject request
                        </button>
                      </div>
                      <p className="muted">Only the property creator can decide. Others receive a not-found denial.</p>
                    </form>
                  ) : null}
                </article>
              ))
            ) : (
              <p className="muted">No correction requests on this page.</p>
            )}
          </div>
        </article>
        {corrections.value?.items?.length ? (
          <article className="panel">
            <h2>Correction history</h2>
            <div className="grid">
              {corrections.value.items.map((correction) => (
                <article key={correction.id} className="card">
                  <p>{correction.previous_label} to {correction.label}</p>
                  <div className="meta">
                    <span>{correction.previous_jurisdiction} to {correction.jurisdiction}</span>
                    <span>{correction.actor_subject}</span>
                    <span>{formatWhen(correction.recorded_at)}</span>
                  </div>
                </article>
              ))}
            </div>
          </article>
        ) : null}
      </div>
      <div className="stack">
        <form className="panel stack" action={requestPropertyCorrection.bind(null, propertyId)}>
          <h2>Request correction</h2>
          <p className="muted">
            Editors request creator approval. Only one open request is allowed per property.
          </p>
          <label>
            Requested label
            <input name="label" required maxLength={200} defaultValue={property.label} autoComplete="off" />
          </label>
          <label>
            Requested jurisdiction
            <input name="jurisdiction" required maxLength={100} defaultValue={property.jurisdiction} autoComplete="off" />
          </label>
          <label>
            Reason
            <textarea name="reason" required maxLength={500} rows={3} />
          </label>
          <button className="primary" type="submit" disabled={openRequests.length > 0}>
            Submit correction request
          </button>
          {openRequests.length > 0 ? (
            <p className="muted">Resolve the open request before submitting another.</p>
          ) : null}
        </form>
        <form className="panel stack" action={correctProperty.bind(null, propertyId)}>
          <h2>Correct this record</h2>
          <p className="muted">Only the owner, or an editor the owner delegated, can change the label and jurisdiction.</p>
          <label>
            Label
            <input name="label" required maxLength={200} defaultValue={property.label} autoComplete="off" />
          </label>
          <label>
            Jurisdiction
            <input name="jurisdiction" required maxLength={100} defaultValue={property.jurisdiction} autoComplete="off" />
          </label>
          <button className="primary" type="submit">Save correction</button>
        </form>
      </div>
    </div>
  )
}

function IdentifiersTab({ propertyId, identifiers }: { propertyId: string; identifiers: LoadedPage<PageResult<IdentifierItem>> }) {
  return (
    <div className="workspace">
      <section className="panel stack">
        <h2>Recorded identifiers</h2>
        <p className="muted">Identifiers are user-entered. They are not official government verification.</p>
        {identifiers.error ? <p className="banner">{identifiers.error}</p> : null}
        <div className="grid">
          {identifiers.value?.items?.length ? identifiers.value.items.map((item) => (
            <article key={item.id} className="card">
              <p>{item.scheme}: {item.identifier_value}</p>
              <div className="meta">
                <StatusPill label={item.status} />
                <span>tag {item.jurisdiction_tag}</span>
                <span>v{item.version}</span>
                <span>{item.recorded_by}</span>
                <span>{formatWhen(item.recorded_at)}</span>
              </div>
            </article>
          )) : <p className="muted">No identifiers on this page.</p>}
        </div>
      </section>
      <form className="panel stack" action={recordIdentifier.bind(null, propertyId)}>
        <h2>Property identifier</h2>
        <label>
          Scheme
          <select name="scheme" required defaultValue="survey">
            <option value="internal">Internal</option>
            <option value="survey">Survey</option>
            <option value="municipal">Municipal</option>
            <option value="khata">Khata</option>
          </select>
        </label>
        <label>
          Identifier
          <input name="identifierValue" required maxLength={120} autoComplete="off" />
        </label>
        <label>
          When the current value changes
          <select name="resolution" defaultValue="">
            <option value="">No change yet</option>
            <option value="supersede">Supersede the current value</option>
            <option value="conflict">Record a conflict and keep the current value</option>
          </select>
        </label>
        <button className="primary" type="submit">Save identifier</button>
      </form>
    </div>
  )
}

function ClaimsTab({ propertyId, claims, reviews, sources, documents, identifiers }: {
  propertyId: string
  claims: LoadedPage<PageResult<ClaimItem>>
  reviews: LoadedPage<PageResult<ReviewItem>>
  sources: LoadedPage<PageResult<SourceItem>>
  documents: LoadedPage<PageResult<DocumentItem>>
  identifiers: LoadedPage<PageResult<IdentifierItem>>
}) {
  const liveSources = (sources.value?.items ?? []).filter((source) => !source.withdrawn_at)
  const currentIdentifiers = (identifiers.value?.items ?? []).filter((item) => item.status === 'current')
  return (
    <div className="workspace">
      <div className="stack">
        <article className="panel stack" aria-labelledby="claims-heading">
          <h2 id="claims-heading">User-submitted claims</h2>
          <p className="muted">Statements stay user claims with unverified status. They are not official observations or ownership evidence.</p>
          {claims.error ? <p className="banner">{claims.error}</p> : null}
          <div className="grid">
            {claims.value?.items?.length ? claims.value.items.map((claim) => (
              <article key={claim.id} className="card">
                <p className="claim">{claim.statement}</p>
                <div className="meta">
                  <StatusPill label={claim.verification_status} />
                  <span>{claim.kind}</span>
                  <span>{formatWhen(claim.recorded_at)}</span>
                </div>
                {claim.source_id ? <p className="muted mono">Cites source {claim.source_id}</p> : <p className="muted">No source citation.</p>}
              </article>
            )) : <p className="muted">No claims on this page.</p>}
          </div>
          {claims.value?.next_cursor ? (
            <p><Link href={`/properties/${propertyId}?tab=claims&cursor=${encodeURIComponent(claims.value.next_cursor)}`}>Older claims</Link></p>
          ) : null}
        </article>
        <article className="panel stack">
          <h2>Professional reviews</h2>
          <p className="muted">A review is recorded or abstained. It is not title, and it does not verify a claim.</p>
          {reviews.error ? <p className="banner">{reviews.error}</p> : null}
          <div className="grid">
            {reviews.value?.items?.length ? reviews.value.items.map((item) => (
              <article key={item.id} className="card">
                <p className="claim">{item.statement}</p>
                <div className="meta">
                  <StatusPill label={item.disposition} />
                  <span>Title effect: {item.title_effect}</span>
                  <span>{formatWhen(item.recorded_at)}</span>
                </div>
                <div className="meta">
                  {item.source_id ? <span className="mono">source {shortId(item.source_id)}</span> : null}
                  {item.claim_id ? <span className="mono">claim {shortId(item.claim_id)}</span> : null}
                  {item.document_id ? <span className="mono">document {shortId(item.document_id)}</span> : null}
                  {item.identifier_id ? <span className="mono">identifier {shortId(item.identifier_id)}</span> : null}
                  {!item.source_id && !item.claim_id && !item.document_id && !item.identifier_id ? (
                    <span className="muted">No citations</span>
                  ) : null}
                </div>
              </article>
            )) : <p className="muted">No reviews on this page.</p>}
          </div>
        </article>
      </div>
      <aside className="stack">
        <RefreshForm
          className="panel stack"
          action={recordClaim.bind(null, propertyId)}
          next={`/properties/${propertyId}?tab=claims&notice=claim-recorded`}
        >
          <h2>Record a claim</h2>
          <label>
            Claim statement
            <textarea name="statement" required maxLength={10000} aria-label="Claim statement" />
          </label>
          <label>
            Optional live source citation
            <select name="sourceId" defaultValue="">
              <option value="">No source citation</option>
              {liveSources.map((source) => (
                <option key={source.id} value={source.id}>{source.name}</option>
              ))}
            </select>
          </label>
          <button className="primary" type="submit">Record unverified claim</button>
        </RefreshForm>
        <form className="panel stack" action={recordReview.bind(null, propertyId)}>
          <h2>Professional review</h2>
          <label>
            Disposition
            <select name="disposition" required defaultValue="recorded">
              <option value="recorded">Recorded</option>
              <option value="abstained">Abstained</option>
            </select>
          </label>
          <label>
            Statement
            <textarea name="statement" required maxLength={2000} />
          </label>
          <label>
            Optional source citation
            <select name="sourceId" defaultValue="">
              <option value="">No source citation</option>
              {liveSources.map((source) => (
                <option key={source.id} value={source.id}>{source.name}</option>
              ))}
            </select>
          </label>
          <label>
            Optional claim citation
            <select name="claimId" defaultValue="">
              <option value="">No claim citation</option>
              {(claims.value?.items ?? []).map((claim) => (
                <option key={claim.id} value={claim.id}>{claim.statement.slice(0, 80)}</option>
              ))}
            </select>
          </label>
          <label>
            Optional document citation
            <select name="documentId" defaultValue="">
              <option value="">No document citation</option>
              {(documents.value?.items ?? []).map((document) => (
                <option key={document.id} value={document.id}>{document.media_type} · {shortId(document.id)}</option>
              ))}
            </select>
          </label>
          <label>
            Optional current identifier citation
            <select name="identifierId" defaultValue="">
              <option value="">No identifier citation</option>
              {currentIdentifiers.map((item) => (
                <option key={item.id} value={item.id}>{item.scheme}: {item.identifier_value}</option>
              ))}
            </select>
          </label>
          <button className="primary" type="submit">Save review</button>
        </form>
        <section className="panel stack">
          <h2>Evidence sources</h2>
          <p className="muted">A source stays rights-unknown. Withdrawing it stops later reviews from citing it.</p>
          <form className="stack" action={registerSource.bind(null, propertyId)}>
            <label>
              Name
              <input name="name" required maxLength={200} autoComplete="off" />
            </label>
            <label>
              Origin
              <select name="origin" required defaultValue="user_supplied">
                <option value="user_supplied">User supplied</option>
                <option value="professional">Professional</option>
                <option value="published_notice">Published notice</option>
              </select>
            </label>
            <label>
              Jurisdiction
              <input name="jurisdiction" required maxLength={100} autoComplete="off" />
            </label>
            <button className="primary" type="submit">Register source</button>
          </form>
          {sources.error ? <p className="banner">{sources.error}</p> : null}
          <div className="grid">
            {sources.value?.items?.length ? sources.value.items.map((source) => (
              <article key={source.id} className="card">
                <p>{source.name}</p>
                <div className="meta">
                  <span>{source.origin}</span>
                  <span>{source.jurisdiction}</span>
                  <StatusPill label={source.rights_status} />
                </div>
                <p className="muted mono">{source.id}</p>
                {source.withdrawn_at ? <p className="muted">Withdrawn {formatWhen(source.withdrawn_at)}</p> : (
                  <form className="stack" action={withdrawSource.bind(null, propertyId)}>
                    <input type="hidden" name="sourceId" value={source.id} />
                    <label>
                      Withdrawal reason
                      <input name="reason" required maxLength={500} autoComplete="off" />
                    </label>
                    <button className="secondary" type="submit">Withdraw source</button>
                  </form>
                )}
              </article>
            )) : <p className="muted">No sources on this page.</p>}
          </div>
        </section>
      </aside>
    </div>
  )
}

function DocumentsTab({ propertyId, documents, claims, sources, identifiers }: {
  propertyId: string
  documents: LoadedPage<PageResult<DocumentItem>>
  claims: LoadedPage<PageResult<ClaimItem>>
  sources: LoadedPage<PageResult<SourceItem>>
  identifiers: LoadedPage<PageResult<IdentifierItem>>
}) {
  const liveSources = (sources.value?.items ?? []).filter((source) => !source.withdrawn_at)
  const currentIdentifiers = (identifiers.value?.items ?? []).filter((item) => item.status === 'current')
  return (
    <section className="panel stack" aria-label="Private documents">
      <h2>Private documents</h2>
      <p className="muted">
        Uploaded files are encrypted and quarantined. Authorized downloads become available after a passing scan.
      </p>
      {documents.error ? <p className="banner">{documents.error}</p> : null}
      <div className="grid">
        {documents.value?.items?.length ? documents.value.items.map((item) => {
          const status = documentStatusLabel(item.scan_state)
          return (
            <article key={item.id} className="card stack">
              <p>{item.media_type}</p>
              <div className="meta">
                <StatusPill label={status.label} tone={status.tone} />
                <span>{item.byte_size} bytes</span>
                <span>{formatWhen(item.created_at)}</span>
              </div>
              <div className="meta">
                {item.claim_id ? <span className="mono">claim {shortId(item.claim_id)}</span> : <span className="muted">No claim link</span>}
                {item.source_id ? <span className="mono">source {shortId(item.source_id)}</span> : <span className="muted">No source link</span>}
                {item.identifier_id ? <span className="mono">identifier {shortId(item.identifier_id)}</span> : <span className="muted">No identifier link</span>}
              </div>
              {item.scan_state === 'pass' ? (
                <p><a href={`/properties/${propertyId}/documents/${item.id}`}>Download authorized file</a></p>
              ) : (
                <p className="muted">No download. The API blocks content until scan_state is pass.</p>
              )}
              {item.scan_state === 'quarantined' ? (
                <DocumentScanForm propertyId={propertyId} documentId={item.id} />
              ) : null}
              <form className="stack" action={attributeDocument.bind(null, propertyId, item.id)}>
                <h3 className="section-title">Update attribution</h3>
                <p className="muted">Selected fields replace; leave a field blank to keep the current link.</p>
                <label>
                  Claim
                  <select name="claimId" defaultValue="">
                    <option value="">Keep current / no change</option>
                    {(claims.value?.items ?? []).map((claim) => (
                      <option key={claim.id} value={claim.id}>{claim.statement.slice(0, 80)}</option>
                    ))}
                  </select>
                </label>
                <label>
                  Live source
                  <select name="sourceId" defaultValue="">
                    <option value="">Keep current / no change</option>
                    {liveSources.map((source) => (
                      <option key={source.id} value={source.id}>{source.name}</option>
                    ))}
                  </select>
                </label>
                <label>
                  Current identifier
                  <select name="identifierId" defaultValue="">
                    <option value="">Keep current / no change</option>
                    {currentIdentifiers.map((identifier) => (
                      <option key={identifier.id} value={identifier.id}>{identifier.scheme}: {identifier.identifier_value}</option>
                    ))}
                  </select>
                </label>
                <button className="secondary" type="submit">Save attribution</button>
              </form>
            </article>
          )
        }) : <p className="muted">No documents on this page.</p>}
      </div>
      <RefreshForm
        className="stack"
        action={uploadDocument.bind(null, propertyId)}
        next={`/properties/${propertyId}?tab=documents&notice=document-quarantined`}
        encType="multipart/form-data"
      >
        <label>
          File
          <input name="document" type="file" required accept="application/pdf,image/png,image/jpeg" />
        </label>
        <button className="primary" type="submit">Upload document</button>
      </RefreshForm>
    </section>
  )
}

function AccessTab({ propertyId }: { propertyId: string }) {
  return (
    <div className="workspace">
      <section className="panel stack">
        <h2>Read access</h2>
        <p className="muted">Grants are read-only, expire, and can be revoked. The API allows at most 30 days.</p>
        <AccessForm propertyId={propertyId} />
      </section>
      <aside className="stack">
        <section className="panel">
          <h2>Delegated writer</h2>
          <p className="muted">The recipient must already be an editor in this tenant. A writer cannot share, delegate, consent, or export.</p>
          <WriterForm propertyId={propertyId} />
        </section>
        <form className="panel stack" action={revokeWriteAccess.bind(null, propertyId)}>
          <h2>Revoke write access</h2>
          <label>
            Editor subject
            <input name="recipient" required maxLength={255} autoComplete="off" spellCheck={false} />
          </label>
          <button className="secondary" type="submit">Revoke writer</button>
        </form>
        <form className="panel stack" action={revokeReadAccess.bind(null, propertyId)}>
          <h2>Revoke read access</h2>
          <label>
            Recipient subject
            <input name="recipient" required maxLength={255} autoComplete="off" spellCheck={false} />
          </label>
          <button className="secondary" type="submit">Revoke</button>
        </form>
        <section className="panel stack">
          <h2>Export consent</h2>
          <p className="muted">Only the property creator can allow a packet export. The packet is not a title certificate.</p>
          <form action={grantExportConsent.bind(null, propertyId)}>
            <button className="primary" type="submit">Allow packet export</button>
          </form>
          <form action={revokeExportConsent.bind(null, propertyId)}>
            <button className="secondary" type="submit">Revoke export consent</button>
          </form>
          <form method="post" action={`/properties/${propertyId}/export`}>
            <button className="secondary" type="submit">Download evidence packet</button>
          </form>
        </section>
      </aside>
    </div>
  )
}

async function DiligenceTab({ propertyId, session, requests }: {
  propertyId: string
  session: NonNullable<Awaited<ReturnType<typeof readSession>>>
  requests: LoadedPage<PageResult<RequestItem>>
}) {
  const notesByRequest = new Map<string, Array<{ id: string; body: string; created_by: string; created_at: string }>>()
  for (const request of requests.value?.items ?? []) {
    try {
      const notes = await callPropertyApi(session, notesQuery(propertyId, request.id)) as PageResult<{
        id: string
        body: string
        created_by: string
        created_at: string
      }>
      notesByRequest.set(request.id, notes.items)
    } catch {
      notesByRequest.set(request.id, [])
    }
  }
  return (
    <div className="workspace">
      <section className="panel stack" aria-label="Diligence">
        <h2>Diligence requests</h2>
        <p className="muted">
          Diligence notes are workspace commentary for people who can already read the property.
          They are not offers, payments, legal agreements, or notifications.
        </p>
        {requests.error ? <p className="banner">{requests.error}</p> : null}
        <div className="stack">
          {requests.value?.items?.length ? requests.value.items.map((request) => (
            <article key={request.id} className="card stack">
              <h2>{request.title}</h2>
              <p className="claim">{request.body}</p>
              <div className="meta">
                <StatusPill label={request.status} />
                <span>{request.created_by}</span>
                <span>{formatWhen(request.created_at)}</span>
                {request.closed_at ? <span>Closed {formatWhen(request.closed_at)}</span> : null}
              </div>
              <div className="stack">
                <h3 className="section-title">Notes</h3>
                {(notesByRequest.get(request.id) ?? []).length ? (notesByRequest.get(request.id) ?? []).map((note) => (
                  <article key={note.id} className="panel">
                    <p className="claim">{note.body}</p>
                    <div className="meta">
                      <span>{note.created_by}</span>
                      <span>{formatWhen(note.created_at)}</span>
                    </div>
                  </article>
                )) : <p className="muted">No notes yet.</p>}
              </div>
              {request.status === 'open' ? (
                <>
                  <RefreshForm
                    className="stack"
                    action={addDiligenceNote.bind(null, propertyId, request.id)}
                    next={`/properties/${propertyId}?tab=diligence&notice=diligence-noted`}
                  >
                    <label>
                      Request note
                      <textarea name="body" required maxLength={10000} aria-label="Request note" />
                    </label>
                    <button className="secondary" type="submit">Add note</button>
                  </RefreshForm>
                  <RefreshForm
                    action={closeDiligenceRequest.bind(null, propertyId, request.id)}
                    next={`/properties/${propertyId}?tab=diligence&notice=diligence-closed`}
                  >
                    <button className="secondary" type="submit">Close request</button>
                  </RefreshForm>
                </>
              ) : null}
            </article>
          )) : <p className="muted">No diligence requests on this property.</p>}
        </div>
      </section>
      <RefreshForm
        className="panel stack"
        action={openDiligenceRequest.bind(null, propertyId)}
        next={`/properties/${propertyId}?tab=diligence&notice=diligence-opened`}
      >
        <h2>Open request</h2>
        <p className="muted">Creator/editor with MFA can open a request. Readers can add notes while it stays open.</p>
        <label>
          Request title
          <input name="title" required maxLength={200} autoComplete="off" aria-label="Request title" />
        </label>
        <label>
          Request note
          <textarea name="body" required maxLength={10000} aria-label="Request note" />
        </label>
        <button className="primary" type="submit">Open request</button>
      </RefreshForm>
    </div>
  )
}

function shortId(value: string) {
  return value.length > 12 ? `${value.slice(0, 8)}…${value.slice(-4)}` : value
}

function SignalDispositions({
  propertyId,
  signalKind,
  signalId,
  dispositions,
  history,
  edges,
}: {
  propertyId: string
  signalKind: string
  signalId: string
  dispositions: DispositionAnnotation[]
  history: DispositionRecord[]
  edges: EvidenceGraphEdge[]
}) {
  const annotationMatched = dispositionsForSignal(dispositions, signalKind, signalId) as DispositionAnnotation[]
  const historyMatched = dispositionsForSignal(history, signalKind, signalId) as DispositionRecord[]
  const matched: Array<{
    id: string
    outcome: string
    recorded_at: string
    reason?: string
    recorded_by?: string
  }> = historyMatched.length
    ? historyMatched
    : annotationMatched.map((row) => ({
      id: row.id,
      outcome: row.outcome,
      recorded_at: row.recorded_at,
    }))
  const recorded = signalHasRecordedDisposition(matched)
  const citedSources = withdrawnCitationEdges(edges, signalKind, signalId) as EvidenceGraphEdge[]
  const identifierConflict = signalKind === 'identifier_conflict'
    ? edges.find((edge) => edge.from_id === signalId && edge.relation === 'conflicts_with_identifier')
    : undefined
  return (
    <div className="stack">
      <div className="meta">
        <StatusPill label="Signal unresolved" tone="warn" />
        <StatusPill
          label={recorded ? 'Disposition recorded' : 'No disposition yet'}
          tone={recorded ? 'info' : 'planned'}
        />
      </div>
      {identifierConflict ? (
        <p>Conflicts with identifier <span className="mono">{shortId(identifierConflict.to_id)}</span></p>
      ) : null}
      {citedSources.length ? (
        <div className="stack">
          <h4 className="section-title">Cited source edges</h4>
          <p className="muted">
            Read-only graph edges for this signal. Withdrawn status comes from the conflict feed, not from this list inventing evidence.
          </p>
          {citedSources.map((edge) => (
            <div key={`${edge.from_id}-${edge.to_id}-${edge.relation}`} className="meta">
              <span>{edge.relation}</span>
              <span className="mono">{shortId(edge.to_id)}</span>
            </div>
          ))}
        </div>
      ) : null}
      {matched.length ? (
        <div className="stack">
          <h4 className="section-title">Recorded dispositions</h4>
          {matched.map((row) => (
            <article key={row.id} className="stack">
              <div className="meta">
                <StatusPill label={row.outcome} tone={dispositionOutcomeTone(row.outcome)} />
                <span>{formatWhen(row.recorded_at)}</span>
                {row.recorded_by ? <span className="mono">{row.recorded_by}</span> : null}
                <span className="mono">{shortId(row.id)}</span>
              </div>
              {row.reason ? <p>{row.reason}</p> : null}
              <p className="muted">A disposition does not clear this signal or verify title.</p>
            </article>
          ))}
        </div>
      ) : (
        <p className="muted">No disposition recorded for this signal yet. The conflict remains unresolved.</p>
      )}
      <DispositionForm propertyId={propertyId} signalKind={signalKind} signalId={signalId} />
    </div>
  )
}

function GraphTab({ propertyId, graph, conflicts, dispositionHistory }: {
  propertyId: string
  graph: LoadedPage<EvidenceGraphPayload>
  conflicts: LoadedPage<EvidenceConflictsPayload>
  dispositionHistory: LoadedPage<PageResult<DispositionRecord>>
}) {
  const conflictBody = conflicts.value
  const graphBody = graph.value
  const dispositions = conflictBody?.dispositions ?? []
  const history = sortDispositionHistory(dispositionHistory.value?.items ?? []) as DispositionRecord[]
  const edges = graphBody?.edges ?? []
  return (
    <div className="workspace">
      <div className="stack">
        <article className="panel stack" aria-labelledby="conflicts-heading">
          <h2 id="conflicts-heading">Unresolved evidence signals</h2>
          <p className="muted">
            Server-side signals only. This is not title verification, and unresolved signals are not adjudication.
            Human dispositions may note or keep a signal unresolved; they never clear conflicts or merge properties.
          </p>
          {conflicts.error ? <p className="banner" role="alert">{conflicts.error}</p> : null}
          {!conflicts.error && !conflictBody ? <p className="muted">Conflict signals are still loading.</p> : null}
          {conflictBody ? (
            <>
              <div className="meta">
                <StatusPill
                  label={conflictBody.title_verified ? 'Title claim present' : 'Not a title certificate'}
                  tone={conflictBody.title_verified ? 'danger' : 'warn'}
                />
                <StatusPill
                  label={conflictBody.unresolved ? 'Unresolved signals' : 'No unresolved signals'}
                  tone={conflictBody.unresolved ? 'warn' : 'ok'}
                />
                <span>{conflictBody.open_unverified_claim_count} open unverified claim(s)</span>
                <span>{dispositions.length} disposition annotation(s)</span>
                <span>{history.length} disposition history row(s)</span>
              </div>
              <p className="muted">{conflictBody.notice}</p>
              {conflictBody.multiple_open_unverified_claims ? (
                <p className="notice" role="status">
                  Multiple open unverified claims exist. They remain user claims and are not ranked or resolved here.
                </p>
              ) : null}
              {conflictBody.open_unverified_claim_ids.length ? (
                <div className="stack">
                  <h3>Open unverified claim IDs</h3>
                  <div className="meta">
                    {conflictBody.open_unverified_claim_ids.map((claimId) => (
                      <span key={claimId} className="mono">{shortId(claimId)}</span>
                    ))}
                  </div>
                </div>
              ) : <p className="muted">No open unverified claims.</p>}
              {conflictBody.identifier_conflicts.length ? (
                <div className="stack">
                  <h3>Identifier conflict rows</h3>
                  <div className="grid">
                    {conflictBody.identifier_conflicts.map((item) => (
                      <article key={item.id} className="card stack">
                        <div className="meta">
                          <StatusPill label={item.status} tone="warn" />
                          <StatusPill label="Signal unresolved" tone="warn" />
                          <span>{item.scheme}</span>
                          <span className="mono">{item.identifier_value}</span>
                          <span>v{item.version}</span>
                        </div>
                        <p className="muted">Conflict status is not ownership proof. Recorded {formatWhen(item.recorded_at)}.</p>
                        <SignalDispositions
                          propertyId={propertyId}
                          signalKind="identifier_conflict"
                          signalId={item.id}
                          dispositions={dispositions}
                          history={history}
                          edges={edges}
                        />
                      </article>
                    ))}
                  </div>
                </div>
              ) : <p className="muted">No identifier conflict rows.</p>}
              {conflictBody.claims_citing_withdrawn_sources.length ? (
                <div className="stack">
                  <h3>Claims citing withdrawn sources</h3>
                  <div className="grid">
                    {conflictBody.claims_citing_withdrawn_sources.map((claimId) => (
                      <article key={claimId} className="card stack">
                        <div className="meta">
                          <StatusPill label="Signal unresolved" tone="warn" />
                          <span className="mono">{shortId(claimId)}</span>
                        </div>
                        <SignalDispositions
                          propertyId={propertyId}
                          signalKind="withdrawn_claim_citation"
                          signalId={claimId}
                          dispositions={dispositions}
                          history={history}
                          edges={edges}
                        />
                      </article>
                    ))}
                  </div>
                </div>
              ) : <p className="muted">No claims currently cite a withdrawn source.</p>}
              {conflictBody.documents_citing_withdrawn_sources?.length ? (
                <div className="stack">
                  <h3>Documents citing withdrawn sources</h3>
                  <div className="grid">
                    {conflictBody.documents_citing_withdrawn_sources.map((documentId) => (
                      <article key={documentId} className="card stack">
                        <div className="meta">
                          <StatusPill label="Signal unresolved" tone="warn" />
                          <span className="mono">{shortId(documentId)}</span>
                        </div>
                        <SignalDispositions
                          propertyId={propertyId}
                          signalKind="withdrawn_document_citation"
                          signalId={documentId}
                          dispositions={dispositions}
                          history={history}
                          edges={edges}
                        />
                      </article>
                    ))}
                  </div>
                </div>
              ) : <p className="muted">No documents currently cite a withdrawn source.</p>}
              {conflictBody.reviews_citing_withdrawn_sources?.length ? (
                <div className="stack">
                  <h3>Reviews citing withdrawn sources</h3>
                  <div className="grid">
                    {conflictBody.reviews_citing_withdrawn_sources.map((reviewId) => (
                      <article key={reviewId} className="card stack">
                        <div className="meta">
                          <StatusPill label="Signal unresolved" tone="warn" />
                          <span className="mono">{shortId(reviewId)}</span>
                        </div>
                        <SignalDispositions
                          propertyId={propertyId}
                          signalKind="withdrawn_review_citation"
                          signalId={reviewId}
                          dispositions={dispositions}
                          history={history}
                          edges={edges}
                        />
                      </article>
                    ))}
                  </div>
                </div>
              ) : <p className="muted">No reviews currently cite a withdrawn source.</p>}
            </>
          ) : null}
        </article>

        <article className="panel stack" aria-labelledby="disposition-history-heading">
          <h2 id="disposition-history-heading">Disposition history</h2>
          <p className="muted">
            Append-only human notes from the disposition API. Recording a disposition never clears the conflict,
            merges properties, or verifies title.
          </p>
          {dispositionHistory.error ? <p className="banner" role="alert">{dispositionHistory.error}</p> : null}
          {!dispositionHistory.error && !dispositionHistory.value ? (
            <p className="muted">Disposition history is still loading.</p>
          ) : null}
          {history.length ? (
            <div className="stack">
              {history.map((row) => (
                <article key={row.id} className="card stack">
                  <div className="meta">
                    <StatusPill label={row.outcome} tone={dispositionOutcomeTone(row.outcome)} />
                    <StatusPill label="Signal stays unresolved" tone="warn" />
                    <span>{signalKindLabel(row.signal_kind)}</span>
                    <span className="mono">{shortId(row.signal_id)}</span>
                    <span className="mono">{row.recorded_by}</span>
                    <span>{formatWhen(row.recorded_at)}</span>
                  </div>
                  <p>{row.reason}</p>
                  <p className="muted">{row.notice ?? 'Disposition does not clear conflicts or assert title.'}</p>
                </article>
              ))}
            </div>
          ) : (
            <p className="muted">No dispositions recorded for this property yet.</p>
          )}
        </article>

        <article className="panel stack" aria-labelledby="graph-heading">
          <h2 id="graph-heading">Attribution edges</h2>
          <p className="muted">
            Read-only projection of existing claim, document, and review citations. Authorization is enforced by the API.
          </p>
          {graph.error ? <p className="banner" role="alert">{graph.error}</p> : null}
          {!graph.error && !graphBody ? <p className="muted">Evidence graph is still loading.</p> : null}
          {graphBody ? (
            <>
              <div className="meta">
                <StatusPill
                  label={graphBody.title_verified ? 'Title claim present' : 'Not a title certificate'}
                  tone={graphBody.title_verified ? 'danger' : 'warn'}
                />
                <span>{graphBody.edges.length} edge(s)</span>
              </div>
              <p className="muted">{graphBody.notice}</p>
              {graphBody.edges.length ? (
                <div className="grid">
                  {graphBody.edges.map((edge) => (
                    <article key={`${edge.from_kind}-${edge.from_id}-${edge.relation}-${edge.to_kind}-${edge.to_id}`} className="card">
                      <div className="meta">
                        <span>{edge.from_kind}</span>
                        <span className="mono">{shortId(edge.from_id)}</span>
                        <span>{edge.relation.replaceAll('_', ' ')}</span>
                        <span>{edge.to_kind}</span>
                        <span className="mono">{shortId(edge.to_id)}</span>
                      </div>
                    </article>
                  ))}
                </div>
              ) : <p className="muted">No evidence links on this property yet.</p>}
            </>
          ) : null}
        </article>
      </div>
    </div>
  )
}

function CollaborationTab({ propertyId, invitations, myInvitations, evidenceRequests, diligenceRequests, claims }: {
  propertyId: string
  invitations: LoadedPage<PageResult<InvitationItem>>
  myInvitations: LoadedPage<PageResult<InvitationItem>>
  evidenceRequests: LoadedPage<PageResult<EvidenceRequestItem>>
  diligenceRequests: LoadedPage<PageResult<RequestItem>>
  claims: LoadedPage<PageResult<ClaimItem>>
}) {
  const openDiligence = (diligenceRequests.value?.items ?? []).filter((item) => item.status === 'open')
  const pendingMine = (myInvitations.value?.items ?? []).filter(
    (item) => item.property_id === propertyId && item.status === 'pending',
  )
  const defaultExpiry = new Date(Date.now() + 2 * 24 * 60 * 60 * 1000).toISOString().slice(0, 16)
  return (
    <div className="workspace">
      <section className="panel stack" aria-label="Participant invitations">
        <h2>Participant invitations</h2>
        <p className="muted">
          Invitations grant scoped property access via existing read/write grants after acceptance.
          They are not membership discovery, legal authority, or title verification.
        </p>
        {invitations.error ? <p className="banner">{invitations.error}</p> : null}
        <div className="stack">
          {invitations.value?.items?.length ? invitations.value.items.map((item) => (
            <article key={item.id} className="card stack">
              <div className="meta">
                <StatusPill label={item.status} />
                <span className="mono">{item.invitee_subject}</span>
                <span>{item.permission_scope} / {item.participant_role}</span>
                <span>Expires {formatWhen(item.expires_at)}</span>
              </div>
              {item.status === 'pending' ? (
                <RefreshForm action={revokeParticipantInvitation.bind(null, propertyId, item.id)} next={`/properties/${propertyId}?tab=collaboration&notice=invitation-revoked`}>
                  <button className="secondary" type="submit">Revoke invitation</button>
                </RefreshForm>
              ) : null}
            </article>
          )) : <p className="muted">No invitations on this property yet.</p>}
        </div>
      </section>

      <RefreshForm className="panel stack" action={createParticipantInvitation.bind(null, propertyId)} next={`/properties/${propertyId}?tab=collaboration&notice=invitation-created`}>
        <h2>Invite participant</h2>
        <p className="muted">Invitee must already be a tenant member. MFA required. Token is hashed at rest.</p>
        <label>
          Invitee subject
          <input name="invitee_subject" required maxLength={255} autoComplete="off" aria-label="Invitee subject" />
        </label>
        <label>
          Expires at
          <input name="expires_at" type="datetime-local" required defaultValue={defaultExpiry} aria-label="Invitation expiry" />
        </label>
        <label>
          Permission scope
          <select name="permission_scope" defaultValue="read" aria-label="Permission scope">
            <option value="read">read</option>
            <option value="write">write</option>
          </select>
        </label>
        <label>
          Participant role
          <select name="participant_role" defaultValue="viewer" aria-label="Participant role">
            <option value="viewer">viewer</option>
            <option value="diligence_collaborator">diligence_collaborator</option>
            <option value="professional_reviewer">professional_reviewer</option>
          </select>
        </label>
        <button type="submit">Create invitation</button>
      </RefreshForm>

      <section className="panel stack" aria-label="Invitations addressed to you">
        <h2>Accept or reject (your invitations)</h2>
        <p className="muted">Paste the one-time invitation token you received. Wrong-tenant or expired tokens fail closed.</p>
        {myInvitations.error ? <p className="banner">{myInvitations.error}</p> : null}
        {pendingMine.length ? pendingMine.map((item) => (
          <article key={item.id} className="card stack">
            <div className="meta">
              <StatusPill label={item.status} />
              <span>From {item.invited_by}</span>
              <span>{item.permission_scope} / {item.participant_role}</span>
            </div>
            <RefreshForm className="stack" action={acceptParticipantInvitation} next={`/properties/${propertyId}?tab=collaboration&notice=invitation-accepted`}>
              <input type="hidden" name="invitation_id" value={item.id} />
              <input type="hidden" name="property_id" value={propertyId} />
              <label>
                Invitation token
                <input name="invitation_token" required minLength={16} maxLength={128} autoComplete="off" aria-label="Invitation token" />
              </label>
              <button type="submit">Accept invitation</button>
            </RefreshForm>
            <RefreshForm className="stack" action={rejectParticipantInvitation} next={`/properties/${propertyId}?tab=collaboration&notice=invitation-rejected`}>
              <input type="hidden" name="invitation_id" value={item.id} />
              <input type="hidden" name="property_id" value={propertyId} />
              <label>
                Invitation token
                <input name="invitation_token" required minLength={16} maxLength={128} autoComplete="off" aria-label="Reject invitation token" />
              </label>
              <button className="secondary" type="submit">Reject invitation</button>
            </RefreshForm>
          </article>
        )) : <p className="muted">No pending invitations for you on this property.</p>}
      </section>

      <section className="panel stack" aria-label="Diligence evidence requests">
        <h2>Diligence evidence requests</h2>
        <p className="muted">
          Evidence requests track workspace submissions and professional reviews.
          Submission or review is not legal verification or title certification.
        </p>
        {evidenceRequests.error ? <p className="banner">{evidenceRequests.error}</p> : null}
        <div className="stack">
          {evidenceRequests.value?.items?.length ? evidenceRequests.value.items.map((item) => (
            <article key={item.id} className="card stack">
              <h2>{item.category}</h2>
              <p className="claim">{item.description}</p>
              <div className="meta">
                <StatusPill label={item.status} />
                <span>Responsible {item.responsible_subject}</span>
                <span>{item.created_by}</span>
                <span>{formatWhen(item.created_at)}</span>
                {item.legal_verification_claimed ? null : <span>Not legally verified</span>}
              </div>
              {item.status === 'open' ? (
                <>
                  <RefreshForm className="stack" action={submitEvidenceRequest.bind(null, propertyId, item.id)} next={`/properties/${propertyId}?tab=collaboration&notice=evidence-request-submitted`}>
                    <label>
                      Claim id
                      <select name="claim_id" aria-label="Claim for evidence submission">
                        <option value="">Select claim</option>
                        {(claims.value?.items ?? []).map((claim) => (
                          <option key={claim.id} value={claim.id}>{claim.statement.slice(0, 80)}</option>
                        ))}
                      </select>
                    </label>
                    <label>
                      Note
                      <textarea name="note" maxLength={5000} aria-label="Evidence submission note" />
                    </label>
                    <button type="submit">Submit evidence</button>
                  </RefreshForm>
                  <RefreshForm action={cancelEvidenceRequest.bind(null, propertyId, item.id)} next={`/properties/${propertyId}?tab=collaboration&notice=evidence-request-cancelled`}>
                    <button className="secondary" type="submit">Cancel request</button>
                  </RefreshForm>
                </>
              ) : null}
              {item.status === 'submitted' ? (
                <RefreshForm className="stack" action={reviewEvidenceRequest.bind(null, propertyId, item.id)} next={`/properties/${propertyId}?tab=collaboration&notice=evidence-request-reviewed`}>
                  <label>
                    Findings
                    <textarea name="findings" required maxLength={5000} aria-label="Evidence review findings" />
                  </label>
                  <label>
                    Review status
                    <select name="review_status" defaultValue="noted" aria-label="Evidence review status">
                      <option value="noted">noted</option>
                      <option value="needs_more">needs_more</option>
                      <option value="accepted_workspace">accepted_workspace</option>
                    </select>
                  </label>
                  <button type="submit">Record workspace review</button>
                </RefreshForm>
              ) : null}
              {item.status === 'reviewed' || item.status === 'submitted' || item.status === 'open' ? (
                <RefreshForm action={closeEvidenceRequest.bind(null, propertyId, item.id)} next={`/properties/${propertyId}?tab=collaboration&notice=evidence-request-closed`}>
                  <button className="secondary" type="submit">Close request</button>
                </RefreshForm>
              ) : null}
            </article>
          )) : <p className="muted">No evidence requests yet.</p>}
        </div>
      </section>

      <RefreshForm className="panel stack" action={openEvidenceRequest.bind(null, propertyId)} next={`/properties/${propertyId}?tab=collaboration&notice=evidence-request-opened`}>
        <h2>Open evidence request</h2>
        <p className="muted">Requires an open diligence request and a responsible participant who can already read the property.</p>
        <label>
          Diligence request
          <select name="diligence_request_id" required aria-label="Diligence request">
            <option value="">Select open diligence request</option>
            {openDiligence.map((item) => (
              <option key={item.id} value={item.id}>{item.title}</option>
            ))}
          </select>
        </label>
        <label>
          Category
          <select name="category" defaultValue="other" aria-label="Evidence category">
            <option value="title_document">title_document</option>
            <option value="survey">survey</option>
            <option value="tax">tax</option>
            <option value="identity">identity</option>
            <option value="other">other</option>
          </select>
        </label>
        <label>
          Description
          <textarea name="description" required maxLength={10000} aria-label="Evidence request description" />
        </label>
        <label>
          Responsible subject
          <input name="responsible_subject" required maxLength={255} autoComplete="off" aria-label="Responsible subject" />
        </label>
        <button type="submit">Open evidence request</button>
      </RefreshForm>
    </div>
  )
}

function PassportTab({ propertyId, versions, timeline, shares, lifecycle, notifications }: {
  propertyId: string
  versions: LoadedPage<PageResult<PassportVersionItem>>
  timeline: LoadedPage<PageResult<PassportTimelineItem>>
  shares: LoadedPage<PageResult<PassportShareItem>>
  lifecycle: LoadedPage<PageResult<PassportLifecycleItem>>
  notifications: LoadedPage<PageResult<PassportNotificationItem>>
}) {
  const latest = versions.value?.items?.[0]
  return (
    <div className="workspace">
      <section className="panel stack" aria-label="Living property passport">
        <h2>Living property passport</h2>
        <p className="muted">
          Versioned snapshots, selective shares, and signed manifests of OYDP-held evidence after export consent.
          This is not a title certificate and does not assert independent legal ownership.
        </p>
        <RefreshForm
          action={createPassportVersion.bind(null, propertyId)}
          next={`/properties/${propertyId}?tab=passport&notice=passport-version-recorded`}
        >
          <button className="primary" type="submit">Record passport version</button>
        </RefreshForm>
        {versions.error ? <p className="banner" role="alert">{versions.error}</p> : null}
        <div className="stack">
          {versions.value?.items?.length ? versions.value.items.map((version) => (
            <article key={version.id} className="card stack">
              <div className="meta">
                <StatusPill label={`Version ${version.version_number}`} tone="info" />
                <StatusPill label={version.title_verified ? 'Title claim present' : 'Not a title certificate'} tone={version.title_verified ? 'danger' : 'warn'} />
                <StatusPill label={version.legal_ownership_asserted ? 'Ownership asserted' : 'No ownership assertion'} tone={version.legal_ownership_asserted ? 'danger' : 'ok'} />
              </div>
              <p className="muted">{version.notice}</p>
              <div className="meta">
                <span>{version.property_label}</span>
                <span>{version.property_jurisdiction}</span>
                <span>{version.created_by}</span>
                <span>{formatWhen(version.created_at)}</span>
              </div>
              <div className="meta">
                <span>{version.claim_ids.length} claim ref(s)</span>
                <span>{version.document_ids.length} document ref(s)</span>
              </div>
            </article>
          )) : <p className="muted">No passport versions yet. Grant export consent first, then record a version.</p>}
        </div>
      </section>
      <section className="panel stack" aria-label="Passport timeline">
        <h2>Dated record and event history</h2>
        <p className="muted">Document metadata, scan state, version lineage, and lifecycle events with provenance.</p>
        {timeline.error ? <p className="banner" role="alert">{timeline.error}</p> : null}
        <div className="stack">
          {timeline.value?.items?.length ? timeline.value.items.map((event, index) => (
            <article key={`${event.event_type}-${event.occurred_at}-${index}`} className="card stack">
              <div className="meta">
                <StatusPill label={event.event_type} tone="info" />
                <span>{formatWhen(event.occurred_at)}</span>
              </div>
              <p>{event.summary}</p>
              <div className="meta">
                {event.document_scan_state ? <span>Scan {event.document_scan_state}</span> : null}
                {event.passport_version_number != null ? <span>Version {event.passport_version_number}</span> : null}
              </div>
            </article>
          )) : <p className="muted">No passport timeline events yet.</p>}
        </div>
      </section>
      <section className="panel stack" aria-label="Selective passport sharing">
        <h2>Selective sharing</h2>
        <p className="muted">Named recipient, field selection, purpose, validity, and consent. Creates a signed deterministic manifest.</p>
        {latest ? (
          <PassportShareForm propertyId={propertyId}>
            <input type="hidden" name="passport_version_id" value={latest.id} />
            <label>Recipient subject<input name="recipient_subject" required maxLength={255} /></label>
            <label>Purpose
              <select name="purpose" defaultValue="diligence_review">
                <option value="diligence_review">Diligence review</option>
                <option value="lender_packet">Lender packet</option>
                <option value="professional_advice">Professional advice</option>
                <option value="owner_archive">Owner archive</option>
              </select>
            </label>
            <label>Selected fields<input name="selected_fields" required defaultValue="claims,documents,scan_state,property_label" maxLength={200} /></label>
            <label>Claim IDs<input name="selected_claim_ids" defaultValue={latest.claim_ids[0] ?? ''} maxLength={2000} /></label>
            <label>Document IDs<input name="selected_document_ids" defaultValue={latest.document_ids[0] ?? ''} maxLength={2000} /></label>
            <label>Valid until<input name="valid_until" required maxLength={40} placeholder="2099-01-01T00:00:00+00:00" /></label>
          </PassportShareForm>
        ) : <p className="muted">Record a passport version before sharing.</p>}
        {shares.error ? <p className="banner" role="alert">{shares.error}</p> : null}
        <div className="stack">
          {shares.value?.items?.length ? shares.value.items.map((share) => (
            <article key={share.id} className="card stack">
              <div className="meta">
                <StatusPill label={share.status} tone={share.status === 'active' ? 'ok' : 'warn'} />
                <span>{share.purpose}</span>
                <span>{share.recipient_subject}</span>
              </div>
              {share.status === 'active' ? (
                <RefreshForm action={revokePassportShare.bind(null, propertyId, share.id)} next={`/properties/${propertyId}?tab=passport&notice=passport-share-revoked`}>
                  <button className="secondary" type="submit">Revoke share</button>
                </RefreshForm>
              ) : null}
            </article>
          )) : <p className="muted">No selective shares yet.</p>}
        </div>
      </section>
      <section className="panel stack" aria-label="Passport lifecycle">
        <h2>Record lifecycle</h2>
        <p className="muted">Access, deletion, and hold requests with policy-bound erasure.</p>
        <RefreshForm className="stack" action={openPassportLifecycle.bind(null, propertyId)} next={`/properties/${propertyId}?tab=passport&notice=passport-lifecycle-recorded`}>
          <label>Request kind
            <select name="request_kind" defaultValue="access">
              <option value="access">Access</option>
              <option value="deletion">Deletion</option>
              <option value="hold">Hold</option>
            </select>
          </label>
          <label>Reason<textarea name="reason" required maxLength={2000} /></label>
          <label>Hold until<input name="hold_until" maxLength={40} placeholder="2099-01-01T00:00:00+00:00" /></label>
          <button className="primary" type="submit">Open lifecycle request</button>
        </RefreshForm>
        {lifecycle.error ? <p className="banner" role="alert">{lifecycle.error}</p> : null}
        <div className="stack">
          {lifecycle.value?.items?.length ? lifecycle.value.items.map((item) => (
            <article key={item.id} className="card stack">
              <div className="meta">
                <StatusPill label={item.request_kind} tone="info" />
                <StatusPill label={item.status} tone={item.status === 'held' ? 'warn' : 'ok'} />
              </div>
              <p>{item.reason}</p>
              {(item.status === 'open' || item.status === 'held') ? (
                <RefreshForm className="stack" action={decidePassportLifecycle.bind(null, propertyId, item.id)} next={`/properties/${propertyId}?tab=passport&notice=passport-lifecycle-decided`}>
                  <label>Decision
                    <select name="decision" defaultValue="complete">
                      <option value="complete">Complete</option>
                      <option value="deny">Deny</option>
                      <option value="cancel">Cancel</option>
                    </select>
                  </label>
                  <label>Decision note<textarea name="decision_note" required maxLength={2000} /></label>
                  <button className="secondary" type="submit">Record decision</button>
                </RefreshForm>
              ) : null}
            </article>
          )) : <p className="muted">No lifecycle requests yet.</p>}
        </div>
      </section>
      <section className="panel stack" aria-label="Passport notifications">
        <h2>Notifications</h2>
        {notifications.error ? <p className="banner" role="alert">{notifications.error}</p> : null}
        <div className="stack">
          {notifications.value?.items?.length ? notifications.value.items.map((note) => (
            <article key={note.id} className="card stack">
              <div className="meta">
                <StatusPill label={note.event_kind} tone="info" />
                <span>{formatWhen(note.created_at)}</span>
              </div>
              <p>{note.body}</p>
            </article>
          )) : <p className="muted">No passport notifications yet.</p>}
        </div>
      </section>
    </div>
  )
}

function OwnershipTasksTab({ propertyId, actions }: {
  propertyId: string
  actions: LoadedPage<PageResult<OwnershipActionItem>>
}) {
  return (
    <div className="workspace">
      <section className="panel stack" aria-label="Ownership action tasks">
        <h2>Ownership action tasks</h2>
        <p className="muted">
          Workspace follow-ups only. Completing or cancelling a task never changes legal ownership or title.
          Jurisdiction guidance stays user-defined unless a verified source path is added later.
        </p>
        <RefreshForm
          className="stack"
          action={openOwnershipAction.bind(null, propertyId)}
          next={`/properties/${propertyId}?tab=tasks&notice=ownership-action-opened`}
        >
          <label>
            Task title
            <input name="title" required maxLength={200} />
          </label>
          <label>
            Task body
            <textarea name="body" required maxLength={10000} />
          </label>
          <label>
            Assignee subject (optional tenant member)
            <input name="assignee_subject" maxLength={255} autoComplete="off" spellCheck={false} />
          </label>
          <label>
            Due at (optional ISO timestamp)
            <input name="due_at" maxLength={40} autoComplete="off" spellCheck={false} placeholder="2099-01-01T00:00:00+00:00" />
          </label>
          <label>
            Due timezone (IANA, required when due at is set)
            <input name="due_timezone" maxLength={64} autoComplete="off" spellCheck={false} placeholder="Asia/Kolkata" />
          </label>
          <button className="primary" type="submit">Open ownership task</button>
        </RefreshForm>
        {actions.error ? <p className="banner" role="alert">{actions.error}</p> : null}
        <div className="stack">
          {actions.value?.items?.length ? actions.value.items.map((action) => (
            <article key={action.id} className="card stack">
              <h3>{action.title}</h3>
              <p className="claim">{action.body}</p>
              <div className="meta">
                <StatusPill label={action.status} />
                <StatusPill label={`Visible: ${action.visible_status}`} />
                <StatusPill label={`Legal effect: ${action.legal_effect}`} tone="warn" />
                <StatusPill
                  label={action.ownership_changed ? 'Ownership changed' : 'Ownership unchanged'}
                  tone={action.ownership_changed ? 'danger' : 'ok'}
                />
                <span>{action.source_kind}</span>
                <span>{action.created_by}</span>
                <span>{formatWhen(action.created_at)}</span>
                {action.assignee_subject ? <span>Assignee {action.assignee_subject}</span> : null}
                {action.due_at ? <span>Due {formatWhen(action.due_at)}</span> : null}
                {action.due_timezone ? <span>TZ {action.due_timezone}</span> : null}
              </div>
              <p className="muted">{action.notice}</p>
              {action.completion_note ? <p className="claim">{action.completion_note}</p> : null}
              {action.status === 'open' ? (
                <>
                  <RefreshForm
                    className="stack"
                    action={completeOwnershipAction.bind(null, propertyId, action.id)}
                    next={`/properties/${propertyId}?tab=tasks&notice=ownership-action-completed`}
                  >
                    <label>
                      Completion note
                      <textarea name="completion_note" required maxLength={2000} />
                    </label>
                    <label>
                      Completion document id (optional)
                      <input name="completion_document_id" maxLength={36} autoComplete="off" spellCheck={false} />
                    </label>
                    <button className="secondary" type="submit">Complete task</button>
                  </RefreshForm>
                  <RefreshForm
                    action={cancelOwnershipAction.bind(null, propertyId, action.id)}
                    next={`/properties/${propertyId}?tab=tasks&notice=ownership-action-cancelled`}
                  >
                    <button className="secondary" type="submit">Cancel task</button>
                  </RefreshForm>
                </>
              ) : null}
            </article>
          )) : <p className="muted">No ownership action tasks yet.</p>}
        </div>
      </section>
    </div>
  )
}

function TransactionTab({ propertyId, cases }: {
  propertyId: string
  cases: LoadedPage<PageResult<TransactionCaseItem>>
}) {
  return (
    <div className="workspace">
      <section className="panel stack" aria-label="Transaction workspace">
        <h2>Transaction &amp; legal workspace</h2>
        <p className="muted">
          Property-linked diligence cases with participants, threaded review, and versioned offers.
          Offers record workspace intent only — not binding contracts, payments, title, or legal verification.
        </p>
        <RefreshForm
          className="stack"
          action={openTransactionCase.bind(null, propertyId)}
          next={`/properties/${propertyId}?tab=transaction&notice=transaction-case-opened`}
        >
          <label>
            Case title
            <input name="title" required maxLength={200} />
          </label>
          <label>
            Case summary
            <textarea name="summary" required maxLength={10000} />
          </label>
          <label>
            Linked diligence request id (optional)
            <input name="diligence_request_id" maxLength={36} autoComplete="off" spellCheck={false} />
          </label>
          <button className="primary" type="submit">Open transaction case</button>
        </RefreshForm>
        {cases.error ? <p className="banner" role="alert">{cases.error}</p> : null}
        <div className="stack">
          {cases.value?.items?.length ? cases.value.items.map((item) => (
            <article key={item.id} className="card stack">
              <h3>{item.title}</h3>
              <p className="claim">{item.summary}</p>
              <div className="meta">
                <span>Status <StatusPill label={item.status} /></span>
                <span>Visibility {item.actor_visibility ?? 'restricted'}</span>
                <span>Opened {formatWhen(item.created_at)}</span>
              </div>
              <p className="muted">{item.notice}</p>
            </article>
          )) : <p className="muted">No transaction cases yet.</p>}
        </div>
      </section>
    </div>
  )
}

function AuditTab({ audit }: { audit: LoadedPage<PageResult<AuditItem>> }) {
  return (
    <section className="panel stack" aria-label="Audit">
      <h2>Delivered audit timeline</h2>
      <p className="muted">
        Events come from the property audit ledger after local outbox delivery.
        This is not an immutable archival service.
      </p>
      {audit.error ? <p className="banner">{audit.error}</p> : null}
      <div className="timeline">
        {audit.value?.items?.length ? audit.value.items.map((item, index) => (
          <article key={`${item.event_type}-${item.recorded_at}-${item.actor_subject}-${index}`} className="timeline-item">
            <div>
              <div className="mono">{formatWhen(item.recorded_at)}</div>
              <div className="muted">Delivered {formatWhen(item.delivered_at)}</div>
            </div>
            <div>
              <strong>{item.event_type}</strong>
              <div className="meta">
                <span>Actor {item.actor_subject}</span>
                <StatusPill label="Delivered locally" tone="info" />
              </div>
            </div>
          </article>
        )) : <p className="muted">No delivered audit events on this page.</p>}
      </div>
    </section>
  )
}

async function loadPage<T>(session: NonNullable<Awaited<ReturnType<typeof readSession>>>, path: string): Promise<LoadedPage<T>> {
  try {
    return { value: await callPropertyApi(session, path) as T, error: '' }
  } catch (error) {
    return { value: null, error: error instanceof Error ? error.message.slice(0, 300) : 'This section is unavailable' }
  }
}
