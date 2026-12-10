import Link from 'next/link'
import { redirect } from 'next/navigation'
import { callPropertyApi } from '../../lib/api'
import { propertyCandidatesQuery, UUID } from '../../lib/contract.mjs'
import { readSession } from '../../lib/session'
import { formatWhen } from '../components/format'
import { StatusPill } from '../components/status-pill'

export const dynamic = 'force-dynamic'

interface CandidateHit {
  property_id: string
  label: string
  jurisdiction: string
  identifier_id: string
  scheme: string
  identifier_value: string
  jurisdiction_tag: string
  identifier_status: string
  identifier_version: number
  identifier_recorded_at: string
  peer_property_count: number
  ambiguous: boolean
  missing_current_identifier: boolean
  open_dedup_candidate_id: string | null
  title_verified: boolean
}

export default async function SearchPage({
  searchParams,
}: {
  searchParams?: Promise<Record<string, string | string[] | undefined>>
}) {
  const session = await readSession()
  if (!session) redirect('/')
  const params = (await searchParams) ?? {}
  const scheme = typeof params.scheme === 'string' ? params.scheme : 'survey'
  const value = typeof params.value === 'string' ? params.value : ''
  const jurisdiction = typeof params.jurisdiction === 'string' ? params.jurisdiction : ''
  const cursor = typeof params.cursor === 'string' ? params.cursor : undefined
  const error = typeof params.error === 'string' ? params.error : ''

  let items: CandidateHit[] = []
  let nextCursor: string | null = null
  let notice = ''
  let searchError = ''

  if (value.trim() && jurisdiction.trim()) {
    try {
      const page = await callPropertyApi(
        session,
        propertyCandidatesQuery(scheme, value, jurisdiction, cursor),
      ) as {
        items: CandidateHit[]
        notice?: string
        next_cursor: string | null
      }
      items = page.items
      nextCursor = page.next_cursor
      notice = page.notice ?? ''
    } catch (caught) {
      searchError = caught instanceof Error ? caught.message.slice(0, 300) : 'Search unavailable'
    }
  }

  return (
    <div className="page stack">
      <header className="page-header">
        <h1>Property candidate search</h1>
        <p className="muted">
          Search same-tenant records by jurisdiction-tagged identifiers. Results are not title verification.
          Automatic geographic scope is blocked pending BB-06; supply the jurisdiction tag on every search.
        </p>
      </header>
      {error ? <p className="banner">{error}</p> : null}
      {searchError ? <p className="banner">{searchError}</p> : null}
      {notice ? <p className="muted">{notice}</p> : null}
      <form className="panel stack" method="get" action="/search">
        <h2>Search by identifier</h2>
        <label>
          Scheme
          <select name="scheme" defaultValue={scheme}>
            <option value="internal">Internal</option>
            <option value="survey">Survey</option>
            <option value="municipal">Municipal</option>
            <option value="khata">Khata</option>
          </select>
        </label>
        <label>
          Identifier value
          <input name="value" required maxLength={120} defaultValue={value} autoComplete="off" />
        </label>
        <label>
          Jurisdiction tag
          <input name="jurisdiction" required maxLength={100} defaultValue={jurisdiction} autoComplete="off" />
        </label>
        <button className="primary" type="submit">Search candidates</button>
      </form>
      <section className="panel stack">
        <h2>Matches</h2>
        {!value.trim() || !jurisdiction.trim() ? (
          <p className="muted">Enter an identifier value and jurisdiction tag to search.</p>
        ) : null}
        <div className="grid">
          {items.length ? items.map((item) => (
            <article key={`${item.property_id}-${item.identifier_id}`} className="card">
              <p>
                <Link href={`/properties/${item.property_id}?tab=identity`}>{item.label}</Link>
              </p>
              <p className="muted">
                {item.scheme}: {item.identifier_value} · tag {item.jurisdiction_tag}
              </p>
              <div className="meta">
                <StatusPill label={item.identifier_status} />
                <span>Peers {item.peer_property_count}</span>
                {item.ambiguous ? <span>Ambiguous match</span> : null}
                <span>{formatWhen(item.identifier_recorded_at)}</span>
              </div>
              {item.open_dedup_candidate_id && UUID.test(item.open_dedup_candidate_id) ? (
                <p>
                  <Link href={`/dedup?candidate=${item.open_dedup_candidate_id}`}>Open dedup candidate</Link>
                </p>
              ) : null}
            </article>
          )) : value.trim() && jurisdiction.trim() && !searchError ? (
            <p className="muted">No matching identifiers in this tenant.</p>
          ) : null}
        </div>
        {nextCursor ? (
          <Link
            className="secondary"
            href={{
              pathname: '/search',
              query: { scheme, value, jurisdiction, cursor: nextCursor },
            }}
          >
            More matching candidates
          </Link>
        ) : null}
      </section>
    </div>
  )
}