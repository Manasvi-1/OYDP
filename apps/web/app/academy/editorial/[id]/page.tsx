import Link from 'next/link'
import { notFound, redirect } from 'next/navigation'
import { callPropertyApi, ApiError } from '../../../../lib/api'
import { academyTrackQuery } from '../../../../lib/contract.mjs'
import { readSession } from '../../../../lib/session'
import { formatWhen } from '../../../components/format'
import { StatusPill } from '../../../components/status-pill'
import { WithdrawTrackForm } from './withdraw-form'

export const dynamic = 'force-dynamic'

type Lesson = {
  id: string
  title: string
  body: string
  source_refs: string[]
  source_notes: string
  locale: string
  version_number: number
  status: string
  reviewer_subject: string | null
  accessibility_summary: string
}

type Exercise = {
  id: string
  title: string
  scenario_summary: string
  prompts: string[]
  learning_check: string
  locale: string
  status: string
  accessibility_label: string
  synthetic_property_label: string
  synthetic_jurisdiction: string
  is_synthetic: boolean
}

type Track = {
  id: string
  title: string
  summary: string
  learning_outcomes: string[]
  locale: string
  status: string
  reviewer_subject: string | null
  reviewed_at: string | null
  released_at: string | null
  withdrawn_at: string | null
  withdrawal_reason: string | null
  version_number: number
  accessibility_label: string
  notice: string
}

export default async function AcademyTrackPage({ params }: { params: Promise<{ id: string }> }) {
  const session = await readSession()
  if (!session) redirect('/')
  const { id } = await params
  let error = ''
  let track: Track | null = null
  let lessons: Lesson[] = []
  let exercises: Exercise[] = []
  try {
    const detail = await callPropertyApi(session, academyTrackQuery(id)) as {
      track: Track
      lessons: Lesson[]
      exercises: Exercise[]
      notice: string
    }
    track = detail.track
    lessons = detail.lessons
    exercises = detail.exercises
  } catch (caught) {
    if (caught instanceof ApiError && caught.status === 404) notFound()
    error = caught instanceof Error ? caught.message.slice(0, 300) : 'Academy service unavailable'
  }
  if (!track) {
    return (
      <section>
        <p className="banner" role="alert">{error || 'Track unavailable'}</p>
        <p><Link href="/academy/editorial">Back to academy</Link></p>
      </section>
    )
  }
  return (
    <section aria-labelledby="track-heading">
      <p><Link href="/academy/editorial">Back to academy</Link></p>
      <div className="page-header">
        <div>
          <h1 id="track-heading">{track.title}</h1>
          <p className="lede">{track.summary}</p>
        </div>
        <div className="page-actions">
          <StatusPill label={track.status} tone={track.status === 'released' ? 'ok' : 'info'} />
        </div>
      </div>
      <p className="disclosure" role="note">{track.notice}</p>
      <div className="panel stack" aria-label={track.accessibility_label}>
        <p className="muted">
          Locale {track.locale} · Version {track.version_number}
          {track.reviewer_subject ? ` · Reviewer ${track.reviewer_subject}` : ''}
          {track.reviewed_at ? ` · Reviewed ${formatWhen(track.reviewed_at)}` : ''}
          {track.released_at ? ` · Released ${formatWhen(track.released_at)}` : ''}
        </p>
        {track.withdrawn_at ? (
          <p className="banner" role="status">
            Withdrawn {formatWhen(track.withdrawn_at)}: {track.withdrawal_reason}
          </p>
        ) : null}
        <h2>Learning outcomes</h2>
        <ul>
          {track.learning_outcomes.map((outcome) => (
            <li key={outcome}>{outcome}</li>
          ))}
        </ul>
        {track.status === 'released' ? <WithdrawTrackForm trackId={track.id} /> : null}
      </div>

      <h2 id="lessons-heading">Versioned lessons</h2>
      <div className="stack" role="list" aria-labelledby="lessons-heading">
        {lessons.map((lesson) => (
          <article key={lesson.id} className="panel stack" role="listitem" aria-label={lesson.accessibility_summary}>
            <div className="meta">
              <StatusPill label={lesson.status} />
              <span className="mono">v{lesson.version_number}</span>
            </div>
            <h3>{lesson.title}</h3>
            <p>{lesson.body}</p>
            <p className="muted">Sources: {lesson.source_refs.join(', ')}</p>
            <p className="muted">{lesson.source_notes}</p>
            <p className="muted">Locale {lesson.locale}
              {lesson.reviewer_subject ? ` · Reviewer ${lesson.reviewer_subject}` : ''}
            </p>
          </article>
        ))}
      </div>

      <h2 id="exercises-heading">Synthetic deal exercises</h2>
      <div className="stack" role="list" aria-labelledby="exercises-heading">
        {exercises.map((exercise) => (
          <article key={exercise.id} className="panel stack" role="listitem" aria-label={exercise.accessibility_label}>
            <div className="meta">
              <StatusPill label={exercise.status} />
              <span className="mono">{exercise.is_synthetic ? 'synthetic' : 'invalid'}</span>
            </div>
            <h3>{exercise.title}</h3>
            <p>{exercise.scenario_summary}</p>
            <p className="muted">
              {exercise.synthetic_property_label} · {exercise.synthetic_jurisdiction} · Locale {exercise.locale}
            </p>
            <h4>Prompts</h4>
            <ol>
              {exercise.prompts.map((prompt) => (
                <li key={prompt}>{prompt}</li>
              ))}
            </ol>
            <p><strong>Learning check:</strong> {exercise.learning_check}</p>
          </article>
        ))}
      </div>
    </section>
  )
}
