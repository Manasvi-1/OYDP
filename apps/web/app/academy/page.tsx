import Link from 'next/link'
import { redirect } from 'next/navigation'
import { callPropertyApi } from '../../lib/api'
import {
  academyCertificatesQuery,
  academyExerciseQuery,
  academyLessonQuery,
  academyLessonsQuery,
  academyProgressQuery,
  academyQuizQuery,
  academyTracksQuery,
} from '../../lib/contract.mjs'
import { readSession } from '../../lib/session'
import { StatusPill } from '../components/status-pill'
import {
  completeAcademyLesson,
  issueAcademyCertificate,
  issueAcademyCompletion,
  submitAcademyExercise,
  submitAcademyQuiz,
} from '../actions'

export const dynamic = 'force-dynamic'

const TRACK_ID = 'lifecycle-intro'

type Track = {
  id: string
  title: string
  status: string
  curriculum_version?: string | null
  learning_outcome?: string
  notice?: string
}

type Progress = {
  completed_lesson_ids: string[]
  remaining_lesson_ids: string[]
  next_lesson_id: string | null
  lessons_complete: boolean
  exercise_passed: boolean
  quiz_attempt_count: number
  quiz_attempts_remaining: number
  quiz_passed: boolean
  can_retry_quiz: boolean
  completion_issued: boolean
  certificate_issued: boolean
  next_step: string
  curriculum_version: string
  notice: string
}

type Certificate = {
  certificate_code: string
  status: 'active' | 'superseded' | 'revoked'
  notice: string
}

type Lesson = {
  id: string
  title: string
  reviewed_at: string
  body?: string
}

type QuizQuestion = {
  id: string
  prompt: string
  choices: Array<{ id: string; label: string }>
}

export default async function AcademyPage({
  searchParams,
}: {
  searchParams?: Promise<Record<string, string | string[] | undefined>>
}) {
  const session = await readSession()
  if (!session) redirect('/')
  const params = (await searchParams) ?? {}
  const error = typeof params.error === 'string' ? params.error : ''
  const info = typeof params.info === 'string' ? params.info : ''

  let tracksError = ''
  let tracks: Track[] = []
  let progress: Progress | null = null
  let certificate: Certificate | undefined
  let lessons: Lesson[] = []
  let activeLesson: Lesson | null = null
  let quizQuestions: QuizQuestion[] = []
  let exercise: {
    label: string
    jurisdiction: string
    caution: string
    deal_prompt: string
    fixture_id: string
  } | null = null

  try {
    const trackPage = await callPropertyApi(session, academyTracksQuery()) as { items: Track[] }
    tracks = trackPage.items
  } catch (caught) {
    tracksError = caught instanceof Error ? caught.message.slice(0, 300) : 'Academy service unavailable'
  }

  if (!tracksError) {
    try {
      progress = await callPropertyApi(session, academyProgressQuery(TRACK_ID)) as Progress
      if (progress.certificate_issued) {
        const certificates = await callPropertyApi(session, academyCertificatesQuery(TRACK_ID)) as { items: Certificate[] }
        certificate = certificates.items.find((item) => item.status === 'active')
      }
      const lessonPage = await callPropertyApi(session, academyLessonsQuery(TRACK_ID)) as { items: Lesson[] }
      lessons = lessonPage.items
      const focusId = progress.next_lesson_id ?? lessons[0]?.id
      if (focusId) {
        activeLesson = await callPropertyApi(session, academyLessonQuery(TRACK_ID, focusId)) as Lesson
      }
      if (progress.lessons_complete) {
        exercise = await callPropertyApi(session, academyExerciseQuery(TRACK_ID)) as {
          label: string
          jurisdiction: string
          caution: string
          deal_prompt: string
          fixture_id: string
        }
      }
      if (progress.exercise_passed && progress.can_retry_quiz) {
        const quiz = await callPropertyApi(session, academyQuizQuery(TRACK_ID)) as { questions: QuizQuestion[] }
        quizQuestions = quiz.questions
      }
    } catch (caught) {
      tracksError = caught instanceof Error ? caught.message.slice(0, 300) : 'Academy progress unavailable'
    }
  }

  return (
    <section>
      <div className="page-header">
        <div>
          <h1>Real Estate Academy</h1>
          <p className="lede">
            Reviewed instructional content with deterministic quiz scoring and resume against a curriculum version.
            Completion records are non-accredited. Synthetic exercises never create tenant properties.
          </p>
        </div>
      </div>
      {error ? <p className="banner" role="alert">{error}</p> : null}
      {info ? <p className="banner">{info}</p> : null}
      {tracksError ? <p className="banner" role="alert">{tracksError}</p> : null}

      <div className="panel stack">
        <div className="meta">
          <span className="mono">E06</span>
          <StatusPill label="Partial — lifecycle-intro" tone="info" />
        </div>
        <h2>Published and planned tracks</h2>
        <ul className="stack">
          {tracks.map((track) => (
            <li key={track.id}>
              <strong>{track.title}</strong>
              {' '}
              <StatusPill label={track.status} tone={track.status === 'published' ? 'info' : 'planned'} />
              {track.curriculum_version ? <span className="muted"> · {track.curriculum_version}</span> : null}
              {track.learning_outcome ? <p className="muted">{track.learning_outcome}</p> : null}
            </li>
          ))}
        </ul>
      </div>

      {progress ? (
        <div className="panel stack">
          <h2>Your progress</h2>
          <p className="muted">{progress.notice}</p>
          <p>
            Curriculum <span className="mono">{progress.curriculum_version}</span>
            {' · '}
            Next step <span className="mono">{progress.next_step}</span>
          </p>
          <p>
            Lessons {progress.completed_lesson_ids.length}/{lessons.length}
            {' · '}
            Exercise {progress.exercise_passed ? 'passed' : 'open'}
            {' · '}
            Quiz attempts {progress.quiz_attempt_count}
            {' · '}
            Remaining {progress.quiz_attempts_remaining}
            {' · '}
            Completion {progress.completion_issued ? 'issued' : 'not issued'}
          </p>
          <ol>
            {lessons.map((lesson) => (
              <li key={lesson.id}>
                {lesson.title}
                {' '}
                {progress.completed_lesson_ids.includes(lesson.id) ? (
                  <StatusPill label="done" tone="info" />
                ) : (
                  <StatusPill label="open" tone="planned" />
                )}
              </li>
            ))}
          </ol>
        </div>
      ) : null}

      {activeLesson && progress && !progress.lessons_complete ? (
        <div className="panel stack">
          <h2>Resume lesson</h2>
          <h3>{activeLesson.title}</h3>
          <p className="muted">Reviewed {activeLesson.reviewed_at}</p>
          <p>{activeLesson.body}</p>
          <form action={completeAcademyLesson.bind(null, TRACK_ID, activeLesson.id)}>
            <button type="submit">Mark lesson complete</button>
          </form>
        </div>
      ) : null}

      {exercise && progress && !progress.exercise_passed ? (
        <div className="panel stack">
          <h2>Synthetic case exercise</h2>
          <p className="muted">{exercise.caution}</p>
          <p>
            <strong>{exercise.label}</strong>
            {' · '}
            {exercise.jurisdiction}
            {' · '}
            <span className="mono">{exercise.fixture_id}</span>
          </p>
          <p>{exercise.deal_prompt}</p>
          <form action={submitAcademyExercise.bind(null, TRACK_ID)} className="stack">
            <label>
              Your response
              <textarea name="response_text" rows={5} required maxLength={4000} />
            </label>
            <button type="submit">Submit exercise</button>
          </form>
        </div>
      ) : null}

      {quizQuestions.length && progress?.can_retry_quiz ? (
        <div className="panel stack">
          <h2>Quiz</h2>
          <p className="muted">
            Server-side scoring only. Client pass flags are rejected. Up to {progress.quiz_attempts_remaining} attempts remain.
          </p>
          <form action={submitAcademyQuiz.bind(null, TRACK_ID)} className="stack">
            {quizQuestions.map((question) => (
              <fieldset key={question.id}>
                <legend>{question.prompt}</legend>
                {question.choices.map((choice) => (
                  <label key={choice.id}>
                    <input type="radio" name={`answer_${question.id}`} value={choice.id} required />
                    {' '}
                    {choice.label}
                  </label>
                ))}
              </fieldset>
            ))}
            <button type="submit">Submit quiz attempt</button>
          </form>
        </div>
      ) : null}

      {progress?.quiz_passed && !progress.completion_issued ? (
        <div className="panel stack">
          <h2>Issue completion record</h2>
          <p className="muted">
            The completion notice is fixed server-side and never implies accreditation.
          </p>
          <form action={issueAcademyCompletion.bind(null, TRACK_ID)}>
            <button type="submit">Record non-accredited completion</button>
          </form>
        </div>
      ) : null}

      {progress?.completion_issued ? (
        <div className="panel stack">
          <h2>Completion recorded</h2>
          <p>
            OYDP Academy completion record. Not a government, university, or professional licence.
          </p>
          {certificate ? (
            <>
              <h3>Course-completion certificate</h3>
              <p>Verification code <code>{certificate.certificate_code}</code></p>
              <p className="muted">{certificate.notice}</p>
            </>
          ) : progress.next_step === 'issue_certificate' ? (
            <form action={issueAcademyCertificate.bind(null, TRACK_ID)}>
              <button type="submit">Issue course-completion certificate</button>
            </form>
          ) : null}
          <p>
            <Link href="/engines">Back to engine directory</Link>
          </p>
        </div>
      ) : null}
    </section>
  )
}
