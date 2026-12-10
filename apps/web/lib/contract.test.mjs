import assert from 'node:assert/strict'
import test from 'node:test'
import { academyCertificatesQuery, academyTrackQuery, academyEditorialTracksQuery, auditQuery, claimsQuery, correctionRequestDecisionPath, correctionRequestsQuery, correctionsQuery, dedupCandidateQuery, dedupCandidatesQuery, dedupReviewsQuery, documentsQuery, evidenceConflictDispositionsQuery, evidenceConflictsQuery, evidenceGraphQuery, evidenceRequestHistoryQuery, evidenceRequestsQuery, identifiersQuery, invitationsQuery, messageFromApi, myInvitationsQuery, ownershipActionInboxQuery, ownershipActionsQuery, parseSessionInput, passportLifecycleQuery, passportNotificationsQuery, passportSharesQuery, passportTimelineQuery, passportVersionQuery, passportVersionsQuery, propertiesQuery, propertyCandidatesQuery, reviewsQuery, sourcesQuery, transactionCasesQuery } from './contract.mjs'

const tenant = '11111111-1111-4111-8111-111111111111'

test('accepts a tenant and token and rejects a caller-supplied API origin', () => {
  const result = parseSessionInput({ tenantId: tenant.toUpperCase(), accessToken: 'header.payload.signature' })
  assert.equal(result.ok, true)
  assert.equal(result.session.tenantId, tenant)
  assert.equal(Object.hasOwn(result.session, 'apiBase'), false)
  const injected = parseSessionInput({
    apiBase: 'https://evil.example',
    tenantId: tenant,
    accessToken: 'header.payload.signature',
  })
  assert.equal(injected.ok, false)
})

test('rejects a malformed tenant or token', () => {
  assert.equal(parseSessionInput({ tenantId: 'not-a-uuid', accessToken: 'a.b.c' }).ok, false)
  assert.equal(parseSessionInput({ tenantId: tenant, accessToken: 'two tokens' }).ok, false)
  assert.equal(parseSessionInput({ tenantId: tenant, accessToken: '' }).ok, false)
})

test('uses API detail text and falls back without echoing unexpected bodies', () => {
  assert.equal(messageFromApi(403, { detail: 'MFA access token required' }), 'MFA access token required')
  assert.equal(messageFromApi(500, { detail: { secret: 'nope' } }), 'The property service could not complete this request')
  assert.equal(messageFromApi(422, {}), 'Invalid request')
})

test('builds bounded property and claim queries', () => {
  assert.equal(propertiesQuery(undefined), '/v1/properties?limit=25')
  assert.equal(propertiesQuery('cursor+value'), '/v1/properties?limit=25&cursor=cursor%2Bvalue')
  assert.equal(claimsQuery(tenant, undefined), `/v1/properties/${tenant}/claims?limit=25`)
  assert.equal(correctionsQuery(tenant, undefined), `/v1/properties/${tenant}/corrections?limit=25`)
  assert.equal(identifiersQuery(tenant, undefined), `/v1/properties/${tenant}/identifiers?limit=25`)
  assert.equal(reviewsQuery(tenant, 'next'), `/v1/properties/${tenant}/reviews?limit=25&cursor=next`)
  assert.equal(documentsQuery(tenant, undefined), `/v1/properties/${tenant}/documents?limit=25`)
  assert.equal(auditQuery(tenant, undefined), `/v1/properties/${tenant}/audit?limit=25`)
  assert.equal(sourcesQuery(undefined), '/v1/sources?limit=25')
  assert.equal(evidenceGraphQuery(tenant), `/v1/properties/${tenant}/evidence-graph`)
  assert.equal(evidenceConflictsQuery(tenant), `/v1/properties/${tenant}/evidence-conflicts`)
  assert.equal(
    evidenceConflictDispositionsQuery(tenant, undefined),
    `/v1/properties/${tenant}/evidence-conflict-dispositions?limit=25`,
  )
  assert.equal(dedupCandidatesQuery(undefined), '/v1/dedup-candidates?limit=25')
  assert.equal(dedupCandidatesQuery('next+1'), '/v1/dedup-candidates?limit=25&cursor=next%2B1')
  assert.equal(dedupCandidateQuery(tenant), `/v1/dedup-candidates/${tenant}`)
  assert.equal(dedupReviewsQuery(tenant, undefined), `/v1/dedup-candidates/${tenant}/reviews?limit=25`)
  assert.equal(passportVersionsQuery(tenant, undefined), `/v1/properties/${tenant}/passport-versions?limit=25`)
  assert.equal(passportVersionQuery(tenant, tenant), `/v1/properties/${tenant}/passport-versions/${tenant}`)
  assert.equal(passportTimelineQuery(tenant), `/v1/properties/${tenant}/passport-timeline?limit=50`)
  assert.equal(passportSharesQuery(tenant, undefined), `/v1/properties/${tenant}/passport-shares?limit=25`)
  assert.equal(passportLifecycleQuery(tenant, undefined), `/v1/properties/${tenant}/passport-lifecycle-requests?limit=25`)
  assert.equal(passportNotificationsQuery(undefined), '/v1/passport-notifications?limit=25')
  assert.equal(ownershipActionsQuery(tenant, 'next'), `/v1/properties/${tenant}/ownership-actions?limit=25&cursor=next`)
  assert.equal(
    ownershipActionInboxQuery('next', 'created', 'open'),
    '/v1/ownership-actions/inbox?limit=25&scope=created&cursor=next&status=open',
  )
  assert.equal(invitationsQuery(tenant, undefined), `/v1/properties/${tenant}/invitations?limit=25`)
  assert.equal(myInvitationsQuery(undefined), '/v1/participant-invitations?limit=25')
  assert.equal(evidenceRequestsQuery(tenant, undefined), `/v1/properties/${tenant}/evidence-requests?limit=25`)
  assert.equal(evidenceRequestHistoryQuery(tenant, tenant), `/v1/properties/${tenant}/evidence-requests/${tenant}`)
  assert.equal(
    propertyCandidatesQuery('survey', '12/3', 'KA', undefined),
    '/v1/property-candidates?scheme=survey&value=12%2F3&jurisdiction=KA&limit=25',
  )
  const spaced = propertyCandidatesQuery('municipal', ' ward 1 ', ' Bengaluru Urban ', 'next')
  const parsed = new URL(spaced, 'http://localhost')
  assert.equal(parsed.pathname, '/v1/property-candidates')
  assert.equal(parsed.searchParams.get('scheme'), 'municipal')
  assert.equal(parsed.searchParams.get('value'), ' ward 1 ')
  assert.equal(parsed.searchParams.get('jurisdiction'), ' Bengaluru Urban ')
  assert.equal(parsed.searchParams.get('limit'), '25')
  assert.equal(parsed.searchParams.get('cursor'), 'next')
  assert.equal(correctionRequestsQuery(tenant, undefined), `/v1/properties/${tenant}/correction-requests?limit=25`)
  assert.equal(
    correctionRequestDecisionPath(tenant, tenant),
    `/v1/properties/${tenant}/correction-requests/${tenant}/decision`,
  )
  assert.equal(transactionCasesQuery(tenant, undefined), `/v1/properties/${tenant}/transaction-cases?limit=25`)
  assert.equal(academyEditorialTracksQuery(undefined), '/v1/academy/editorial/tracks?limit=25')
  assert.equal(academyEditorialTracksQuery('next+1'), '/v1/academy/editorial/tracks?limit=25&cursor=next%2B1')
  assert.equal(academyTrackQuery(tenant), `/v1/academy/editorial/tracks/${tenant}`)
  assert.equal(messageFromApi(403, { detail: 'Export consent required' }), 'Export consent required')
  assert.equal(messageFromApi(422, { detail: 'Source is withdrawn' }), 'Source is withdrawn')
  assert.equal(messageFromApi(422, { detail: 'Identifier resolution required' }), 'Identifier resolution required')
  assert.equal(messageFromApi(409, { detail: 'Offer version conflict' }), 'Offer version conflict')
})

test('uses the track certificate collection for issue and retrieval', () => {
  assert.equal(academyCertificatesQuery('lifecycle-intro'), '/v1/academy/tracks/lifecycle-intro/certificates')
})
