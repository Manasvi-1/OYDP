import Link from 'next/link'
import { redirect } from 'next/navigation'
import { callPropertyApi } from '../../lib/api'
import { ownershipActionInboxQuery } from '../../lib/contract.mjs'
import { readSession } from '../../lib/session'
import { formatWhen } from '../components/format'
import { StatusPill } from '../components/status-pill'

export const dynamic = 'force-dynamic'

interface InboxItem {
  id: string
  property_id: string
  title: string
  body: string
  visible_status: string
  assignee_subject: string | null
  due_at: string | null
  due_timezone: string | null
  ownership_changed: boolean
  legal_effect: string
  notice: string
  created_at: string
}

export default async function OwnershipTasksInboxPage({
  searchParams,
}: {
  searchParams: Promise<{ status?: string; cursor?: string }>
}) {
  const session = await readSession()
  if (!session) redirect('/')
  const query = await searchParams
  const status = query.status === 'completed' || query.status === 'cancelled' || query.status === 'open'
    ? query.status
    : 'open'
  let error = ''
  let items: InboxItem[] = []
  let nextCursor: string | null = null
  try {
    const page = await callPropertyApi(
      session,
      ownershipActionInboxQuery(query.cursor, 'all', status),
    ) as { items: InboxItem[]; next_cursor: string | null; notice?: string }
    items = page.items
    nextCursor = page.next_cursor
  } catch (caught) {
    error = caught instanceof Error ? caught.message.slice(0, 300) : 'Property service unavailable'
  }

  return (
    <section>
      <div className="page-header">
        <div>
          <h1>Ownership tasks</h1>
          <p className="lede">
            Scoped inbox of tasks you created or were assigned. Completing a task never changes legal ownership or title.
          </p>
        </div>
      </div>
      <div className="meta">
        <Link className={status === 'open' ? 'primary' : 'secondary'} href="/tasks?status=open">Open</Link>
        <Link className={status === 'completed' ? 'primary' : 'secondary'} href="/tasks?status=completed">Completed</Link>
        <Link className={status === 'cancelled' ? 'primary' : 'secondary'} href="/tasks?status=cancelled">Cancelled</Link>
      </div>
      {error ? <p className="banner" role="alert">{error}</p> : null}
      {items.length ? (
        <div className="stack">
          {items.map((item) => (
            <article key={item.id} className="panel stack">
              <h2>{item.title}</h2>
              <p className="claim">{item.body}</p>
              <div className="meta">
                <StatusPill label={item.visible_status} />
                <StatusPill label={`Legal effect: ${item.legal_effect}`} tone="warn" />
                <StatusPill
                  label={item.ownership_changed ? 'Ownership changed' : 'Ownership unchanged'}
                  tone={item.ownership_changed ? 'danger' : 'ok'}
                />
                <Link href={`/properties/${item.property_id}?tab=tasks`}>Open property</Link>
                <span>{formatWhen(item.created_at)}</span>
                {item.assignee_subject ? <span>Assignee {item.assignee_subject}</span> : null}
                {item.due_at ? (
                  <span>
                    Due {formatWhen(item.due_at)}
                    {item.due_timezone ? ` (${item.due_timezone})` : ''}
                  </span>
                ) : null}
              </div>
              <p className="muted">{item.notice}</p>
            </article>
          ))}
          {nextCursor ? (
            <p>
              <Link
                className="secondary"
                href={`/tasks?status=${encodeURIComponent(status)}&cursor=${encodeURIComponent(nextCursor)}`}
              >
                Older tasks
              </Link>
            </p>
          ) : null}
        </div>
      ) : (
        <div className="empty-state">
          <h2>No tasks in this inbox filter</h2>
          <p className="muted">Open a property workspace and create an ownership-action task to populate this list.</p>
        </div>
      )}
    </section>
  )
}
