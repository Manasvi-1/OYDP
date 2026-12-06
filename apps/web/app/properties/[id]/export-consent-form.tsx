'use client'

import { useActionState } from 'react'
import { updateExportConsent } from '../../actions'

export function ExportConsentForm({ propertyId }: { propertyId: string }) {
  const [state, action, pending] = useActionState(updateExportConsent.bind(null, propertyId), { notice: '', error: '' })
  return (
    <form className="stack" action={action}>
      <button className="primary" type="submit" name="consent" value="grant" disabled={pending}>Allow packet export</button>
      <button className="secondary" type="submit" name="consent" value="revoke" disabled={pending}>Revoke export consent</button>
      {state.notice && !pending ? <p className="banner" role="status">{state.notice}</p> : null}
      {state.error ? <p className="banner" role="alert">{state.error}</p> : null}
    </form>
  )
}
