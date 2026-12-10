'use client'

import { useEffect, useState } from 'react'
import { useFormStatus } from 'react-dom'

export function SaveCandidateButton() {
  const [ready, setReady] = useState(false)
  const { pending } = useFormStatus()
  useEffect(() => { setReady(true) }, [])

  return (
    <button className="primary" type="submit" disabled={!ready || pending}>
      {pending ? 'Saving…' : 'Save candidate'}
    </button>
  )
}
