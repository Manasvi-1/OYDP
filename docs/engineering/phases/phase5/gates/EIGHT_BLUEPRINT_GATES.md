# Eight blueprint gates — close-out register

**Close-out status:** all eight gates **open**.  
**Signed release decision:** none.  
**This file is not an approval.**

Blueprint §07 requires eight release gates before GA (`docs/reference/06-25_OYDP_Master_Consolidated_Blueprint-1-.txt`). The development roadmap restates them as a release board: launch does not occur because CI is green, and regional flags must disclose unsupported locations (`docs/reference/03-17_OYDP_Complete_Development_Roadmap-1-.txt`, section 05). `docs/ROADMAP.md` Milestone 5 leaves every box unchecked. `docs/engineering/RELEASE_READINESS.md` verdict remains: not ready for GA.

Baseline inspected: `078e5a605955cb2c2a3ac7675819d63bc96db6a6` on 2026-12-04. No gate test campaign was executed for this register.

## Gate table

| # | Gate | What the blueprint asks for | Evidence at this baseline | State | Closes only when |
| --- | --- | --- | --- | --- | --- |
| 1 | Thirteen real journeys | 13 actual end-to-end customer-facing engine journeys, with audited source limits | E01 partial private workspace (identity, unverified claims, grants, documents, graph, conflicts, dispositions, dedup candidates). E03 bounded diligence. E02 and E04–E13 `planned`. Engines page matches that split. No 13-journey script has been run. | **Open** | Each engine has a real journey on `apps/api` (and web where the journey is human), with source limits visible, and an executed test or recorded walkthrough. A design doc or the `/showcase` mockup does not count. |
| 2 | Legal and data-rights review | Data rights and a signed local legal source review | Sources S03–S16 are dated citations. `rights_status` stays unknown. No counsel memorandum is in the repo. Coverage matrix is unconfirmed for all four regions. | **Open** | Named counsel (or an equivalent accountable reviewer) signs a source-rights review per region actually enabled, including district rows for other Karnataka and a separate Telangana review for Hyderabad. |
| 3 | External security review | External security assessment and cross-tenant negative tests | Cross-tenant IDOR tests exist for the current member API and have historical CI evidence. That is an engineering control, not an external assessment. `SECURITY_STATUS.md` states it is not an independent audit. G-REVIEW is open. SF-003 and SF-006 remain blocked. | **Open** | A named external reviewer delivers written findings. Critical and high findings are fixed or explicitly accepted by that reviewer. New E11 and E13 surfaces are inside the reviewed scope. Automated pytest is not a substitute. |
| 4 | Privacy proof | Consent, deletion, export, and revocation evidence | `passport_export` consent can be granted and revoked for E01 export. No deletion, retention, legal-hold, or restore workflow (G-PRIVACY). No listing consent. No partner field grant. | **Open** | Executed tests show grant, narrow, revoke, export, delete-or-retain under a written policy, and failure after revoke, for member data and for any partner grant that exists. |
| 5 | AI and calculator evaluations | Grounded AI evaluation and finance/GIS calculator accuracy | E02, E07, E08, E09, E10 are `planned`. No evaluation set, no citation-accuracy score, no calculator parity test. `/decision` reads E01 fields; it is not an advisor and not a calculator. | **Open** | The engines exist, abstain on unknowns, and have recorded evaluations. Calculators are deterministic and tested, including sparse-data warnings. No guaranteed return, valuation, or approval. |
| 6 | Operational and recovery evidence | Operational logs, monitoring, backups, and restore drills | In-database audit ledger and outbox exist. External immutable sink is open (G-WORM). No SLO, backup, restore drill, or on-call record is in this tree. Process-local rate limit is not an operational control for abuse or extraction. | **Open** | A drill restores a known backup into a clean environment, with RPO/RTO written down and the result dated. Monitoring covers auth denials, partner-key denials, and audit delivery. Superuser bypass of database triggers is documented as residual unless the external sink exists. |
| 7 | Independent paid demand and unit economics | Paying demand and a viable unit-cost model, independent of house-price headlines | No signed customer, no paid pilot, no invoice, no measured activation. `docs/fundraising/FUNDER_PROPOSAL.md` records that the blueprint’s crore lines do not agree and refuses to adopt them as a market. The blueprint’s ₹1.0–3.5 crore GA band is explicitly tentative and needs quotes. | **Open** | Evidence of real willingness to pay that this company is allowed to collect, plus a cost model built from quotes. This register does **not** authorize charging anyone or buying services in order to create that evidence. |
| 8 | Dated cross-functional approvals | Dated owner approvals from engineering, security, legal, operations, and product | No signature block is filled. Milestone 5 “signed release decision” is unchecked. | **Open** | The five roles below sign **after** gates 1–7 are evidenced. A git commit by an agent is not a signature. |

Gate 3’s existing IDOR suite remains valuable and should be extended when E11 and E13 tables exist. Its presence does not close gate 3.

## Unsigned approval block (gate 8)

Leave blank until a human signs. Do not invent names or dates.

| Role | Name | Date | Decision (`approve` / `reject` / `defer`) | Scope they actually reviewed | Signature reference |
| --- | --- | --- | --- | --- | --- |
| Engineering | | | | | |
| Security | | | | | |
| Legal | | | | | |
| Operations | | | | | |
| Product | | | | | |

If a role defers, GA stays closed. One approval does not cover the other four.

## Separate authorization, restated

These are not gate 8, and gate 8 does not silently include them:

| Action | Authorized by this register |
| --- | --- |
| Public deployment, including a public demo beyond a private loopback | **No.** Needs its own authorization. |
| Paid services: pilots, cloud spend, licensed data, scanner, KMS, marketplace fees | **No.** Needs its own authorization. |
| Merge to `main` of this branch or of a later implementation branch | **No.** Needs its own authorization. Opening a pull request for review is a later decision and is not requested by this document. |

`docs/engineering/RELEASE_READINESS.md` already limits demonstration to a private pre-alpha Property Identity workspace on loopback, with unverified claims and fail-closed quarantine. Phase 5 does not widen that permission.

## What must not be used to mark a gate closed

- This register, the E11 package, the E13 package, or the coverage matrix.
- A green `api-smoke`, `database-security`, `web`, or reference `checks` workflow.
- The static `/showcase` page.
- Historical ledger counts (for example portable PostgreSQL runs recorded on earlier dates).
- An agent commit, a branch name, or a worktree path.
- Fundraising arithmetic.

## Dependency on Phases 0–4

Gates 1 and 5 cannot close while Phases 3 and 4 engines are still `planned`. Gate 4 cannot close on `passport_export` alone while Phase 2 privacy work is open. Gate 6 cannot close while Phase 2 leaves the audit sink and restore drills open. Gate 2 cannot close while the Phase 4/5 coverage matrix is unconfirmed. Gate 3 cannot close while Phase 2’s external review is open, even if later E11 and E13 tests are green. Gate 7 is commercial evidence, not an engineering phase. Gate 8 waits on the other seven.

Phase 5 network work (E11, E13) is additional scope inside gates 1, 3, and 4. Building it does not retire the earlier gates.
