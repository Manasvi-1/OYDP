import Link from 'next/link'
import { redirect } from 'next/navigation'
import { callPropertyApi } from '../../lib/api'
import { auditQuery, ownershipActionInboxQuery, propertiesQuery } from '../../lib/contract.mjs'
import { readSession } from '../../lib/session'
import { formatWhen } from '../components/format'
import { StatusPill } from '../components/status-pill'

export const dynamic = 'force-dynamic'

interface InboxTask {
  id: string
  property_id: string
  title: string
  status: string
  visible_status: string
  assignee_subject: string | null
  due_at: string | null
  due_timezone: string | null
  created_by: string
  created_at: string
  completion_note: string | null
  ownership_changed: boolean
  legal_effect: string
  notice: string
}

export default async function ActivityPage() {
  const session = await readSession()
  if (!session) redirect('/')
  let error = ''
  let properties: Array<{ id: string; label: string }> = []
  let inbox: InboxTask[] = []
  let inboxError = ''
  try {
    const page = await callPropertyApi(session, propertiesQuery()) as { items: Array<{ id: string; label: string }> }
    properties = page.items.slice(0, 8)
  } catch (caught) {
    error = caught instanceof Error ? caught.message.slice(0, 300) : 'Property service unavailable'
  }
  try {
    const page = await callPropertyApi(session, ownershipActionInboxQuery(undefined, 'all')) as {
      items: InboxTask[]
      notice: string
    }
    inbox = page.items
  } catch (caught) {
    inboxError = caught instanceof Error ? caught.message.slice(0, 300) : 'Ownership inbox unavailable'
  }
  const labelById = Object.fromEntries(properties.map((property) => [property.id, property.label]))
  const events: Array<{
    event_type: string
    actor_subject: string
    recorded_at: string
    delivered_at: string
    propertyId: string
    propertyLabel: string
  }> = []
  for (const property of properties) {
    try {
      const page = await callPropertyApi(session, auditQuery(property.id)) as {
        items: Array<{ event_type: string; actor_subject: string; recorded_at: string; delivered_at: string }>
      }
      for (const item of page.items.slice(0, 5)) {
        events.push({ ...item, propertyId: property.id, propertyLabel: property.label })
      }
    } catch {
      // Skip unavailable audit pages.
    }
  }
  events.sort((a, b) => Date.parse(b.recorded_at) - Date.parse(a.recorded_at))
  return (
    <section>
      <div className="page-header">
        <div>
          <h1>Activity</h1>
          <p className="lede">
            Scoped ownership-action inbox plus delivered audit events from readable properties.
            Tasks never change legal ownership. Local outbox delivery is not an immutable archival service.
          </p>
        </div>
      </div>

      <div className="panel stack" style={{ marginBottom: '1.5rem' }}>
        <h2>Ownership action inbox</h2>
        <p className="muted">
          Tasks you created or were assigned, limited to properties you can still read.
          Completion evidence stays workspace tracking only.
        </p>
        {inboxError ? <p className="banner" role="alert">{inboxError}</p> : null}
        {inbox.length ? (
          <div className="stack">
            {inbox.map((task) => (
              <article key={task.id} className="card stack">
                <h3>{task.title}</h3>
                <div className="meta">
                  <StatusPill label={task.status} />
                  <StatusPill label={`Visible: ${task.visible_status}`} />
                  <StatusPill label={`Legal effect: ${task.legal_effect}`} tone="warn" />
                  <StatusPill
                    label={task.ownership_changed ? 'Ownership changed' : 'Ownership unchanged'}
                    tone={task.ownership_changed ? 'danger' : 'ok'}
                  />
                  <Link href={`/properties/${task.property_id}?tab=tasks`}>
                    {labelById[task.property_id] || task.property_id}
                  </Link>
                  <span>Created by {task.created_by}</span>
                  {task.assignee_subject ? <span>Assignee {task.assignee_subject}</span> : null}
                  {task.due_at ? <span>Due {formatWhen(task.due_at)}</span> : null}
                  {task.due_timezone ? <span>TZ {task.due_timezone}</span> : null}
                  <span>{formatWhen(task.created_at)}</span>
                </div>
                {task.completion_note ? <p className="claim">{task.completion_note}</p> : null}
                <p className="muted">{task.notice}</p>
              </article>
            ))}
          </div>
        ) : (
          <p className="muted">No assigned or created ownership-action tasks in this tenant scope.</p>
        )}
      </div>

      {error ? <p className="banner" role="alert">{error}</p> : null}
      {events.length ? (
        <div className="panel">
          <h2>Delivered audit sample</h2>
          <div className="timeline">
            {events.map((event, index) => (
              <article key={`${event.propertyId}-${event.event_type}-${event.recorded_at}-${index}`} className="timeline-item">
                <div>
                  <div className="mono">{formatWhen(event.recorded_at)}</div>
                  <div className="muted">Delivered {formatWhen(event.delivered_at)}</div>
                </div>
                <div>
                  <strong>{event.event_type}</strong>
                  <div className="meta">
                    <Link href={`/properties/${event.propertyId}?tab=audit`}>{event.propertyLabel}</Link>
                    <span>Actor {event.actor_subject}</span>
                    <StatusPill label="Delivered locally" tone="info" />
                  </div>
                </div>
              </article>
            ))}
          </div>
        </div>
      ) : (
        <div className="empty-state">
          <h2>No delivered audit events in the current sample</h2>
          <p className="muted">Create or update a property to enqueue audit ledger rows.</p>
        </div>
      )}
    </section>
  )
}
