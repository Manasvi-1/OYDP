'use server'

import { callPropertyApi } from '../../lib/api'
import { readSession } from '../../lib/session'

interface FeasibilityResult {
  net_cash_flow_paise: number[]
  cumulative_cash_flow_paise: number[]
  profit_paise: number
  npv_paise: number
  margin_pct: string | null
  irr_pct: string | null
  irr_status: 'calculated' | 'no_sign_change' | 'multiple_sign_changes' | 'outside_range'
  break_even_year: number | null
}

interface FeasibilityReport {
  currency: 'INR'
  base: FeasibilityResult
  downside: FeasibilityResult
  upside: FeasibilityResult
}

export interface WorksheetState {
  report?: FeasibilityReport
  error?: string
}

function toHundredths(value: FormDataEntryValue | null, maximum: number, label: string) {
  if (typeof value !== 'string' || !/^\d{1,11}(?:\.\d{1,2})?$/.test(value.trim())) {
    throw new Error(`Enter a non-negative number with up to two decimal places for ${label}.`)
  }
  const [whole, fraction = ''] = value.trim().split('.')
  const amount = Number(whole) * 100 + Number(fraction.padEnd(2, '0'))
  if (amount > maximum) throw new Error(`${label} exceeds the allowed maximum.`)
  return amount
}

export async function calculateWorksheet(_: WorksheetState, form: FormData): Promise<WorksheetState> {
  const session = await readSession()
  if (!session) return { error: 'Sign in again to calculate this worksheet.' }

  const count = Number(form.get('year_count'))
  if (!Number.isInteger(count) || count < 1 || count > 30) {
    return { error: 'Enter one to thirty annual periods.' }
  }

  let worksheet
  try {
    const amount = (name: string, label: string) => toHundredths(form.get(name), 1_000_000_000_000, label)
    worksheet = {
      initial_capital_paise: amount('initial', 'initial capital expenditure'),
      discount_bps: toHundredths(form.get('discount'), 10_000, 'discount rate'),
      sensitivity_bps: toHundredths(form.get('sensitivity'), 10_000, 'sensitivity'),
      years: Array.from({ length: count }, (_, index) => ({
        capital_paise: amount(`capital-${index}`, `year ${index + 1} capital expenditure`),
        operating_paise: amount(`operating-${index}`, `year ${index + 1} operating expenditure`),
        revenue_paise: amount(`revenue-${index}`, `year ${index + 1} revenue`),
      })),
    }
  } catch (error) {
    return { error: error instanceof Error ? error.message : 'Check the worksheet inputs.' }
  }

  try {
    const report = await callPropertyApi(session, '/v1/feasibility/worksheets/calculate', {
      method: 'POST',
      body: worksheet,
    }) as FeasibilityReport | null
    if (report?.currency !== 'INR') return { error: 'The feasibility service returned an unexpected result.' }
    return { report }
  } catch {
    return { error: 'The feasibility service could not calculate the worksheet. Check your session and try again.' }
  }
}
