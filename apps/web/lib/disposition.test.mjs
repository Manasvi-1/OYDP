import assert from 'node:assert/strict'
import test from 'node:test'
import {
  DISPOSITION_NOTICE,
  DISPOSITION_OUTCOMES,
  DISPOSITION_SIGNAL_KINDS,
  DISPOSITION_SUCCESS_NOTICE,
  DISPOSITION_UI_STATES,
  FORBIDDEN_DISPOSITION_OUTCOMES,
  classifyDispositionUiError,
  dispositionActionLabels,
  dispositionActionsVisible,
  dispositionOutcomeTone,
  dispositionUiCopy,
  dispositionsForSignal,
  parseDispositionInput,
  signalHasRecordedDisposition,
  signalKindLabel,
  signalRemainsUnresolvedAfterDisposition,
  sortDispositionHistory,
  visibleDispositionOutcomes,
  withdrawnCitationEdges,
} from './disposition.mjs'

const signalId = 'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa'
const otherId = 'bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb'

test('UI contract exposes only noted and kept_unresolved outcomes', () => {
  assert.deepEqual(visibleDispositionOutcomes(), ['noted', 'kept_unresolved'])
  assert.deepEqual([...DISPOSITION_OUTCOMES], ['noted', 'kept_unresolved'])
  const labels = dispositionActionLabels()
  assert.equal(Object.keys(labels).sort().join(','), 'kept_unresolved,noted')
  for (const forbidden of FORBIDDEN_DISPOSITION_OUTCOMES) {
    assert.equal(visibleDispositionOutcomes().includes(forbidden), false)
  }
  assert.match(DISPOSITION_NOTICE, /does not verify claims/)
  assert.match(DISPOSITION_SUCCESS_NOTICE, /stays unresolved/)
  assert.equal(signalRemainsUnresolvedAfterDisposition(), true)
})

test('action visibility is limited to dispositionable signal kinds', () => {
  for (const kind of DISPOSITION_SIGNAL_KINDS) {
    assert.equal(dispositionActionsVisible(kind), true)
  }
  assert.equal(dispositionActionsVisible('multiple_open_unverified_claims'), false)
  assert.equal(dispositionActionsVisible('title_verification'), false)
  assert.equal(dispositionActionsVisible('property_merge'), false)
  assert.equal(dispositionActionsVisible(''), false)
})

test('parseDispositionInput builds the API body and rejects invalid paths', () => {
  const ok = parseDispositionInput({
    signalKind: 'identifier_conflict',
    signalId,
    outcome: 'noted',
    reason: '  Reviewer saw the duplicate identifier row.  ',
  })
  assert.equal(ok.ok, true)
  assert.deepEqual(ok.body, {
    signal_kind: 'identifier_conflict',
    signal_id: signalId,
    outcome: 'noted',
    reason: 'Reviewer saw the duplicate identifier row.',
  })

  assert.equal(parseDispositionInput({
    signalKind: 'identifier_conflict',
    signalId,
    outcome: 'kept_unresolved',
    reason: 'Leave open',
  }).ok, true)

  assert.match(parseDispositionInput({
    signalKind: 'property_merge',
    signalId,
    outcome: 'noted',
    reason: 'Nope',
  }).error, /not eligible/)

  assert.match(parseDispositionInput({
    signalKind: 'identifier_conflict',
    signalId: 'not-a-uuid',
    outcome: 'noted',
    reason: 'Nope',
  }).error, /UUID/)

  assert.match(parseDispositionInput({
    signalKind: 'identifier_conflict',
    signalId,
    outcome: 'verified',
    reason: 'Would be title-like',
  }).error, /resolution or title/)

  assert.match(parseDispositionInput({
    signalKind: 'identifier_conflict',
    signalId,
    outcome: 'cleared',
    reason: 'Would clear',
  }).error, /resolution or title/)

  assert.match(parseDispositionInput({
    signalKind: 'identifier_conflict',
    signalId,
    outcome: 'recorded',
    reason: 'Wrong enum',
  }).error, /noted or kept_unresolved/)

  assert.match(parseDispositionInput({
    signalKind: 'withdrawn_claim_citation',
    signalId,
    outcome: 'noted',
    reason: '',
  }).error, /Reason/)

  assert.match(parseDispositionInput({
    signalKind: 'withdrawn_document_citation',
    signalId,
    outcome: 'noted',
    reason: 'x'.repeat(501),
  }).error, /Reason/)
})

test('dispositions attach beside matching conflict signals only', () => {
  const rows = [
    { id: '1', signal_kind: 'identifier_conflict', signal_id: signalId, outcome: 'noted', recorded_at: '2026-11-26T10:00:00Z' },
    { id: '2', signal_kind: 'withdrawn_claim_citation', signal_id: signalId, outcome: 'kept_unresolved', recorded_at: '2026-11-26T11:00:00Z' },
    { id: '3', signal_kind: 'identifier_conflict', signal_id: otherId, outcome: 'noted', recorded_at: '2026-11-26T12:00:00Z' },
  ]
  const matched = dispositionsForSignal(rows, 'identifier_conflict', signalId)
  assert.equal(matched.length, 1)
  assert.equal(matched[0].id, '1')
  assert.equal(dispositionsForSignal(rows, 'withdrawn_claim_citation', signalId).length, 1)
  assert.equal(dispositionsForSignal(rows, 'identifier_conflict', otherId).length, 1)
  assert.equal(dispositionsForSignal(rows, 'withdrawn_review_citation', signalId).length, 0)
  assert.equal(dispositionsForSignal(null, 'identifier_conflict', signalId).length, 0)
  assert.equal(dispositionsForSignal(rows, 'title_verification', signalId).length, 0)
})

test('recorded disposition is distinct from unresolved signal state', () => {
  assert.equal(signalHasRecordedDisposition([]), false)
  assert.equal(signalHasRecordedDisposition(null), false)
  assert.equal(signalHasRecordedDisposition([
    { id: '1', outcome: 'noted' },
  ]), true)
  assert.equal(signalRemainsUnresolvedAfterDisposition(), true)
  assert.equal(dispositionOutcomeTone('noted'), 'info')
  assert.equal(dispositionOutcomeTone('kept_unresolved'), 'warn')
  assert.equal(dispositionOutcomeTone('resolved'), 'planned')
})

test('UI success and failure states stay non-title and map API errors', () => {
  assert.match(dispositionUiCopy('success'), /stays unresolved/)
  assert.match(dispositionUiCopy('idle'), /kept unresolved/)
  assert.match(dispositionUiCopy('loading'), /Recording/)
  assert.match(dispositionUiCopy('validation'), /outcome and reason/)
  assert.match(dispositionUiCopy('permission'), /Writer access/)
  assert.match(dispositionUiCopy('server'), /could not record/)
  assert.equal(Object.keys(DISPOSITION_UI_STATES).sort().join(','), 'idle,loading,permission,server,success,validation')

  assert.equal(classifyDispositionUiError(403, 'This session cannot perform that action'), 'permission')
  assert.equal(classifyDispositionUiError(401, 'Bearer access token required'), 'permission')
  assert.equal(classifyDispositionUiError(403, 'MFA access token required'), 'permission')
  assert.equal(classifyDispositionUiError(422, 'Disposition outcome must be noted or kept_unresolved'), 'validation')
  assert.equal(classifyDispositionUiError(422, 'Invalid conflict disposition'), 'validation')
  assert.equal(classifyDispositionUiError(503, 'Property service unavailable'), 'server')
  assert.equal(classifyDispositionUiError(500, 'boom'), 'server')
  assert.match(DISPOSITION_SUCCESS_NOTICE, /not title verification/)
})

test('disposition history sorts newest first without mutating input', () => {
  const rows = [
    { id: 'a', recorded_at: '2026-11-26T10:00:00Z' },
    { id: 'c', recorded_at: '2026-11-26T12:00:00Z' },
    { id: 'b', recorded_at: '2026-11-26T12:00:00Z' },
  ]
  const sorted = sortDispositionHistory(rows)
  assert.deepEqual(sorted.map((row) => row.id), ['c', 'b', 'a'])
  assert.equal(rows[0].id, 'a')
  assert.deepEqual(sortDispositionHistory(null), [])
})

test('withdrawn citations return the exact source edge for each record kind and ID', () => {
  const claimSourceId = 'cccccccc-cccc-4ccc-8ccc-cccccccccccc'
  const documentSourceId = 'dddddddd-dddd-4ddd-8ddd-dddddddddddd'
  const claimEdge = { from_kind: 'claim', from_id: signalId, to_kind: 'source', to_id: claimSourceId, relation: 'cites_source' }
  const documentEdge = { from_kind: 'document', from_id: signalId, to_kind: 'source', to_id: documentSourceId, relation: 'attributed_to_source' }
  const edges = [
    documentEdge,
    { ...claimEdge, from_id: otherId, to_id: documentSourceId },
    { ...claimEdge, to_kind: 'identifier', to_id: otherId, relation: 'attributed_to_identifier' },
    claimEdge,
  ]
  assert.deepEqual(withdrawnCitationEdges(edges, 'withdrawn_claim_citation', signalId), [claimEdge])
  assert.deepEqual(withdrawnCitationEdges(edges, 'withdrawn_document_citation', signalId), [documentEdge])
  assert.deepEqual(withdrawnCitationEdges(edges, 'withdrawn_review_citation', signalId), [])
  assert.deepEqual(withdrawnCitationEdges(edges, 'identifier_conflict', signalId), [])
  assert.equal(signalKindLabel('identifier_conflict'), 'Identifier conflict')
  assert.equal(signalKindLabel('withdrawn_claim_citation'), 'Claim citing withdrawn source')
})

test('withdrawn claim citation returns no source when its citation edge is missing', () => {
  const sourceId = 'cccccccc-cccc-4ccc-8ccc-cccccccccccc'
  const edges = [
    { from_kind: 'claim', from_id: otherId, to_kind: 'source', to_id: sourceId, relation: 'cites_source' },
    { from_kind: 'claim', from_id: signalId, to_kind: 'identifier', to_id: otherId, relation: 'attributed_to_identifier' },
    { from_kind: 'document', from_id: signalId, to_kind: 'source', to_id: sourceId, relation: 'attributed_to_source' },
  ]
  assert.deepEqual(withdrawnCitationEdges(edges, 'withdrawn_claim_citation', signalId), [])
  assert.deepEqual(withdrawnCitationEdges(null, 'withdrawn_claim_citation', signalId), [])
})
