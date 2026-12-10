import Link from 'next/link'
import { redirect } from 'next/navigation'
import { readSession } from '../../lib/session'
import { StatusPill } from '../components/status-pill'

export const dynamic = 'force-dynamic'

const ENGINES = [
  {
    id: 'E01',
    name: 'Property Identity & Evidence Graph',
    status: 'Partially implemented',
    tone: 'info',
    summary: 'Private create/read/share, unverified claims, quarantined documents, identifiers, reviews, consent-gated export, and audit ledger.',
    href: '/properties',
  },
  {
    id: 'E02',
    name: 'AI Property Advisor',
    status: 'Partially implemented',
    tone: 'info',
    summary: 'Approved procedural rule corpus with cited answers, task checklists, and abstain/escalate. Not legal advice or a title opinion.',
    href: '/advisor',
  },
  {
    id: 'E03',
    name: 'Transaction & Legal Workspace',
    status: 'Partially implemented',
    tone: 'info',
    summary: 'Transaction cases, participants, versioned workspace-intent offers, plus diligence and collaboration. Not binding contracts, payments, or title.',
    href: '/diligence',
  },
  {
    id: 'E04',
    name: 'Living Property Passport',
    status: 'Partially implemented',
    tone: 'info',
    summary: 'Consent-gated versioned evidence snapshots on a property. Not a title certificate or legal ownership assertion.',
    href: '/properties',
  },
  {
    id: 'E05',
    name: 'Ownership Action Engine',
    status: 'Partially implemented',
    tone: 'info',
    summary: 'Workspace task assignments, due dates, and scoped inbox plus acknowledged rule-driven suggestions. Tasks never change legal ownership.',
    href: '/properties',
  },
  {
    id: 'E06',
    name: 'Real Estate Academy',
    status: 'Partially implemented',
    tone: 'info',
    summary: 'Five introductory tracks with source-dated versioned lessons, reviewer and locale metadata, release/withdrawal, and synthetic deal exercises. Not accredited education.',
    href: '/academy/editorial',
  },
  { id: 'E07', name: 'SpatialLedger GIS Intelligence', status: 'Partially implemented', tone: 'info', summary: 'Private property pins, authorized overlays and proximity maps with source limits.', href: '/properties' },
  {
    id: 'E08',
    name: 'Property Valuation & Market Intelligence',
    status: 'Partially implemented',
    tone: 'info',
    summary: 'Rights-attributed comparable analysis with regional filtering, normalized prices and sparse-sample handling.',
    href: '/market-comparables',
  },
  { id: 'E09', name: 'Layout & Architecture Concept Studio', status: 'Planned', tone: 'planned', summary: 'No layout studio workflow is implemented.' },
  {
    id: 'E10',
    name: 'Development & Business Feasibility',
    status: 'Partially implemented',
    tone: 'info',
    summary: 'Annual INR cash-flow worksheet with NPV, IRR, break-even, margin and sensitivity.',
    href: '/feasibility',
  },
  { id: 'E11', name: 'Marketplace & Professional Network', status: 'Planned', tone: 'planned', summary: 'No marketplace workflow is implemented.' },
  { id: 'E12', name: 'Time-Versioned Spatial Digital Twin', status: 'Planned', tone: 'planned', summary: 'No digital-twin workflow is implemented.' },
  { id: 'E13', name: 'Institutional API & Evidence Attestations', status: 'Planned', tone: 'planned', summary: 'No institutional attestation product surface is implemented.' },
] as const

export default async function EnginesPage() {
  if (!await readSession()) redirect('/')
  return (
    <section>
      <div className="page-header">
        <div>
          <h1>Engine directory</h1>
          <p className="lede">
            All 13 engines remain launch commitments. Interactive routes exist only where the active API and workspace already support them.
            Connected lifecycle today: identity → claims/documents → diligence notes → delivered audit.
          </p>
        </div>
      </div>
      <div className="engine-grid">
        {ENGINES.map((engine) => (
          <article key={engine.id} className="panel stack">
            <div className="meta">
              <span className="mono">{engine.id}</span>
              <StatusPill label={engine.status} tone={engine.tone} />
            </div>
            <h2>{engine.name}</h2>
            <p className="muted">{engine.summary}</p>
            {'href' in engine && engine.href ? (
              <p><Link className="secondary" href={engine.href}>Open live surface</Link></p>
            ) : (
              <p className="muted">No interactive module in this demo.</p>
            )}
          </article>
        ))}
      </div>
    </section>
  )
}
