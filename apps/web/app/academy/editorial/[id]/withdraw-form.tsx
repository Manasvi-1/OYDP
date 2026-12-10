'use client'

import { useRouter } from 'next/navigation'
import { useState, useTransition } from 'react'
import { withdrawAcademyTrack } from '../../../actions'

export function WithdrawTrackForm({ trackId }: { trackId: string }) {
  const router = useRouter()
  const [pending, startTransition] = useTransition()
  const [error, setError] = useState('')

  return (
    <form
      className="stack"
      aria-label="Withdraw released academy track"
      onSubmit={(event) => {
        event.preventDefault()
        const data = new FormData(event.currentTarget)
        const reason = String(data.get('reason') || '').trim()
        setError('')
        startTransition(async () => {
          try {
            await withdrawAcademyTrack(trackId, reason)
            router.refresh()
          } catch (caught) {
            setError(caught instanceof Error ? caught.message.slice(0, 300) : 'Withdraw failed')
          }
        })
      }}
    >
      <label htmlFor={`withdraw-reason-${trackId}`}>Withdrawal reason</label>
      <textarea
        id={`withdraw-reason-${trackId}`}
        name="reason"
        required
        minLength={1}
        maxLength={500}
        rows={3}
        placeholder="Why this released track must leave the learner catalog"
      />
      <button type="submit" className="secondary" disabled={pending}>
        {pending ? 'Withdrawing…' : 'Withdraw track'}
      </button>
      {error ? <p className="banner" role="alert">{error}</p> : null}
    </form>
  )
}
