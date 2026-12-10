import { redirect } from 'next/navigation'
import { readSession } from '../../lib/session'
import { Worksheet } from './worksheet'

export const dynamic = 'force-dynamic'

export default async function FeasibilityPage() {
  if (!await readSession()) redirect('/')
  return (
    <section className="stack">
      <header className="page-header">
        <div>
          <h1>Development feasibility</h1>
          <p className="lede">Compare annual cash-flow scenarios in INR using your own capital, operating costs and revenue assumptions.</p>
          <p className="muted">Calculations are illustrative. Enter only the cash flows you intend to model.</p>
        </div>
      </header>
      <Worksheet />
    </section>
  )
}
