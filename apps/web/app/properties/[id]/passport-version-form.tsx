'use client'

import { useActionState, useEffect } from 'react'
import { createPassportVersion } from '../../actions'

export function PassportVersionForm({ propertyId }: { propertyId: string }) {
  const [state, action, pending] = useActionState(createPassportVersion.bind(null, propertyId), { created: false, error: '' })
  useEffect(() => {
    if (state.created) window.location.assign(`/properties/${propertyId}?tab=passport&notice=passport-version-recorded`)
  }, [propertyId, state.created])
  return (
    <form className="stack" action={action}>
      <button className="primary" type="submit" disabled={pending || state.created}>Record passport version</button>
      {state.error ? <p className="banner" role="alert">{state.error}</p> : null}
    </form>
  )
}
