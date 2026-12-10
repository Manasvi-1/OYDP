'use server'

import { callPropertyApi } from '../../lib/api'
import { readSession } from '../../lib/session'

interface MarketReport {
  currency: 'INR'
  observation_type: 'closed_sale' | 'asking_price'
  matched: {
    record_reference: string
    source_kind: 'manual_authorized' | 'licensed'
    observed_on: string
    area_sqm: string
    price_per_sqm_paise: number
  }[]
  excluded_count: number
  sparse: boolean
  range: { low_paise: number; median_paise: number; high_paise: number } | null
}

export interface MarketFormState {
  report?: MarketReport
  error?: string
}

function text(form: FormData, name: string) {
  const value = form.get(name)
  return typeof value === 'string' ? value.trim() : ''
}

function paise(value: string) {
  if (!/^\d{1,12}(?:\.\d{1,2})?$/.test(value)) return null
  const [rupees, fraction = ''] = value.split('.')
  const amount = Number(rupees) * 100 + Number(fraction.padEnd(2, '0'))
  return amount > 0 && amount <= 10_000_000_000_000 ? amount : null
}

export async function calculateMarketComparables(_: MarketFormState, form: FormData): Promise<MarketFormState> {
  const session = await readSession()
  if (!session) return { error: 'Sign in again to calculate a comparable range.' }
  const count = Number(text(form, 'count'))
  if (!Number.isInteger(count) || count < 1 || count > 100) {
    return { error: 'Enter one to one hundred observations.' }
  }
  const subject = {
    region: text(form, 'region'),
    market_area: text(form, 'market_area'),
    property_type: text(form, 'property_type'),
    area: text(form, 'area'),
    area_unit: text(form, 'area_unit'),
    area_basis: text(form, 'area_basis'),
  }
  const observation_type = text(form, 'observation_type')
  const comparables = []
  for (let index = 0; index < count; index++) {
    const price = paise(text(form, `price-${index}`))
    if (price === null) return { error: `Enter a valid INR price for observation ${index + 1}.` }
    if (text(form, `rights-${index}`) !== 'on') {
      return { error: `Confirm authorized use for observation ${index + 1}.` }
    }
    comparables.push({
      region: text(form, `region-${index}`) || subject.region,
      market_area: text(form, `market_area-${index}`) || subject.market_area,
      property_type: text(form, `property_type-${index}`) || subject.property_type,
      area_basis: text(form, `area_basis-${index}`) || subject.area_basis,
      area_unit: text(form, `unit-${index}`),
      area: text(form, `area-${index}`),
      observed_on: text(form, `date-${index}`),
      consideration_paise: price,
      observation_type: text(form, `observation_type-${index}`) || observation_type,
      source_kind: text(form, `source-${index}`),
      record_reference: text(form, `reference-${index}`),
      authorized_use: true,
    })
  }

  const references = comparables.map((record) => record.record_reference.toLowerCase())
  if (new Set(references).size !== references.length) {
    return { error: 'Use a distinct source record reference for each observation.' }
  }

  try {
    const report = await callPropertyApi(session, '/v1/market-comparables/range', {
      method: 'POST',
      body: {
        subject,
        as_of: text(form, 'as_of'),
        lookback_days: Number(text(form, 'lookback_days')),
        observation_type,
        comparables,
      },
    }) as MarketReport | null
    if (report?.currency !== 'INR') return { error: 'The comparable service returned an unexpected result.' }
    return { report }
  } catch {
    return { error: 'The comparable range could not be calculated. Check the dates, area basis, source entries and your session.' }
  }
}
