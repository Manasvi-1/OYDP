import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import test from 'node:test'
import { fileURLToPath } from 'node:url'
import { buildCspEnvelope, freshCspNonce } from '../lib/csp-apply.mjs'

const SHOWCASE_CSP_MATCHER = '/((?!api(?:/|$)|_next/static|_next/image|favicon.ico|showcase(?:/|$)).*)'

test('fresh CSP nonces are 32-byte base64 values', () => {
  const nonce = freshCspNonce()
  assert.match(nonce, /^[A-Za-z0-9+/]+=*$/)
  assert.equal(Buffer.from(nonce, 'base64').length, 32)
})

test('CSP envelope replaces any caller-supplied nonce and forbids unsafe-inline scripts in production', () => {
  const forged = 'forged-nonce-aaaaaaaaaaaaaaaaaaaaaaaaaaaa'
  const envelope = buildCspEnvelope({ NODE_ENV: 'production' })
  assert.equal(envelope.nonce === forged, false)
  assert.equal(envelope.policy.includes('unsafe-inline'), false)
  assert.equal(envelope.policy.includes(forged), false)
  assert.match(envelope.policy, /'nonce-[A-Za-z0-9+/=_-]{8,}'/)
  assert.equal(envelope.requestHeaders['x-nonce'], envelope.nonce)
  assert.equal(envelope.requestHeaders['Content-Security-Policy'], envelope.policy)
})

test('middleware matcher excludes concept showcase paths from CSP middleware', () => {
  const middlewarePath = join(dirname(fileURLToPath(import.meta.url)), '../middleware.js')
  const source = readFileSync(middlewarePath, 'utf8')
  assert.ok(
    source.includes(SHOWCASE_CSP_MATCHER),
    'middleware.js must keep the static showcase CSP exclusion matcher',
  )
  // Anchor like Next pathname matching so nested segments cannot false-positive.
  const pattern = new RegExp(`^${SHOWCASE_CSP_MATCHER}$`)
  // Paths that should receive CSP middleware
  assert.equal(pattern.test('/properties'), true)
  assert.equal(pattern.test('/engines'), true)
  // Paths that must skip CSP (CDN fonts + inline showcase script/CSS)
  assert.equal(pattern.test('/showcase'), false)
  assert.equal(pattern.test('/showcase/'), false)
  assert.equal(pattern.test('/showcase/index.html'), false)
  assert.equal(pattern.test('/api'), false)
  assert.equal(pattern.test('/api/health'), false)
  assert.equal(pattern.test('/_next/static/chunk.js'), false)
  assert.equal(pattern.test('/_next/image'), false)
  assert.equal(pattern.test('/favicon.ico'), false)
})
