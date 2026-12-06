'use client'

import { useActionState } from 'react'
import { respondToParticipantInvitation } from '../actions'

export function InvitationResponseForm({ invitationId }: { invitationId: string }) {
  const [error, action, pending] = useActionState(respondToParticipantInvitation.bind(null, invitationId), '')
  return (
    <form className="stack" action={action}>
      <label>
        Invitation token
        <input name="invitation_token" type="password" required minLength={16} maxLength={128} autoComplete="off" />
      </label>
      <div className="actions">
        <button type="submit" name="decision" value="accept" disabled={pending}>Accept invitation</button>
        <button type="submit" name="decision" value="reject" className="secondary" disabled={pending}>Reject invitation</button>
      </div>
      {error ? <p className="banner" role="alert">{error}</p> : null}
    </form>
  )
}
