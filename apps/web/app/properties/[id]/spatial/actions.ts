'use server'

import { revalidatePath } from 'next/cache'
import { redirect } from 'next/navigation'
import { ApiError, callPropertyApi } from '../../../../lib/api'
import { UUID } from '../../../../lib/contract.mjs'
import { readSession } from '../../../../lib/session'

function value(form: FormData, name: string) {
  const input = form.get(name)
  return typeof input === 'string' ? input.trim() : ''
}

function number(form: FormData, name: string) {
  const input = value(form, name)
  const parsed = Number(input)
  if (!input || !Number.isFinite(parsed)) throw new ApiError(422, 'Enter valid coordinates and uncertainty.')
  return parsed
}

async function spatialMutation(
  propertyId: string,
  path: string,
  method: 'POST' | 'PUT',
  buildBody: () => unknown,
) {
  if (!UUID.test(propertyId)) redirect('/properties')
  const session = await readSession()
  if (!session) redirect('/')
  const destination = `/properties/${propertyId}/spatial`
  try {
    await callPropertyApi(session, `/v1/properties/${propertyId}/spatial/${path}`, {
      method,
      body: buildBody(),
    })
  } catch (error) {
    const detail = error instanceof ApiError ? error.message : 'Spatial data could not be saved.'
    redirect(`${destination}?error=${encodeURIComponent(detail.slice(0, 240))}`)
  }
  revalidatePath(destination)
  redirect(`${destination}?saved=1`)
}

export async function saveSpatialPin(propertyId: string, form: FormData) {
  await spatialMutation(propertyId, 'location', 'PUT', () => ({
    epsg_srid: 4326,
    geometry: { type: 'Point', coordinates: [number(form, 'longitude'), number(form, 'latitude')] },
    uncertainty_meters: number(form, 'uncertainty'),
  }))
}

export async function importSpatialLayer(propertyId: string, form: FormData) {
  await spatialMutation(propertyId, 'layers', 'POST', () => ({
    name: value(form, 'name'),
    layer_kind: value(form, 'kind'),
    coverage_jurisdiction: value(form, 'jurisdiction'),
    epsg_srid: number(form, 'epsg'),
    source_name: value(form, 'source'),
    source_effective_date: value(form, 'date'),
    accuracy_limit: value(form, 'accuracy'),
    rights_attested: value(form, 'rights') === 'on',
  }))
}

export async function addSpatialFeature(propertyId: string, layerId: string, form: FormData) {
  if (!UUID.test(layerId)) redirect('/properties')
  await spatialMutation(propertyId, `layers/${layerId}/features`, 'POST', () => {
    const raw = value(form, 'geometry')
    if (raw.length > 80_000) throw new ApiError(422, 'The geometry exceeds the workspace limit.')
    let geometry
    try {
      geometry = JSON.parse(raw)
    } catch {
      throw new ApiError(422, 'Enter a valid GeoJSON geometry object.')
    }
    return { name: value(form, 'name'), geometry }
  })
}
