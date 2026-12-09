# OYDP private property workspace

Authenticated Next.js workspace for the active Property Identity API (**0.22.0**; see `apps/api/openapi.json`). Requires Node 20+, the FastAPI service in `apps/api`, and a migrated PostgreSQL database with role `oydp_app`.

## Local run

```sh
cd apps/web
npm ci
# Configure PROPERTY_API_BASE, SESSION_KEY, and OIDC settings in the repo-root .env (see .env.example).
npm run dev
```

Open http://127.0.0.1:3000. Local demos may paste an operator-issued access token and tenant UUID, or use loopback OIDC when configured. The API still requires RS256 `at+jwt` tokens, membership, and MFA freshness for high-risk writes. Never use production records or tokens in fixtures. No API origin or secret is exposed through `NEXT_PUBLIC_*` variables.

Public **concept showcase** (static UI prototype / visual mockup — not product software): http://127.0.0.1:3000/showcase (also `/showcase/index.html`). Source: `public/showcase/index.html`. Middleware CSP is skipped for `/showcase` so CDN fonts and inline showcase script/CSS can load.

```sh
npm test
npm run typecheck
npm run build
npm start
```

## Security notes

- Sessions are AES-GCM sealed httpOnly cookies (`SESSION_KEY`). Tokens are not kept in React memory or `localStorage`.
- `PROPERTY_API_BASE` is server configuration only; the browser cannot choose another origin.
- `middleware.js` issues a fresh CSP nonce per HTML request and replaces forged caller CSP headers. Production scripts disallow `unsafe-inline` / `unsafe-eval`.
- Documented CSP details: `docs/implementation/WEB_CSP.md`.

## Browser e2e

Playwright harnesses under `e2e/` require an explicitly disposable database and local API/web processes. Prefer the commands documented in `docs/interview/START_LOCAL.md`. Do not point the harness at a shared database.

The `playwright` job in `.github/workflows/web.yml` runs `scripts/run_web_e2e.py` on a fresh `oydp_web_e2e` database with the loopback development issuer. That database is not `oydp_security_test`. The harness truncates public tables there and signs in only the synthetic subjects it inserts.

This workspace is pre-alpha. CSP and session controls are defense in depth, not production certification.
