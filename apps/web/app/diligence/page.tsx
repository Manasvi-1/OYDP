import Link from 'next/link'
import { redirect } from 'next/navigation'
import { callPropertyApi } from '../../lib/api'
import { myInvitationsQuery, propertiesQuery, requestsQuery } from '../../lib/contract.mjs'
import { readSession } from '../../lib/session'
import { InvitationResponseForm } from './invitation-response-form'
import { formatWhen } from '../components/format'
import { StatusPill } from '../components/status-pill'

export const dynamic = 'force-dynamic'

type Inbox = {
  items: Array<{ id: string; invited_by: string; status: string; expires_at: string; permission_scope: string }>
  next_cursor: string | null
}

export default async function DiligencePage({ searchParams }: {
  searchParams: Promise<{ invitationCursor?: string }>
}) {
  const session = await readSession()
  if (!session) redirect('/')
  const query = await searchParams
  let inbox: Inbox | undefined
  let invitationError = ''
  try {
    inbox = await callPropertyApi(session, myInvitationsQuery(query.invitationCursor)) as Inbox
  } catch (caught) {
    invitationError = caught instanceof Error ? caught.message.slice(0, 300) : 'Invitations unavailable'
  }
  const pendingInvitations = inbox?.items.filter((item) => item.status === 'pending') ?? []
  let error = ''
  let properties: Array<{ id: string; label: string }> = []
  try {
    const page = await callPropertyApi(session, propertiesQuery()) as { items: Array<{ id: string; label: string }> }
    properties = page.items.slice(0, 10)
  } catch (caught) {
    error = caught instanceof Error ? caught.message.slice(0, 300) : 'Property service unavailable'
  }
  const rows: Array<{
    id: string
    title: string
    status: string
    propertyId: string
    propertyLabel: string
    created_at: string
  }> = []
  for (const property of properties) {
    try {
      const page = await callPropertyApi(session, requestsQuery(property.id)) as {
        items: Array<{ id: string; title: string; status: string; created_at: string }>
      }
      for (const request of page.items) {
        rows.push({
          id: request.id,
          title: request.title,
          status: request.status,
          propertyId: property.id,
          propertyLabel: property.label,
          created_at: request.created_at,
        })
      }
    } catch {
      // Skip properties whose diligence list is unavailable.
    }
  }
  return (
    <section>
      <div className="page-header">
        <div>
          <h1>Diligence</h1>
          <p className="lede">
            Workspace diligence requests aggregated from readable properties on the first discovery page.
            These are not legally binding transactions, offers, or payments.
          </p>
        </div>
      </div>
      <section className="panel stack" id="participant-invitations" aria-label="Invitations addressed to you">
        <h2>Invitations addressed to you</h2>
        {invitationError ? <p className="banner" role="alert">{invitationError}</p> : null}
        {inbox && !pendingInvitations.length ? <p>No pending invitations on this page.</p> : null}
        {pendingInvitations.map((item) => (
          <article key={item.id} className="card stack">
            <p>From {item.invited_by} · {item.permission_scope} access · Expires {formatWhen(item.expires_at)}</p>
            <InvitationResponseForm invitationId={item.id} />
          </article>
        ))}
        {inbox?.next_cursor ? (
          <Link href={`/diligence?invitationCursor=${encodeURIComponent(inbox.next_cursor)}#participant-invitations`}>More invitations</Link>
        ) : null}
      </section>
      {error ? <p className="banner" role="alert">{error}</p> : null}
      {rows.length ? (
        <div className="table-wrap">
          <table className="data">
            <thead>
              <tr>
                <th scope="col">Request</th>
                <th scope="col">Property</th>
                <th scope="col">Status</th>
                <th scope="col">Opened</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <tr key={row.id}>
                  <td><Link href={`/properties/${row.propertyId}?tab=diligence`}>{row.title}</Link></td>
                  <td>{row.propertyLabel}</td>
                  <td><StatusPill label={row.status} /></td>
                  <td>{formatWhen(row.created_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="empty-state">
          <h2>No diligence requests in the current sample</h2>
          <p className="muted">Open a property detail page to create a diligence request when MFA and write rights allow it.</p>
        </div>
      )}
    </section>
  )
}
