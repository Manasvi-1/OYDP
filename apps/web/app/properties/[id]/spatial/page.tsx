import Link from 'next/link'
import { notFound, redirect } from 'next/navigation'
import { ApiError, callPropertyApi } from '../../../../lib/api'
import { UUID } from '../../../../lib/contract.mjs'
import { readSession } from '../../../../lib/session'
import { addSpatialFeature, importSpatialLayer, saveSpatialPin } from './actions'

export const dynamic = 'force-dynamic'

type Point = { longitude: number; latitude: number }
type Pin = Point & { epsg_srid: number; uncertainty_meters: number }
type Layer = {
  id: string
  name: string
  coverage_jurisdiction: string
  epsg_srid: number
  source_name: string
  source_effective_date: string
  accuracy_limit: string
}
type Feature = Point & {
  feature_id: string
  feature_name: string
  layer_name: string
  distance_meters: number
  source_name: string
  source_effective_date: string
  accuracy_limit: string
}
type Workspace = {
  location: Pin | null
  layers: Layer[]
  jurisdiction: { match_result: string; feature_name: string | null; reason: string }
  nearby: Feature[]
}
const coverage = ['Bengaluru Urban', 'Bengaluru Rural', 'Hyderabad', 'Mysuru', 'Tumakuru',
  'Ramanagara', 'Kolar', 'Chikkaballapur', 'Mandya', 'Hassan']
const methodForSRID: Record<number, string> = {
  4326: 'geodesic_wgs84',
  32643: 'projected_epsg_32643',
  32644: 'projected_epsg_32644',
}
const formatDistance = new Intl.NumberFormat('en-IN', { maximumFractionDigits: 1 })

function RelativeMap({ pin, radius, features }: { pin: Pin; radius: number; features: Feature[] }) {
  const longitudeScale = 111_320 * Math.cos(pin.latitude * Math.PI / 180)
  return (
    <figure className="stack">
      <svg className="spatial-map" viewBox="0 0 100 100" role="img" aria-label="Relative map of the property pin and nearby overlay feature markers, with north at the top">
        <text className="spatial-north" x="4" y="8">↑ North</text>
        {features.map((feature, index) => {
          const deltaLongitude = ((feature.longitude - pin.longitude + 540) % 360) - 180
          const east = deltaLongitude * longitudeScale
          const north = (feature.latitude - pin.latitude) * 110_574
          const left = Math.max(4, Math.min(96, 50 + 44 * east / radius))
          const top = Math.max(4, Math.min(96, 50 - 44 * north / radius))
          return (
            <g key={feature.feature_id} aria-hidden="true">
              <title>{feature.feature_name}</title>
              <circle className="spatial-marker" cx={left} cy={top} r="3" />
              <text className="spatial-marker-label" x={left} y={top}>{index + 1}</text>
            </g>
          )
        })}
        <circle className="spatial-property-marker" cx="50" cy="50" r="2" aria-hidden="true"><title>Approximate property pin</title></circle>
      </svg>
      <figcaption className="muted">
        The centre marks the approximate property pin. Search radius {formatDistance.format(radius)} m.
        Numbered markers correspond to the nearby results below.
      </figcaption>
    </figure>
  )
}

export default async function SpatialPage({
  params, searchParams,
}: {
  params: Promise<{ id: string }>
  searchParams: Promise<{ radius?: string; error?: string; saved?: string }>
}) {
  const { id } = await params
  if (!UUID.test(id)) notFound()
  const session = await readSession()
  if (!session) redirect('/')
  const query = await searchParams
  const radiusInput = Number(query.radius)
  const radius = Number.isInteger(radiusInput) && radiusInput >= 1 && radiusInput <= 100_000 ? radiusInput : 500

  const propertyPath = `/v1/properties/${id}`
  let property: { label: string; jurisdiction: string }
  let map: Workspace
  try {
    property = await callPropertyApi(session, propertyPath) as typeof property
    let location: Pin | null
    try {
      location = await callPropertyApi(session, `${propertyPath}/spatial/location`) as Pin
    } catch (error) {
      if (!(error instanceof ApiError) || error.status !== 404) throw error
      location = null
    }
    const method = location ? methodForSRID[location.epsg_srid] : 'geodesic_wgs84'
    map = await callPropertyApi(session, `${propertyPath}/map-workspace?radius_meters=${radius}&distance_method=${method}`) as Workspace
  } catch (error) {
    if (error instanceof ApiError && (error.status === 403 || error.status === 404)) notFound()
    return (
      <section className="panel stack">
        <h1>SpatialLedger</h1>
        <p role="alert">The spatial workspace is unavailable.</p>
        <Link href={`/properties/${id}`}>Return to the property</Link>
      </section>
    )
  }

  return (
    <section className="stack">
      <header className="page-header">
        <div>
          <Link href={`/properties/${id}`}>{property.label}</Link>
          <h1>SpatialLedger</h1>
          <p className="muted">Private property pin and attributed overlays. Locations are approximate.</p>
        </div>
      </header>
      {query.error ? <p className="banner" role="alert">{query.error}</p> : null}
      {query.saved === '1' ? <p className="banner" role="status">Spatial data saved.</p> : null}

      <section className="panel stack">
        <h2>Property map</h2>
        {map.location ? (
          <>
            <p>WGS 84 {map.location.latitude.toFixed(6)}, {map.location.longitude.toFixed(6)} · uncertainty {map.location.uncertainty_meters} m</p>
            <form className="meta" method="get">
              <label>Search radius (m) <input type="number" name="radius" min="1" max="100000" required defaultValue={radius} /></label>
              <button className="secondary" type="submit">Update radius</button>
            </form>
            <RelativeMap pin={map.location} radius={radius} features={map.nearby} />
            <p>Jurisdiction overlay match {map.jurisdiction.match_result}{map.jurisdiction.feature_name ? ` · ${map.jurisdiction.feature_name}` : ''}</p>
            <h3>Nearby features</h3>
            {map.nearby.length ? (
              <ol>
                {map.nearby.map((feature) => (
                  <li key={feature.feature_id}>
                    <strong>{feature.feature_name}</strong> · {formatDistance.format(feature.distance_meters)} m · {feature.layer_name}
                    <p className="muted">{feature.source_name} · {feature.source_effective_date} · {feature.accuracy_limit}</p>
                  </li>
                ))}
              </ol>
            ) : <p>No authorized features match the current location and radius.</p>}
          </>
        ) : <p>Record an approximate property pin to view spatial matches.</p>}
        <details>
          <summary>{map.location ? 'Replace property pin' : 'Record property pin'}</summary>
          <form className="stack" action={saveSpatialPin.bind(null, id)}>
            <div className="grid">
              <label>Latitude <input name="latitude" type="number" min="-90" max="90" step="any" required defaultValue={map.location?.latitude} /></label>
              <label>Longitude <input name="longitude" type="number" min="-180" max="180" step="any" required defaultValue={map.location?.longitude} /></label>
              <label>Uncertainty (m) <input name="uncertainty" type="number" min="0" max="100000" step="any" required defaultValue={map.location?.uncertainty_meters} /></label>
            </div>
            <div><button type="submit" className="primary">Save pin</button></div>
          </form>
        </details>
      </section>

      <section className="panel stack">
        <h2>Attributed overlay layers</h2>
        {map.layers.map((layer) => (
          <details key={layer.id} className="panel">
            <summary>{layer.name}</summary>
            <p>{layer.coverage_jurisdiction} · EPSG:{layer.epsg_srid} · {layer.source_name} · {layer.source_effective_date}</p>
            <p className="muted">{layer.accuracy_limit}</p>
            <form className="stack" action={addSpatialFeature.bind(null, id, layer.id)}>
              <label>Feature name <input name="name" required maxLength={200} /></label>
              <label>GeoJSON geometry <textarea name="geometry" required maxLength={80000} rows={5} /></label>
              <div><button type="submit" className="secondary">Add feature</button></div>
            </form>
          </details>
        ))}
        <details>
          <summary>Import an authorized overlay layer</summary>
          <form className="stack" action={importSpatialLayer.bind(null, id)}>
            <div className="grid">
              <label>Layer name <input name="name" required maxLength={200} /></label>
              <div>
                <label htmlFor="spatial-layer-kind">Layer type</label>
                <select id="spatial-layer-kind" name="kind">
                  <option value="jurisdiction_polygon">Jurisdiction area</option>
                  <option value="overlay_feature">Overlay feature</option>
                  <option value="amenity">Amenity</option>
                </select>
              </div>
              <label>Layer jurisdiction <select name="jurisdiction" defaultValue={coverage.includes(property.jurisdiction) ? property.jurisdiction : ''}><option value="">Choose jurisdiction</option>{coverage.map((item) => <option key={item}>{item}</option>)}</select></label>
              <label>Coordinate reference system <select name="epsg"><option value="4326">EPSG:4326</option><option value="32643">EPSG:32643</option><option value="32644">EPSG:32644</option></select></label>
              <label>Source name <input name="source" required maxLength={200} /></label>
              <label>Source date <input type="date" name="date" required /></label>
            </div>
            <label>Accuracy limits <input name="accuracy" required maxLength={500} /></label>
            <label><input type="checkbox" name="rights" required /> I have permission to use this overlay.</label>
            <div><button type="submit" className="primary">Import layer</button></div>
          </form>
        </details>
      </section>
    </section>
  )
}
