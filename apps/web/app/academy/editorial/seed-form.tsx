'use client'

import { useRouter } from 'next/navigation'
import { useState, useTransition } from 'react'
import { seedAcademyTracks } from '../../actions'

export function SeedAcademyForm() {
  const router = useRouter()
  const [pending, startTransition] = useTransition()
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')

  return (
    <form
      aria-label="Seed five introductory academy tracks"
      onSubmit={(event) => {
        event.preventDefault()
        setMessage('')
        setError('')
        startTransition(async () => {
          try {
            const result = await seedAcademyTracks()
            setMessage(
              result.seeded
                ? `Seeded ${result.track_count} tracks, ${result.lesson_count} lessons, ${result.exercise_count} exercises.`
                : `Tracks already present (${result.track_count}).`,
            )
            router.refresh()
          } catch (caught) {
            setError(caught instanceof Error ? caught.message.slice(0, 300) : 'Seed failed')
          }
        })
      }}
    >
      <button type="submit" className="secondary" disabled={pending}>
        {pending ? 'Seeding…' : 'Seed five starter tracks'}
      </button>
      {message ? <p className="muted" role="status">{message}</p> : null}
      {error ? <p className="banner" role="alert">{error}</p> : null}
    </form>
  )
}
