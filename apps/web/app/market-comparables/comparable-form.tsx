'use client'

import { useActionState, useState } from 'react'
import { calculateMarketComparables } from './actions'

const regions = [
  ['bengaluru_urban', 'Bengaluru Urban'],
  ['bengaluru_rural', 'Bengaluru Rural'],
  ['other_karnataka', 'Other Karnataka districts'],
  ['hyderabad', 'Hyderabad'],
] as const
const types = [['apartment', 'Apartment'], ['house', 'House'], ['plot', 'Plot'], ['commercial', 'Commercial']] as const
const bases = [['carpet', 'Carpet'], ['built_up', 'Built-up'], ['plot', 'Plot']] as const
const units = [['sqm', 'm²'], ['sqft', 'ft²']] as const
const observations = [['closed_sale', 'Closed sale'], ['asking_price', 'Asking price']] as const
const sources = [['manual_authorized', 'Authorized manual observation'], ['licensed', 'Licensed observation']] as const
const inr = new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR' })

export function ComparableForm() {
  const [count, setCount] = useState(3)
  const [values, setValues] = useState<Record<string, string>>({ lookback_days: '365' })
  const [consents, setConsents] = useState<Record<number, boolean>>({})
  const [state, submit, pending] = useActionState(calculateMarketComparables, {})
  const report = state.report

  function set(name: string, value: string) {
    setValues((previous) => ({ ...previous, [name]: value }))
  }

  function field(name: string, label: string, options: React.InputHTMLAttributes<HTMLInputElement> = {}) {
    return (
      <label>
        {label}
        <input {...options} name={name} value={values[name] ?? ''} onChange={(event) => set(name, event.target.value)} />
      </label>
    )
  }

  function select(name: string, label: string, options: readonly (readonly [string, string])[]) {
    return (
      <label>
        {label}
        <select name={name} value={values[name] ?? options[0][0]} onChange={(event) => set(name, event.target.value)}>
          {options.map(([value, caption]) => <option value={value} key={value}>{caption}</option>)}
        </select>
      </label>
    )
  }

  const sameAsSubject = (options: readonly (readonly [string, string])[]) =>
    [['', 'Same as the subject'], ...options] as const

  return (
    <>
      <form className="panel stack" action={submit}>
        <fieldset className="stack" disabled={pending}>
          <legend>Subject and filters</legend>
          <div className="grid">
            {select('region', 'Region', regions)}
            {field('market_area', 'Market area', { required: true, maxLength: 100, placeholder: 'District and locality' })}
            {select('property_type', 'Property type', types)}
            {field('area', 'Subject area', { type: 'number', min: 1, max: 10_000_000, step: 0.0001, required: true })}
            {select('area_unit', 'Subject area unit', units)}
            {select('area_basis', 'Subject area basis', bases)}
            {select('observation_type', 'Observation type to match', observations)}
            {field('as_of', 'As-of date', { type: 'date', required: true })}
            {field('lookback_days', 'Lookback days', { type: 'number', min: 1, max: 1095, required: true })}
          </div>
          <p className="muted">Use district and locality together as the market area. Matches must also have a reported area between half and twice the subject area.</p>
        </fieldset>
        <fieldset className="stack" disabled={pending}>
          <legend>Source observations</legend>
          <input type="hidden" name="count" value={count} />
          {Array.from({ length: count }, (_, index) => (
            <fieldset className="panel stack" key={index}>
              <legend>Observation {index + 1}</legend>
              <div className="grid">
                {field(`price-${index}`, 'Price (₹)', { type: 'number', min: 0.01, max: 100_000_000_000, step: 0.01, required: true })}
                {field(`area-${index}`, 'Area', { type: 'number', min: 1, max: 10_000_000, step: 0.0001, required: true })}
                {select(`unit-${index}`, 'Area unit', units)}
                {field(`date-${index}`, 'Observation date', { type: 'date', required: true })}
                {select(`source-${index}`, 'Source rights', sources)}
                {field(`reference-${index}`, 'Source record reference', { required: true, maxLength: 160 })}
              </div>
              <details>
                <summary>Market and property details</summary>
                <div className="grid">
                  {select(`region-${index}`, 'Region', sameAsSubject(regions))}
                  {field(`market_area-${index}`, 'Market area', { maxLength: 100, placeholder: 'Same as the subject' })}
                  {select(`property_type-${index}`, 'Property type', sameAsSubject(types))}
                  {select(`area_basis-${index}`, 'Area basis', sameAsSubject(bases))}
                  {select(`observation_type-${index}`, 'Observation type', sameAsSubject(observations))}
                </div>
              </details>
              <label>
                <input type="checkbox" name={`rights-${index}`} required checked={consents[index] ?? false}
                  onChange={(event) => {
                    const checked = event.target.checked
                    setConsents((previous) => ({ ...previous, [index]: checked }))
                  }}
                />
                I have permission to use this observation.
              </label>
            </fieldset>
          ))}
          <div className="meta">
            <button type="button" className="secondary" disabled={count === 100} onClick={() => setCount(count + 1)}>Add observation</button>
            <button type="button" className="secondary" disabled={count === 1} onClick={() => setCount(count - 1)}>Remove last observation</button>
          </div>
        </fieldset>
        <div><button type="submit" className="primary" disabled={pending}>{pending ? 'Calculating…' : 'Calculate indicative range'}</button></div>
      </form>
      {state.error ? <p role="alert" className="banner">{state.error}</p> : null}
      {report ? (
        <section className="panel stack" aria-live="polite">
          <h2>Last comparable analysis</h2>
          <p>{report.matched.length} matched · {report.excluded_count} excluded</p>
          {report.sparse ? <p className="banner">Sparse sample. Fewer than five observations matched the filters.</p> : null}
          {report.range ? (
            <>
              <p className="lede">{inr.format(report.range.low_paise / 100)} to {inr.format(report.range.high_paise / 100)}</p>
              <p>Median estimate {inr.format(report.range.median_paise / 100)}</p>
              <p className="muted">Range uses the middle half of matched prices per square metre, scaled to the subject area.</p>
            </>
          ) : <p>At least three matched observations are required for a range.</p>}
          <ul>
            {report.matched.map((record) => (
              <li key={record.record_reference}>
                {record.record_reference} · {record.observed_on} · {record.source_kind === 'licensed' ? 'Licensed' : 'Authorized manual'}
                {' · '}{Number(record.area_sqm).toLocaleString('en-IN')} m²
                {' · '}{inr.format(record.price_per_sqm_paise / 100)} per m²
              </li>
            ))}
          </ul>
        </section>
      ) : null}
    </>
  )
}
