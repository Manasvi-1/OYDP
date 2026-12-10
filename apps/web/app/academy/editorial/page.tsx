import Link from 'next/link'
import { redirect } from 'next/navigation'
import { callPropertyApi } from '../../../lib/api'
import { academyEditorialTracksQuery } from '../../../lib/contract.mjs'
import { readSession } from '../../../lib/session'
import { StatusPill } from '../../components/status-pill'
import { SeedAcademyForm } from './seed-form'

export const dynamic = 'force-dynamic'

type Track = {
  id: string
  slug: string
  title: string
  summary: string
  learning_outcomes: string[]
  locale: string
  status: string
  reviewer_subject: string | null
  version_number: number
  accessibility_label: string
}

export default async function AcademyPage() {
  const session = await readSession()
  if (!session) redirect('/')
  let error = ''
  let notice = ''
  let tracks: Track[] = []
  try {
    const page = await callPropertyApi(session, academyEditorialTracksQuery()) as {
      items: Track[]
      notice?: string
    }
    tracks = page.items
    notice = page.notice || ''
  } catch (caught) {
    error = caught instanceof Error ? caught.message.slice(0, 300) : 'Academy service unavailable'
  }
  return (
    <section aria-labelledby="academy-heading">
      <div className="page-header">
        <div>
          <h1 id="academy-heading">Real Estate Academy</h1>
          <p className="lede">
            Five introductory tracks with source-dated lessons, reviewer-gated release, locale tags,
            and synthetic deal exercises. Content is educational only and never accredited.
          </p>
        </div>
        <div className="page-actions">
          <SeedAcademyForm />
        </div>
      </div>
      <p className="disclosure" role="note">
        OYDP academy content is not accredited education, not a professional license, and not a government course.
        Completion here never implies title verification, investment returns, or statutory approval.
      </p>
      {notice ? <p className="notice" role="status">{notice}</p> : null}
      {error ? <p className="banner" role="alert">{error}</p> : null}
      {tracks.length ? (
        <div className="engine-grid" role="list">
          {tracks.map((track) => (
            <article key={track.id} className="panel stack" role="listitem" aria-label={track.accessibility_label}>
              <div className="meta">
                <span className="mono">{track.slug}</span>
                <StatusPill label={track.status} tone={track.status === 'released' ? 'ok' : 'info'} />
              </div>
              <h2>
                <Link href={`/academy/editorial/${track.id}`}>{track.title}</Link>
              </h2>
              <p className="muted">{track.summary}</p>
              <p className="muted">Locale {track.locale} · v{track.version_number}
                {track.reviewer_subject ? ` · Reviewer ${track.reviewer_subject}` : ''}
              </p>
              <h3 className="sr-only">Learning outcomes</h3>
              <ul>
                {track.learning_outcomes.map((outcome) => (
                  <li key={outcome}>{outcome}</li>
                ))}
              </ul>
              <p><Link className="secondary" href={`/academy/editorial/${track.id}`}>Open track</Link></p>
            </article>
          ))}
        </div>
      ) : (
        <div className="empty-state">
          <h2>No academy tracks for this tenant yet</h2>
          <p className="muted">
            A tenant owner can seed the five introductory tracks. Seeded lessons cite blueprint sources
            such as S03, S07, and S10 and stay clearly non-accredited.
          </p>
        </div>
      )}
    </section>
  )
}
