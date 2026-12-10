import Link from 'next/link'
import { redirect } from 'next/navigation'
import { askAdvisor } from '../actions'
import { callPropertyApi } from '../../lib/api'
import { readSession } from '../../lib/session'
import { StatusPill } from '../components/status-pill'

export const dynamic = 'force-dynamic'

type AdvisorHistoryItem = {
  id: string
  answer_state: 'answered' | 'abstained' | 'escalated'
  advice_type: string | null
  answer_body: string | null
  escalation_reason: string | null
  cited_rules: Array<{ rule_key: string; title: string; citation_anchor: string; source_name: string }>
  task_templates: Array<{ title: string; body: string }>
  human_finish_required: boolean
  notice: string
  created_at: string
}

export default async function AdvisorPage({
  searchParams,
}: {
  searchParams?: Promise<{ error?: string; asked?: string }>
}) {
  const session = await readSession()
  if (!session) redirect('/')
  const params = (await searchParams) ?? {}
  let history: AdvisorHistoryItem[] = []
  try {
    const page = await callPropertyApi(session, '/v1/advisor/history?limit=10') as { items?: AdvisorHistoryItem[] }
    history = page.items ?? []
  } catch {
    history = []
  }
  const latest = history[0]

  return (
    <section className="stack">
      <div className="page-header">
        <div>
          <h1>AI Property Advisor</h1>
          <p className="lede">
            Ask a jurisdiction-bound procedural question. Answers cite current approved rules or abstain.
            Professional legal decisions remain attributable to an authorized human.
          </p>
        </div>
        <StatusPill label="Partial · not legal advice" tone="info" />
      </div>

      {params.error ? <p className="error" role="alert">{params.error}</p> : null}

      <form action={askAdvisor} className="panel stack">
        <label>
          Jurisdiction
          <input name="jurisdiction" defaultValue="Bengaluru Urban" required maxLength={100} />
        </label>
        <label>
          Geography
          <select name="geography" defaultValue="bengaluru_urban">
            <option value="bengaluru_urban">Bengaluru Urban</option>
            <option value="bengaluru_rural">Bengaluru Rural</option>
            <option value="karnataka_other">Other Karnataka</option>
            <option value="hyderabad">Hyderabad</option>
          </select>
        </label>
        <label>
          Property type
          <select name="property_type" defaultValue="apartment">
            <option value="apartment">Apartment</option>
            <option value="plot">Plot</option>
            <option value="villa">Villa</option>
            <option value="commercial">Commercial</option>
            <option value="agricultural">Agricultural</option>
          </select>
        </label>
        <label>
          Locale
          <select name="locale" defaultValue="en-IN">
            <option value="en-IN">en-IN</option>
            <option value="kn-IN">kn-IN</option>
          </select>
        </label>
        <label>
          Question
          <textarea name="question" required maxLength={4000} rows={5} placeholder="What documents checklist should I prepare before an apartment sale agreement?" />
        </label>
        <button type="submit">Ask advisor</button>
      </form>

      {latest ? (
        <article className="panel stack">
          <div className="meta">
            <StatusPill label={latest.answer_state} tone={latest.answer_state === 'answered' ? 'info' : 'planned'} />
            <span className="muted mono">{new Date(latest.created_at).toISOString()}</span>
          </div>
          {latest.answer_body ? <pre className="answer-body">{latest.answer_body}</pre> : null}
          {latest.escalation_reason ? <p>{latest.escalation_reason}</p> : null}
          {latest.cited_rules?.length ? (
            <div className="stack">
              <h2>Citations</h2>
              <ul>
                {latest.cited_rules.map((rule) => (
                  <li key={rule.rule_key}>
                    <strong>{rule.title}</strong> — {rule.source_name}: {rule.citation_anchor}
                  </li>
                ))}
              </ul>
            </div>
          ) : null}
          {latest.task_templates?.length ? (
            <div className="stack">
              <h2>Next-step checklist</h2>
              <ol>
                {latest.task_templates.map((task) => (
                  <li key={task.title}>
                    <strong>{task.title}</strong>
                    <div className="muted">{task.body}</div>
                  </li>
                ))}
              </ol>
            </div>
          ) : null}
          <p className="muted">{latest.notice}</p>
        </article>
      ) : (
        <p className="muted">No advisor history yet for this subject within retention limits.</p>
      )}

      <p className="muted">
        Rule corpus review lives in the API. See the <Link href="/engines">engine directory</Link> for maturity labels.
      </p>
    </section>
  )
}
