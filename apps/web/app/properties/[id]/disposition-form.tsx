'use client'

import { useFormStatus } from 'react-dom'
import { recordEvidenceConflictDisposition } from '../../actions'
import {
  dispositionActionLabels,
  dispositionUiCopy,
  visibleDispositionOutcomes,
} from '../../../lib/disposition.mjs'

function SubmitDispositionButton() {
  const { pending } = useFormStatus()
  return (
    <button className="secondary" type="submit" disabled={pending} aria-busy={pending}>
      {pending ? dispositionUiCopy('loading') : 'Submit disposition'}
    </button>
  )
}

export function DispositionForm({
  propertyId,
  signalKind,
  signalId,
}: {
  propertyId: string
  signalKind: string
  signalId: string
}) {
  const labels = dispositionActionLabels() as Record<string, string>
  const outcomes = visibleDispositionOutcomes() as string[]
  return (
    <form className="stack" action={recordEvidenceConflictDisposition.bind(null, propertyId)}>
      <input type="hidden" name="signalKind" value={signalKind} />
      <input type="hidden" name="signalId" value={signalId} />
      <h4 className="section-title">Record disposition</h4>
      <p className="muted">{dispositionUiCopy('idle')}</p>
      <p className="muted">
        Writer role with fresh MFA is required by the API. Only note or keep-unresolved is allowed.
        The conflict stays unresolved.
      </p>
      <label>
        Outcome
        <select name="outcome" required defaultValue="noted" aria-label={`Disposition outcome for ${signalKind}`}>
          {outcomes.map((outcome) => (
            <option key={outcome} value={outcome}>{labels[outcome] ?? outcome}</option>
          ))}
        </select>
      </label>
      <label>
        Reason
        <textarea
          name="reason"
          required
          maxLength={500}
          aria-label={`Disposition reason for ${signalKind}`}
        />
      </label>
      <SubmitDispositionButton />
    </form>
  )
}
