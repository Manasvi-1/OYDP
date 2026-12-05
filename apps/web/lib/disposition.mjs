const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i

export const DISPOSITION_OUTCOMES = Object.freeze(['noted', 'kept_unresolved'])

export const DISPOSITION_SIGNAL_KINDS = Object.freeze([
  'identifier_conflict',
  'withdrawn_claim_citation',
  'withdrawn_document_citation',
  'withdrawn_review_citation',
])

/** Outcomes the web must never offer. Authorization and clearing stay on the API. */
export const FORBIDDEN_DISPOSITION_OUTCOMES = Object.freeze([
  'resolved',
  'cleared',
  'verified',
  'title',
  'merged',
  'superseded',
  'adjudicated',
  'ownership_confirmed',
])

export const DISPOSITION_NOTICE =
  'Human evidence-conflict disposition only. Not a title certificate; does not verify claims; does not clear identifier conflict status; does not merge properties.'

export const DISPOSITION_SUCCESS_NOTICE =
  'Disposition recorded. The conflict signal stays unresolved. This is not title verification or property merge.'

export const DISPOSITION_UI_STATES = Object.freeze({
  idle: 'Choose noted or kept unresolved. The conflict signal stays unresolved either way.',
  loading: 'Recording disposition…',
  success: DISPOSITION_SUCCESS_NOTICE,
  validation: 'Check the outcome and reason, then try again.',
  permission: 'This session cannot record a disposition. Writer access with fresh MFA is required.',
  server: 'The property service could not record that disposition.',
})

/**
 * @param {string} error
 * @returns {{ ok: false, error: string }}
 */
function fail(error) {
  return { ok: false, error }
}

export function isDispositionOutcome(value) {
  return DISPOSITION_OUTCOMES.includes(String(value ?? ''))
}

export function isDispositionSignalKind(value) {
  return DISPOSITION_SIGNAL_KINDS.includes(String(value ?? ''))
}

export function dispositionActionsVisible(signalKind) {
  return isDispositionSignalKind(signalKind)
}

export function visibleDispositionOutcomes() {
  return [...DISPOSITION_OUTCOMES]
}

/**
 * @param {{ signalKind?: unknown, signalId?: unknown, outcome?: unknown, reason?: unknown }} input
 * @returns {{ ok: true, body: { signal_kind: string, signal_id: string, outcome: string, reason: string } } | { ok: false, error: string }}
 */
export function parseDispositionInput(input) {
  const signalKind = String(input?.signalKind ?? '').trim()
  const signalId = String(input?.signalId ?? '').trim().toLowerCase()
  const outcome = String(input?.outcome ?? '').trim()
  const reason = String(input?.reason ?? '').trim()

  if (!isDispositionSignalKind(signalKind)) {
    return fail('Signal kind is not eligible for a disposition')
  }
  if (!UUID.test(signalId)) {
    return fail('Signal ID must be a UUID')
  }
  if (FORBIDDEN_DISPOSITION_OUTCOMES.includes(outcome)) {
    return fail('That disposition would assert resolution or title and is not allowed')
  }
  if (!isDispositionOutcome(outcome)) {
    return fail('Disposition outcome must be noted or kept_unresolved')
  }
  if (reason.length < 1 || reason.length > 500) {
    return fail('Reason must be between 1 and 500 characters')
  }
  return {
    ok: true,
    body: {
      signal_kind: signalKind,
      signal_id: signalId,
      outcome,
      reason,
    },
  }
}

export function dispositionsForSignal(dispositions, signalKind, signalId) {
  if (!Array.isArray(dispositions) || !isDispositionSignalKind(signalKind) || !UUID.test(String(signalId ?? ''))) {
    return []
  }
  const id = String(signalId).toLowerCase()
  return dispositions.filter(
    (row) => row
      && row.signal_kind === signalKind
      && String(row.signal_id ?? '').toLowerCase() === id,
  )
}

/** Dispositions never clear signals in this workspace. */
export function signalRemainsUnresolvedAfterDisposition() {
  return true
}

export function dispositionActionLabels() {
  return {
    noted: 'Note without resolving',
    kept_unresolved: 'Keep unresolved',
  }
}

/** Visual tone for recorded outcomes. Neither tone means the conflict is cleared. */
export function dispositionOutcomeTone(outcome) {
  if (outcome === 'kept_unresolved') return 'warn'
  if (outcome === 'noted') return 'info'
  return 'planned'
}

/**
 * Map API/bounce errors into UI states without inventing legal meaning.
 * @param {number | null | undefined} status
 * @param {string | null | undefined} message
 * @returns {'validation' | 'permission' | 'server'}
 */
export function classifyDispositionUiError(status, message) {
  const text = String(message ?? '').toLowerCase()
  if (status === 401 || status === 403 || /cannot perform|mfa|forbidden|writer|permission/.test(text)) {
    return 'permission'
  }
  if (status === 422 || /invalid|reason|outcome|uuid|eligible|not allowed/.test(text)) {
    return 'validation'
  }
  return 'server'
}

export function dispositionUiCopy(state) {
  return DISPOSITION_UI_STATES[state] ?? DISPOSITION_UI_STATES.idle
}

/**
 * Sort disposition history newest-first without mutating the input.
 * @param {unknown} rows
 */
export function sortDispositionHistory(rows) {
  if (!Array.isArray(rows)) return []
  return [...rows].filter(Boolean).sort((a, b) => {
    const at = String(a?.recorded_at ?? '')
    const bt = String(b?.recorded_at ?? '')
    if (at !== bt) return bt.localeCompare(at)
    return String(b?.id ?? '').localeCompare(String(a?.id ?? ''))
  })
}

/**
 * Signal still shows as unresolved even when dispositions exist.
 * @param {unknown[]} matched
 */
export function signalHasRecordedDisposition(matched) {
  return Array.isArray(matched) && matched.length > 0
}

/**
 * Pull cited source edges for a withdrawn-citation signal from the read-only graph.
 * Does not invent withdrawn status; only surfaces existing edges.
 * @param {unknown} edges
 * @param {string} signalKind
 * @param {string} signalId
 */
export function withdrawnCitationEdges(edges, signalKind, signalId) {
  if (!Array.isArray(edges) || !UUID.test(String(signalId ?? ''))) return []
  const id = String(signalId).toLowerCase()
  /** @type {Record<string, string>} */
  const fromKindBySignal = {
    withdrawn_claim_citation: 'claim',
    withdrawn_document_citation: 'document',
    withdrawn_review_citation: 'review',
  }
  const fromKind = fromKindBySignal[String(signalKind ?? '')]
  if (!fromKind) return []
  return edges.filter(
    (edge) => edge
      && edge.from_kind === fromKind
      && String(edge.from_id ?? '').toLowerCase() === id
      && edge.to_kind === 'source'
      && (edge.relation === 'cites_source' || edge.relation === 'attributed_to_source'),
  )
}

export function signalKindLabel(signalKind) {
  /** @type {Record<string, string>} */
  const labels = {
    identifier_conflict: 'Identifier conflict',
    withdrawn_claim_citation: 'Claim citing withdrawn source',
    withdrawn_document_citation: 'Document citing withdrawn source',
    withdrawn_review_citation: 'Review citing withdrawn source',
  }
  return labels[String(signalKind ?? '')] ?? String(signalKind ?? 'signal')
}
