'use client'

import Link from 'next/link'
import { useActionState, useEffect } from 'react'
import { createProperty } from '../../actions'

export function CreatePropertyForm() {
  const [state, action, pending] = useActionState(createProperty, { location: '', error: '' })
  useEffect(() => {
    if (state.location) window.location.assign(state.location)
  }, [state.location])
  return (
    <form className="panel stack form-narrow" action={action}>
      <label>
        Label
        <input name="label" required maxLength={200} autoComplete="off" />
      </label>
      <label>
        Jurisdiction
        <input name="jurisdiction" required maxLength={100} autoComplete="off" placeholder="Example: Bengaluru Urban" />
      </label>
      {state.error ? <p className="banner" role="alert">{state.error}</p> : null}
      <div className="actions">
        <button className="primary" type="submit" disabled={pending || Boolean(state.location)}>Save candidate</button>
        <Link className="secondary" href="/properties">Cancel</Link>
      </div>
    </form>
  )
}
