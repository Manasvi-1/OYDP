import { redirect } from 'next/navigation'
import { readSession } from '../../lib/session'
import { ComparableForm } from './comparable-form'

export const dynamic = 'force-dynamic'

export default async function MarketComparablesPage() {
  if (!await readSession()) redirect('/')
  return (
    <section className="stack">
      <header className="page-header">
        <div>
          <h1>Market comparables</h1>
          <p className="lede">Compare recent transactions or asking prices in the same market using observations you have permission to use.</p>
          <p className="muted">The range is an indication based on the supplied sample. Obtain an independent valuation for decisions that require one.</p>
        </div>
      </header>
      <ComparableForm />
    </section>
  )
}
