'use client'

import { useRouter } from 'next/navigation'
import type { ReactNode } from 'react'

/**
 * Server actions that redirect() onto the same property page can leave the
 * App Router transition pending under `next start`. Run the action, then
 * navigate from the client so the new RSC payload replaces the tab.
 */
export function RefreshForm({
  action,
  next,
  children,
  className,
  encType,
}: {
  action: (formData: FormData) => Promise<void>
  next: string
  children: ReactNode
  className?: string
  encType?: string
}) {
  const router = useRouter()
  return (
    <form
      className={className}
      encType={encType}
      action={async (formData) => {
        await action(formData)
        router.replace(next)
        router.refresh()
      }}
    >
      {children}
    </form>
  )
}
