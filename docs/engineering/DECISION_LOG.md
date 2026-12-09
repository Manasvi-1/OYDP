# Decision log

Architecture and delivery decisions with rationale. Newest first.

## 2026-12-09 — BB-01: Phase 1 synthetic engineering milestone vs release gates

**Decision:** Treat the **Phase 1 synthetic engineering milestone** as **closed** on `main` after PR **#63** (schema through migration **025**, active API OpenAPI **0.22.0**, walkthrough/guards refreshed for the 025 baseline). Keep **release / pilot qualification gates** explicitly **open**.

**What closed (synthetic engineering only):**

- Disposable-database synthetic Bengaluru Urban walkthrough and guard/integration path on active `apps/api` + `infra/db` through migration **025** ([`PHASE1_EXIT.md`](PHASE1_EXIT.md), [`PHASE1_PR4_SYNTHETIC_WALKTHROUGH.md`](PHASE1_PR4_SYNTHETIC_WALKTHROUGH.md)).
- Bounded evidence-graph projection, conflict/disposition workspace signals, MFA negatives on correction/export/scan for a valid non-MFA token, PostGIS **CI-proving** (#48), and Playwright browser CI (#49) as adjacent engineering lanes — not as production acceptance.
- Documented engine availability from merge history: E01 partial; E03 partial (diligence + hashed invitations + evidence requests, #62 / migration **025**); E04/E05 partial (passport versions + non-title ownership tasks, #60 / migration **024**).

**What remains open (release / pilot):**

- Live IdP enrollment, factor enrollment, and provider token revocation.
- Production malware scanner, production PostGIS acceptance, external immutable audit archive, privacy deletion/retention/restore, and independent security review.
- Broader evidence-graph depth, high-risk route/browser coverage beyond the synthetic journey, and full E03 case/offer/threaded-review/export workflows.
- Engines E02 and E06–E13 product workflows; E03–E05 remain non-title, non-transfer, non-legal-ownership commitments.

**Truth sources (prefer over narrative docs):**

1. `apps/api/openapi.json` / `apps/api/app/main.py` for API version.
2. `infra/db/` migration tree for schema ceiling.
3. GitHub merge history on `main` for engine availability.
4. [`ENGINE_REGISTER.md`](../ENGINE_REGISTER.md) for engine maturity wording.

**Rejected alternative:** Leave walkthrough “Not closed” wording as the only Phase 1 status — that conflates the synthetic engineering exit with unclosed release gates and recreates the documentation drift BB-01 fixes.

**Status:** Accepted for documentation and planning. Does **not** approve GA, production, title verification, or independent audit.

## 2026-11-11 — Merge main into interview branch before expanding scope

**Decision:** Reconcile `feat/interview-demo-workspace` with `origin/main` before further feature work and before treating PR #22 as security-complete on its tip.  
**Why:** Tip lacked SF-008 and the IDOR suite already on main; file overlap with interview commits was empty, so merge was low-risk.  
**Rejected alternative:** Land PR #22 then open a follow-up security PR only — would leave the long-lived interview branch defective for local continuity.  
**Status:** Accepted; merge commit `ed7b5b7`.

## 2026-11-11 — Route MFA tests stub authorized_db only

**Decision:** Add HTTP-level MFA negative tests that keep real `require_mfa` / JWKS verification and stub only `authorized_db`.  
**Why:** Integration suites often override MFA true; unit `require_mfa` tests never hit FastAPI wiring.  
**Rejected alternative:** Fake end-to-end success without DB — forbidden. Stubbing authz for MFA-denial paths does not claim tenant isolation.  
**Status:** Accepted; `test_mfa_route_gates.py`.

## 2026-11-11 — Merge eligibility under conflicting AGENTS vs user directive

**Decision:** Prefer stricter safety: merge only when PR is not draft, CI green, migrations reviewed (none added this session), no known critical security defects, and branch protection/approvals satisfied. If protection is absent, still require CI green and explicit eligibility; do not bypass required reviews if GitHub later enables them.  
**Status:** Standing rule for this execution directive.

## Prior standing decisions (repo)

| Decision | Rationale |
| --- | --- |
| Active authority is `apps/api` + `infra/db` | PR #16 consolidation; reference `oydp/` frozen |
| `scripts/migrate.py` rejects root `migrations/` | Prevent accidental schema mix |
| Claims remain `unverified`; reviews `title_effect=none` | No title/government claims |
| Document scanner None → quarantine forever until infra | Fail-closed over fake pass |
| Modular monolith; 13 engines remain commitments | Blueprint / AGENTS.md |
