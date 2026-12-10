'use client'

import { useActionState, useState } from 'react'
import { calculateWorksheet } from './actions'

const money = new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR' })
const scenarios = [
  ['base', 'Base'],
  ['downside', 'Downside'],
  ['upside', 'Upside'],
] as const
const irrReasons = {
  calculated: '',
  no_sign_change: 'Cash flow does not change sign',
  multiple_sign_changes: 'Cash flow changes sign more than once',
  outside_range: 'Outside the supported rate range',
}

export function Worksheet() {
  const [yearCount, setYearCount] = useState(1)
  const [values, setValues] = useState<Record<string, string>>({ discount: '10', sensitivity: '10' })
  const [state, submit, pending] = useActionState(calculateWorksheet, {})
  const report = state.report

  function numberInput(name: string, label: string, maximum: number) {
    return (
      <label>
        {label}
        <input
          name={name}
          type="number"
          min="0"
          max={maximum}
          step="0.01"
          required
          value={values[name] ?? '0'}
          onChange={(event) => {
            const value = event.target.value
            setValues((previous) => ({ ...previous, [name]: value }))
          }}
        />
      </label>
    )
  }

  return (
    <>
      <form className="panel stack" action={submit}>
        <fieldset className="stack" disabled={pending}>
          <legend>Worksheet assumptions</legend>
          <div className="grid">
            {numberInput('initial', 'Initial capital expenditure (₹)', 10_000_000_000)}
            {numberInput('discount', 'Annual discount rate (%)', 100)}
            {numberInput('sensitivity', 'Sensitivity (%)', 100)}
          </div>
          <p className="muted">Downside reduces revenue and increases costs by this percentage. Upside increases revenue and reduces costs.</p>
          <label>
            Years
            <select name="year_count" value={yearCount} onChange={(event) => setYearCount(Number(event.target.value))}>
              {Array.from({ length: 30 }, (_, index) => <option key={index + 1}>{index + 1}</option>)}
            </select>
          </label>
          {Array.from({ length: yearCount }, (_, index) => (
            <fieldset className="stack" key={index}>
              <legend>Year {index + 1}</legend>
              <div className="grid">
                {numberInput(`capital-${index}`, 'Capital expenditure (₹)', 10_000_000_000)}
                {numberInput(`operating-${index}`, 'Operating expenditure (₹)', 10_000_000_000)}
                {numberInput(`revenue-${index}`, 'Revenue (₹)', 10_000_000_000)}
              </div>
            </fieldset>
          ))}
        </fieldset>
        <div><button className="primary" type="submit" disabled={pending}>{pending ? 'Calculating…' : 'Calculate feasibility'}</button></div>
      </form>
      {state.error ? <p className="banner" role="alert">{state.error}</p> : null}
      {report ? (
        <section className="stack" aria-live="polite">
          <h2>Last calculation</h2>
          <div className="engine-grid">
            {scenarios.map(([key, label]) => {
              const scenario = report[key]
              return (
                <article className="panel stack" key={key}>
                  <h3>{label}</h3>
                  <dl className="stack">
                    <div><dt>Net present value</dt><dd>{money.format(scenario.npv_paise / 100)}</dd></div>
                    <div><dt>Net profit</dt><dd>{money.format(scenario.profit_paise / 100)}</dd></div>
                    <div><dt>Profit margin</dt><dd>{scenario.margin_pct === null ? 'Unavailable without revenue' : `${scenario.margin_pct}%`}</dd></div>
                    <div><dt>Annual IRR</dt><dd>{scenario.irr_pct === null ? irrReasons[scenario.irr_status] : `${scenario.irr_pct}%`}</dd></div>
                    <div><dt>Break-even year</dt><dd>{scenario.break_even_year ?? 'Outside the modeled period'}</dd></div>
                  </dl>
                  <details>
                    <summary>Annual cash flows</summary>
                    <table>
                      <thead><tr><th scope="col">Year</th><th scope="col">Net cash flow</th><th scope="col">Cumulative</th></tr></thead>
                      <tbody>
                        {scenario.net_cash_flow_paise.map((flow, index) => (
                          <tr key={index}>
                            <th scope="row">{index}</th>
                            <td>{money.format(flow / 100)}</td>
                            <td>{money.format(scenario.cumulative_cash_flow_paise[index] / 100)}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </details>
                </article>
              )
            })}
          </div>
        </section>
      ) : null}
    </>
  )
}
