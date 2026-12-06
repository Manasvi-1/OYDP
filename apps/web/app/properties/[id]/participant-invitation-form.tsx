'use client'

import { useActionState } from 'react'
import { createParticipantInvitation } from '../../actions'

export function ParticipantInvitationForm({ propertyId, expiresAt }: { propertyId: string; expiresAt: string }) {
  const [state, action, pending] = useActionState(createParticipantInvitation.bind(null, propertyId), { token: '', error: '' })
  return (
    <form className="panel stack" action={action}>
      <h2>Invite participant</h2>
      <p className="muted">Invitee must already be a tenant member. MFA required. Token is hashed at rest.</p>
      <label>
        Invitee subject
        <input name="invitee_subject" required maxLength={255} autoComplete="off" aria-label="Invitee subject" />
      </label>
      <label>
        Expires at
        <input name="expires_at" type="datetime-local" required defaultValue={expiresAt} aria-label="Invitation expiry" />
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
      <button type="submit" disabled={pending}>Create invitation</button>
      {state.error ? <p className="banner" role="alert">{state.error}</p> : null}
      {state.token && !pending ? (
        <p className="banner" role="status">Copy the one-time invitation token now. <code data-testid="invitation-token">{state.token}</code></p>
      ) : null}
    </form>
  )
}
