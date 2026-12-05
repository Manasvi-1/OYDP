# Coverage confirmation matrix

**Confirmation status of every launch region:** unconfirmed.  
**Evidence label:** `planned` policy record. This matrix does not enable a region, a feature flag, or a legal-answer badge.

Controlling text is blueprint §03 “Four-region evidence and rollout policy” in `docs/reference/06-25_OYDP_Master_Consolidated_Blueprint-1-.txt` (design baseline 2026-10-16). Launch geography is Bengaluru Urban, Bengaluru Rural, other Karnataka districts, and Hyderabad. Official systems are independent authorities. Citations S03–S09 are not data licenses and not API integrations.

Baseline: `origin/main` @ `afb5aef2e798155e0472222972ad10a038118d49` (refreshed 2026-12-05; supersedes the `078e5a6` date in PR #54).

## What the code does today

Property and evidence-source jurisdiction is a required string of 1–100 characters (`infra/db/001`, `infra/db/008`, `infra/db/012`). The new-property form placeholder is “Example: Bengaluru Urban” (`apps/web/app/properties/new/page.tsx`). That placeholder is an example, not a detector. Nothing in `apps/api` or `infra/db` checks a polygon, a corporation, a planning authority, a gram panchayat, a district checklist, GHMC, HMDA, or a Telugu string. No migration under `infra/db` defines a `geometry` or `geography` column. `rights_status` on evidence sources stays unknown. The product copy on create already says a label and jurisdiction do not verify title, survey the plot, or connect a government portal.

Active database security on this commit ran as `apps/api + infra/db on PostGIS 16` and concluded success ([47390576411](https://github.com/Manasvi-1/OYDP/actions/runs/47390576411)). T-NEXT-009 is **CI-proving** on that lane. The image choice does not detect a region. It does not confirm any row below.

`apps/web/e2e/journey.spec.mjs` types the strings `Bengaluru Urban` and `Hyderabad` into the jurisdiction field. Those strings are fixture labels. The spec does not assert a corporation, GHMC, HMDA, a district checklist, or a Telugu string. Typing them is not confirmation of region A or region D.

Until a row below moves to **confirmed**, product behavior may store the user’s string and must not:

- select Bengaluru Urban rules because the string contains “Bengaluru” or “Urban”;
- treat a plotted layout in Bengaluru Rural as an authoritative parcel;
- show a legal-answer badge for any Karnataka district;
- apply a Karnataka rule pack to a Hyderabad property;
- claim Bhoomi, E-Swathu, e-Aasthi, Karnataka RERA, Bhu Bharati, Telangana RERA, GHMC, or HMDA connectivity.

Phase 4 (E07 and the spatial twin) is `planned`. This matrix cannot be confirmed by a Phase 5 document while those engines and the legal review are open.

## Matrix

| ID | Region | First safe workflow in the blueprint | Primary dependency the blueprint names | Code evidence at baseline | Confirmation | What a later confirmation must include |
| --- | --- | --- | --- | --- | --- | --- |
| A | Bengaluru Urban | Resale apartment / owner passport first | Local corporation, planning authority, and property type determined by **polygon**, not string matching | Free-text jurisdiction only. No polygon column. PostGIS CI does not select a corporation or a planning authority. No owner-passport product (E04 is `planned`; `passport_export` is an E01 consent purpose). | **Unconfirmed** | Reviewed polygon source, authority map, property-type rule, and a statement of which sources are unsupported. Human legal review recorded under gate 2. |
| B | Bengaluru Rural | Owner documents and adviser. Plotting only as clearly conceptual | Survey and gram panchayat limits, conversion, planning zone. No assumed authoritative parcel API | No survey, panchayat, conversion, or zone model. No conceptual-plotting workflow (E09 is `planned`). | **Unconfirmed** | Owner-record path that stays inside E01 document quarantine; adviser path that does not answer as a lawyer; any plot shown only with a persistent “conceptual, not surveyed or approved” constraint. Explicit non-integration with a parcel API. |
| C | Other Karnataka districts | Software functions may exist. Official review only where **that district’s** rules are approved | District-by-district source and professional-capacity checklist **before** any legal-answer badge | No district table. No checklist. No legal-answer badge, and none may be added as a default. | **Unconfirmed** for every district | One row per district actually proposed, each with source list, professional-capacity note, reviewer, and date. Districts without a row stay on the unsupported disclosure. A statewide “Karnataka” flag is not confirmation. |
| D | Hyderabad | Buyer/seller flow plus owner passport; localized property diligence | Telangana-specific statutes, GHMC/HMDA applicability, Telugu QA. **No reuse of Karnataka rules** | No Telangana statute pack, no GHMC/HMDA applicability flag, no Telugu QA record. E03 diligence is bounded notes, not localized Hyderabad diligence. | **Unconfirmed** | Separate Telangana source review (S07, S08, S09 are starting citations, not clearance). Authority applicability for GHMC and HMDA marked applicable or not applicable with a reason. Telugu QA of the strings a resident sees on that workflow, with reviewer and date. A test that a Bengaluru rule id cannot resolve for a Hyderabad property. |

## District checklist (region C)

No district is approved. The table is the shape a later review must fill. Empty cells are intentional.

| District | Sources reviewed | Professional capacity | Legal-answer badge | Reviewer | Date | Result |
| --- | --- | --- | --- | --- | --- | --- |
| — | — | — | Off | — | — | Unconfirmed. No district row exists in the product. |

Do not copy a Bengaluru Urban decision into this table.

## Hyderabad applicability (region D)

| Question | Required answer before confirmation | Answer on this baseline |
| --- | --- | --- |
| Which Telangana statutes were reviewed for the workflow? | Named statutes, dates, counsel | Not reviewed |
| Does GHMC apply to the property? | Yes/no from a polygon or an equivalent reviewed method, never from the substring “Hyderabad” alone | Not implemented |
| Does HMDA apply to the property? | Same | Not implemented |
| Were resident-facing strings reviewed in Telugu? | Reviewer, date, screen list | No Telugu QA record |
| Can a Karnataka rule identifier load for this property? | Must fail closed | No rule engine exists; string jurisdiction does not prevent a future mistake. The future engine has to test this. |

## Relationship to other phases

- Phase 0–1 evidence can be stored against a jurisdiction **string**. That is not regional confirmation.
- Phase 2 privacy and security gates apply in every region. Closing them in one city does not confirm another.
- Phase 3 owner passport and Phase 4 GIS/valuation/layout/feasibility are the workflows this matrix is waiting on. They are `planned`.
- Phase 5 E11 listings and E13 partner reads must repeat the unsupported-source disclosure of the property’s region. An unconfirmed region can only be described as an unverified user-supplied jurisdiction string.

## Authorization

Turning on a region in production, buying map or registry data, and merging a coverage change to `main` require separate authorization. This file does not flip any flag.
