export const SESSION_COOKIE: string
export const UUID: RegExp

export interface SessionInput {
  apiBase?: string
  tenantId?: string
  accessToken?: string
}

export interface WorkspaceSession {
  tenantId: string
  accessToken: string
  exp?: number
}

export interface SessionClock {
  key?: string
  now: number
}

export type SessionResult =
  | { ok: true; session: WorkspaceSession }
  | { ok: false; error: string }

export function sessionKeyBytes(key: string | undefined): Buffer | null
export function sealJson(payload: object, key: string | undefined, aad: string): string
export function openJson(value: string | undefined, key: string | undefined, aad: string): Record<string, unknown> | null
export function parseSessionInput(input: SessionInput): SessionResult
export function encodeSession(session: WorkspaceSession, options: SessionClock): string
export function decodeSession(value: string | undefined, options: SessionClock): WorkspaceSession | null
export function messageFromApi(status: number, payload: unknown): string
export function propertiesQuery(cursor?: string): string
export function correctionsQuery(propertyId: string, cursor?: string): string
export function claimsQuery(propertyId: string, cursor?: string): string
export function identifiersQuery(propertyId: string, cursor?: string): string
export function reviewsQuery(propertyId: string, cursor?: string): string
export function documentsQuery(propertyId: string, cursor?: string): string
export function auditQuery(propertyId: string, cursor?: string): string
export function evidenceGraphQuery(propertyId: string): string
export function evidenceConflictsQuery(propertyId: string): string
export function evidenceConflictDispositionsQuery(propertyId: string, cursor?: string): string
export function dedupCandidatesQuery(cursor?: string): string
export function dedupCandidateQuery(candidateId: string): string
export function dedupReviewsQuery(candidateId: string, cursor?: string): string
export function propertyCandidatesQuery(
  scheme: string,
  value: string,
  jurisdiction: string,
  cursor?: string,
): string
export function correctionRequestsQuery(propertyId: string, cursor?: string): string
export function correctionRequestDecisionPath(propertyId: string, requestId: string): string
export function sourcesQuery(cursor?: string): string
export function requestsQuery(propertyId: string, cursor?: string): string
export function notesQuery(propertyId: string, requestId: string, cursor?: string): string
export function passportVersionsQuery(propertyId: string, cursor?: string): string
export function passportVersionQuery(propertyId: string, versionId: string): string
export function passportTimelineQuery(propertyId: string): string
export function passportSharesQuery(propertyId: string, cursor?: string): string
export function passportLifecycleQuery(propertyId: string, cursor?: string): string
export function passportNotificationsQuery(cursor?: string): string
export function ownershipActionsQuery(propertyId: string, cursor?: string): string
export function ownershipActionInboxQuery(
  cursor?: string,
  scope?: 'assigned' | 'created' | 'all',
  status?: 'open' | 'completed' | 'cancelled',
): string
export function invitationsQuery(propertyId: string, cursor?: string): string
export function myInvitationsQuery(cursor?: string): string
export function evidenceRequestsQuery(propertyId: string, cursor?: string): string
export function evidenceRequestHistoryQuery(propertyId: string, requestId: string): string
export function transactionCasesQuery(propertyId: string, cursor?: string): string
export function academyTracksQuery(): string
export function academyProgressQuery(trackId: string): string
export function academyLessonsQuery(trackId: string): string
export function academyLessonQuery(trackId: string, lessonId: string): string
export function academyQuizQuery(trackId: string): string
export function academyExerciseQuery(trackId: string): string
export function academyCertificatesQuery(trackId: string): string

export function academyEditorialTracksQuery(cursor?: string): string
export function academyTrackQuery(trackId: string): string
