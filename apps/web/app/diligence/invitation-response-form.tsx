'use client'

import { useActionState, useEffect } from 'react'
import { respondToParticipantInvitation } from '../actions'

export function InvitationResponseForm({ invitationId }: { invitationId: string }) {
  const [state, action, pending] = useActionState(respondToParticipantInvitation.bind(null, invitationId), { location: '', error: '' })
  useEffect(() => {
    if (state.location) window.location.assign(state.location)
  }, [state.location])
  const disabled = pending || Boolean(state.location)
  return (
    <form className="stack" action={action}>
      <label>
        Invitation token
        <input name="invitation_token" type="password" required minLength={16} maxLength={128} autoComplete="off" />
      </label>
      <div className="actions">
        <button type="submit" name="decision" value="accept" disabled={disabled}>Accept invitation</button>
        <button type="submit" name="decision" value="reject" className="secondary" disabled={disabled}>Reject invitation</button>
      </div>
      {state.error ? <p className="banner" role="alert">{state.error}</p> : null}
    </form>
  )
}
