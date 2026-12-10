# E06 — OYDP Real Estate Academy

**Phase position:** 5 of 6. After the E05 phase exit. Before E02.  
**Label:** `planned`.  
**Task status:** `NOT_STARTED`.  
**Blueprint GA contract:** five introductory tracks, reviewed lessons, quizzes, progress, synthetic deal exercises, and course-completion certificates.  
**Phase-3 slice:** one reviewed track, lessons, a deterministic quiz, per-subject progress, and a completion record whose text is non-accredited. The other four tracks stay planned until the same exit is repeated for them.

No lesson, enrollment, or certificate data exists on `afb5aef2e798155e0472222972ad10a038118d49`. The engines page says no academy workflow is implemented. Exit rows are in [EXIT_CRITERIA.md](EXIT_CRITERIA.md). The five-track GA contract is not met by publishing this file.

## Depends on

| Dependency | Kind | Why |
| --- | --- | --- |
| Shared authentication and tenant membership | Hard | Progress is per subject inside a tenant. Anonymous progress is not stored |
| E01–E05 phase exits | Phase-order predecessor for **content accuracy** | Lessons that describe product behavior must match what those packages actually shipped. A lesson must not teach title verification, because the product does not do that |
| E02 | Must not be a dependency | Academy content is a possible later corpus for the advisor. The advisor is not required to publish a lesson |
| A licensing body | Not a dependency | Certificates do not represent one |

## First slice

Authoring is a code-reviewed content bundle (markdown or structured JSON in the repo), not a model call at request time.

- Track id `lifecycle-intro` with a fixed lesson list.
- Each lesson has an id, title, body, and a `reviewed_at` date set by the commit that added it.
- Quiz items have stable ids, a prompt, and one correct choice stored server-side. The client submits choice ids. The server scores. The client does not send “I passed”.
- Progress rows: subject, tenant, lesson id, `completed_at`.
- Completion record, only when every lesson in the track is completed and the quiz score equals the published pass mark: a row with the statement “OYDP Academy completion record. Not a government, university, or professional licence.”
- Synthetic deal exercise: a fixture property described entirely in the lesson. It must not read customer property rows. It must not create a property in the caller’s tenant.

Web: an academy route visible to a signed-in member. The engines page may say partial for this one track after the exit tests pass. It keeps the other tracks on planned.

## Exit criteria

None are met.

| # | Exit | Negative |
| --- | --- | --- |
| F1 | Only members of the caller’s tenant read progress for their own subject | Another subject’s progress, including an admin who is not that subject, is not returned by the learner route. A separate author route is out of this slice |
| F2 | Score is computed only from server-side answers | Body field `passed: true` is rejected |
| F3 | Completion row is impossible until the track’s lessons and quiz pass mark are met | Direct insert via the API with a skipped lesson → 409 or 422, no certificate row |
| F4 | Completion payload includes the non-accredited statement as a constant | A client cannot set certificate title text |
| F5 | Lesson bodies render as text / sanitized markdown with no property data merged in | A lesson cannot interpolate another tenant’s claims |
| F6 | Synthetic exercise uses no `properties` read and no property create | Test spies or query assertions show the exercise handler does not touch property tables |
| F7 | Register copy: one track partial; five-track GA contract still planned; certificates are not official | “Accredited” or “bar” or “government certificate” fails review |
| F8 | Active tests executed for scoring, IDOR on progress, and the completion gate | Skipped tests do not count |

Tenant isolation here is subject-scoped progress, not property RLS. Do not stuff lessons into `properties`. If a future exercise needs a sandbox property, that is a new design with a dedicated tenant fixture, not the learner’s real properties.

## Security

- Content changes ship through git review. There is no unauthenticated author API in this slice.
- Quiz answers are not accepted from a query string that gets logged in access logs; use a JSON body.
- Rate-limit quiz submit so a member cannot brute-force a short quiz unnoticed. Record attempt counts.
- Completion records are append-only. Revoking a lesson in a later commit does not rewrite old completion rows; it stops new ones until the learner meets the new set. Say that in the record notice.

## Non-goals

- Five tracks in the first exit. The GA number remains a commitment, not a claim of content that is not in the repo.
- Continuing professional education, university credit, or a licence to practice law or brokerage.
- Personalised legal advice inside a lesson.
- Training the advisor by scraping the web (E02 has its own corpus rules).
- Using real customer evidence as quiz material.
