'use client'

import { useActionState } from 'react'
import { requestDocumentScan } from '../../actions'

export function DocumentScanForm({ propertyId, documentId }: { propertyId: string; documentId: string }) {
  const [error, action, pending] = useActionState(requestDocumentScan.bind(null, propertyId, documentId), null)
  return (
    <form action={action} className="stack">
      <button type="submit" disabled={pending}>{pending ? 'Requesting scan…' : 'Request malware scan'}</button>
      {error ? <p className="banner" role="alert">{error}</p> : null}
    </form>
  )
}
