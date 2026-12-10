'use client'

import { useActionState, type ReactNode } from 'react'
import { createPassportShare } from '../../actions'

export function PassportShareForm({ propertyId, children }: { propertyId: string; children: ReactNode }) {
  const [state, action, pending] = useActionState(createPassportShare.bind(null, propertyId), null)
  return (
    <form action={action} className="stack">
      {children}
      <button className="primary" type="submit" disabled={pending}>
        {pending ? 'Creating share…' : 'Create selective share'}
      </button>
      {state && 'error' in state ? <p role="alert">{state.error}</p> : null}
      {state && 'retrievalToken' in state && !pending ? (
        <div className="banner stack" role="status">
          <p>Give these credentials to the named recipient. Copy the token now because it appears only here.</p>
          <label>Share ID <input value={state.shareId} readOnly /></label>
          <label>Retrieval token <input value={state.retrievalToken} readOnly autoComplete="off" /></label>
        </div>
      ) : null}
    </form>
  )
}
