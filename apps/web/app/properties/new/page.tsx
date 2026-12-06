import { redirect } from 'next/navigation'
import { CreatePropertyForm } from './create-property-form'
import { readSession } from '../../../lib/session'
import { bounded } from '../../components/format'

export const dynamic = 'force-dynamic'

export default async function NewPropertyPage({ searchParams }: { searchParams: Promise<{ error?: string }> }) {
  if (!await readSession()) redirect('/')
  const params = await searchParams
  const error = bounded(params.error)
  return (
    <section>
      <div className="page-header">
        <div>
          <h1>Create a property record</h1>
          <p className="lede">A label and jurisdiction start a private record. They do not verify title, survey the plot, or connect a government portal.</p>
        </div>
      </div>
      {error ? <p className="banner" role="alert">{error}</p> : null}
      <CreatePropertyForm />
    </section>
  )
}
