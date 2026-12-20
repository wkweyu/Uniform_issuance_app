# Student Module ERP Functional Modernization

## Functional Expansion SM2

The evidence-backed repository capability audit and consolidated proposal for passport photos/documents, student cards, leave passes, lifecycle, clearance, certificates, alumni/readmission, welfare, pickup, completeness, reports, and profile integration is in [SM2_CAPABILITY_AUDIT_AND_PROPOSAL.md](SM2_CAPABILITY_AUDIT_AND_PROPOSAL.md). It is an audit/proposal only: no code, schema, database, or production changes were made. Review that proposal before authorizing an SM2 implementation milestone.

## Objective

Mature the existing Student module as a cohesive ERP workspace by consolidating proven capabilities, improving cross-module access, and fixing verified operational gaps while preserving existing business behavior and data.

## Guiding principle

This is an ERP modernization, not a feature rewrite. Prefer reorganizing, surfacing, and improving existing information before introducing functionality. Existing workflows should become easier to discover and faster to use rather than being replaced.

## Change authorization boundary

The current user-provided ERP modernization specification expands the original presentation-only scope to include evidence-backed functional improvements across Student workflows and existing integrations. This includes route/service/query changes and, only where existing structures cannot reasonably meet a verified requirement, additive backward-compatible migrations under the migration rules in the specification.

Before each change, inspect and reuse the current owner module, route, service, data model, permissions and tests. Do not create parallel workflows or alter authoritative calculations. Preserve existing URLs and direct admission behavior wherever possible.

The following remain outside this implementation authorization:

- Destructive or incompatible schema changes.
- Production database migrations or writes.
- Changes to Render environment variables or credentials.
- Merge to `main`, production deployment, or release publication.
- Authentication or permission weakening.

These require separate explicit authorization. Keep the work on the current feature branch and preserve all pre-existing unrelated worktree changes.

## Compatibility contract

Throughout this modernization:

- Existing routes, endpoints, URLs, and deep links: preserved wherever possible; any required change must be evidence-backed and tested.
- Existing identifiers, data, permissions, authentication, transaction semantics, validation and submission behavior: preserved unless a verified defect requires a scoped correction.
- Existing fields, actions, reports, filters and workflows: retained and made easier to discover.
- Cross-module data remains owned by its current authoritative service.
- No frontend framework is introduced; Jinja remains in use.

## Scope

Included: capability assessment and evidence-backed modernization for student identity/lifecycle, directory, admission/registers, class enrolment/progression, parents/guardians, profile integrations, attendance, fees/finance, exams/subjects, uniform issuance, transport, documents, data quality, clearance and reporting where actual repository capabilities justify the work.

Do not create empty tabs, placeholder features, fictional data, duplicate module records or speculative lifecycle states. For missing capabilities, record the gap and implement only where requirements, data ownership, permissions, storage and acceptance criteria are sufficiently established.

## Implementation phases

0. Existing capability and integration assessment.
1. Student master record and lifecycle.
2. Academic enrolment, progression and bulk operations.
3. Parents, guardians and family management.
4. Admissions, documents and student data quality.
5. Student 360 workspace and operational integrations.
6. Student movement, clearance, reporting and analytics.
7. Final regression, accessibility, performance, print and documentation verification.

Use focused, reviewable change sets. Complete the relevant preservation and acceptance checklist and record test evidence for each change. Do not mark a capability complete while browser, permission, print or accounting checks required by its acceptance criteria remain unverified.

## Release and ownership

- Responsible developer/reviewer: TBD.
- Release version: TBD.
- Local branch: recorded in `STUDENT_MODULE_GAP_ANALYSIS.md`.
- Release target/version: not selected.
- Production merge/deployment: not authorized by this work request.

See the files in this directory for baseline inventory, impact, design decisions, data display, privacy, testing, and release evidence.

## Current progress - 2026-12-17

The latest full-repository regression passed **1,019 tests and failed 8** in 188.37 seconds; all failures were platform-route presentation assertions in `tests/test_platform_routes.py`, which was not modified. The current Student, register, and Inventory route/service suites passed **578 tests** after the mobile table-scroll correction. A later focused profile/uniform/register run passed **8 tests**. Isolated Edge checks verified profile tab click/ArrowRight behavior and keyboard access to the end of both register tables at a 390px CSS viewport, with no document-level horizontal overflow. Fresh synthetic print-CSS checks produced 21 A4 landscape pages for 500 Admission rows and 56 pages for 1,271 Parents rows; current route output and visual print review remain unverified. These checks do not replace authenticated role, touch-device, live uniform-accounting, or performance verification. See `TEST_RESULTS.md` for commands and details.

Phase 0 assessment is documented. Local implementation slices cover selected work in Phases 1 through 6: corrected Active/Blocked transitions and reasoned history (production use requires migration 081), Classes-owned whole-class and selected-student promotion with an explicit grade-repetition decision, forward-only same-year class movement history (migration 082), calendar-year synchronization for the legacy class allocation bridge in Students and Fees, Parents Register family presentation plus 50-guardian screen pagination with filter-preserving navigation and a full-filtered-result print view, Admission Book 50-row screen pagination with filter-preserving navigation and complete filtered printing, Student Directory pagination/print scope and search alignment with the Admission Book, gender/category and historical placement-year filters with filter-preserving paging/print, Student Profile Attendance integration and a bounded Activity timeline, permission-aware report-card links, the admin-only Data Quality report with required-field checks (including category) and review-only same-school duplicate birth-certificate checks, and selected-student Uniform issuance with catalog-price validation, atomic stock/receipt/debit/ledger posting, inventory setup feedback, a single school-scoped catalog/stock read, stable inventory-ID submission, unavailable-stock controls, and the existing Flask-WTF CSRF check. Uniform financial posting delegates to FeesService and supports the configured same-school Uniform votehead; live production account mapping and reconciliation remain unverified. Student Profile tabs preserve the selected panel in the URL and keep other query filters. Fee and uniform profile data/actions follow the existing school-level Fees and Inventory Uniform module grants; unauthorized sections are not queried or rendered. Automated route coverage verifies Students-only, Fees-only, and Inventory-Uniform-only views independently. Bulk admission preview and server finalization share required-field normalization; gender/category defaults are removed, in-file duplicate admission numbers are flagged, Transport requires a valid active same-school route, and the existing finalization summary includes bounded row failure details. The latest broad Student/Fees/Exam/route/migration/inventory-isolation suite passed **659 tests**. Focused follow-ups passed **21 promotion/repetition tests**, **7 stable-ID/register-layout tests**, **7 Parents Register paging/print tests**, **4 issuance tests** after the missing-ID payload correction, and **1 issuance test** verifying that a valid inventory ID can resolve the canonical item name without relying on the submitted display name. Phase 2 remains partial: selected cross-year promotion and repetition are implemented locally; reversal, transfer, and withdrawal workflows are not verified. Phase 6 includes a read-only Activity tab assembled from the profile's already-loaded dated histories; Student clearance, document management, and other missing workflows remain deferred pending verified business/security requirements. Phase 7 verification is in progress. Sanitized Edge screenshot and print comparisons exist for earlier Admission and Parents layouts; current Admission Book pagination and Parents pagination/print-view screenshots, authenticated/live-data behavior, role checks, bulk-import correction/finalization, production performance, uniform receipt-reference compatibility and live fee-ledger/account reconciliation remain release requirements. Migration 081's checksum/schema shape were validated on local MariaDB 10.11.18; migration 082's DDL, schema shape and shared writer commit/rollback behavior were validated on the explicitly approved local MariaDB test database using synthetic identifiers; the temporary test table was dropped after cleanup. Neither migration has been applied to production. No merge or deployment is authorized by this work.

Latest admission/data-quality follow-up: the Admission Register route supplies its print timestamp and resolves multiple legacy-current allocations to one latest calendar-year placement per student. Manual and bulk admission preserve a supplied guardian phone when guardian name is blank, including reuse of same-school phone matches. Bulk CSV preview and finalization enforce the reviewed required fields, normalize supported gender/category values, flag in-file duplicate admission numbers, and show bounded row failure reasons with original CSV line numbers after submission. Existing sanitized Edge captures and print PDFs cover earlier Admission and Parents layouts; both the Admission Book paging/print handoff and Parents paging/print handoff postdate those captures and need browser refresh. The prior synthetic print sample rendered 1,271 Parents Register rows to 80 pages after layout improvements; the current full-filtered print remains complete and may still be large. New Parents service/route checks cover paging, filter preservation, full-result printing, date validation and page query bounds (**7 focused tests**); the broader relevant suite passes **659 tests**. The Admission Book screen now pages at 50 rows and the separate print view requests all filtered rows; six focused service/route tests cover the change. Existing captures predate these controls. This is not a browser/PDF review of the new pagination behavior; both Edge and Chrome headless attempts failed with Windows access-denied IPC errors. The current uncommitted uniform form sends the stable inventory item ID, and the service checks that ID within the active school before using the database item name for pricing and accounting. Source inspection of the previously reported Render commit `0af040e` confirms its issuance path looks up stock by item name and emits the generic error shown in the screenshot. The ID-based worktree implementation now also resolves the canonical item name if the client omits its display-name field; this additional regression is included in the latest 659-test run. The change is not deployed and the current live Render revision, production rows, and accounting remain unverified. The profile hides Fees and uniform details without their grants; automated tests cover Students-only and each grant independently, while role-account browser confirmation remains pending.

Latest targeted follow-up: the Student Directory's selected-year query now requires an actual matching modern or legacy allocation for each returned learner, not merely an academic-year row for the school. The profile now applies context-aware missing-value labels and formats the official print timestamp with its existing date formatter. Active/Blocked labels and filters now follow the existing service's canonical/legacy binary mapping. The latest complete relevant suite passed **676 tests**. Populated-MariaDB historical results and the live uniform issuance fix remain unverified; the screenshot is consistent with the previously inspected name-only deployed path.

Admission-number review confirmed that the current repository schema retains a global `studentinfo.AdmNo` primary key after adding `school_id`; generation is school-sequenced, but duplicate collision checks must remain global for compatibility with existing references. Four focused checks passed, covering numeric collision skipping, manual admission, bulk admission and cross-school collision rejection with lock release. Production schema shape remains unverified.

### Branch and deployment state

This paragraph was superseded by the release and audit notes below. At the 2026-12-20 repository check, local `fix/student-profile-tabs` was at `b463e92` and matched its remote branch; local `main` was 19 commits behind its remote-tracking ref. GitHub reports PR #62 merged at `7c749f0048e14f88e8a1c40299508826cadb7a3a`. No current Render revision could be verified from this workspace. Production migration state, backup/restore verification, staging validation, authenticated acceptance checks, and live uniform accounting reconciliation remain unverified.

## Release stabilization snapshot - 2026-12-20

This dated snapshot is authoritative for branch and release facts and supersedes the earlier 2026-12-17 branch/deployment paragraph above. Earlier feature evidence remains useful but is not a current production acceptance result.

- GitHub reports PR #62 merged on 2026-12-20 at `7c749f0048e14f88e8a1c40299508826cadb7a3a`; the feature head is `b463e92e27543676742c9dd8aa5cc49bf5315003`. This local checkout's `main` is stale and no current Render revision was available to verify.
- GitHub Actions execution is unavailable due to a confirmed billing restriction. The owner has deferred billing resolution; this is not treated as an application defect. The equivalent full local smoke workflow was not run because this workspace lacks MariaDB 10.11.18/Docker and an approved isolated test database. See the alternative validation record in `TEST_RESULTS.md`.
- The focused local Student/Fees/Exam/route/migration/Inventory/Attendance suite passed **715 tests** on 2026-12-20 in 128.51 seconds.
- Migrations 081 and 082 are additive `CREATE TABLE IF NOT EXISTS` statements for new InnoDB history tables, ordered after migration 080 and each other. They have local MariaDB 10.11.18 validation evidence, but no representative staging run or production application. The live Render checkout reported by the operator did not contain either migration file.
- A verified production backup/restore, production schema inspection, permanent Render-to-EcoWebHosting connectivity mitigation, live financial reconciliation, and the authenticated browser/print/role acceptance checks remain unverified.
- Historical recommendation at the time: **NO-GO** for production migration, merge, or deploy until an approved full smoke validation and the migration, backup, database-connectivity, and critical acceptance gates were evidenced. The PR was later merged; deployment and production schema acceptance are still not verified.

Latest broad focused regression refresh (2026-12-17): **578 passed** across the Student route integration, Inventory isolation, and Student service test files. A follow-up profile/uniform/register subset passed **8 tests**. Exact-viewport synthetic Edge checks confirm 390px document width and keyboard scrolling for both registers after the Admission CSS correction. Authenticated role and live-data behavior, touch interaction, print, production migration, and accounting checks listed in `KNOWN_LIMITATIONS.md` remain outstanding; Phase 7 is active.

Uniform issuance follow-up: the empty-catalog warning now offers admins a direct route to manage uniform prices. Focused visibility and profile-handoff coverage passed (**5 tests**). This still does not verify actual school catalog rows or live billing reconciliation.

Student Profile follow-up: exposed the existing Admission Form print route in the profile quick actions. Route/render coverage passed (**1 test**); browser/print output review remains pending.

Student Directory follow-up: added malformed and reversed admission-date range handling, preserving the remaining filters. Focused route/render coverage passed (**4 tests**); browser validation is still open.


Latest template route audit: eleven Student, register, admission, promotion and uniform templates have no unresolved literal `url_for` endpoint names. Fixed the stock page, uniform submit, promotion navigation, and Student Edit discard links without changing public route paths. The route and inventory suites passed 508 tests after these fixes; browser checks, production migration rollout and live accounting verification remain pending.

## Presentation audit and follow-up — 2026-12-20

The presentation-only audit found that Student-scoped shared CSS is linked by `base.html` for Student blueprint requests and its classes are used by the active Directory, Profile, Admission Book and Parents Register templates. This is source evidence only; the deployed Render revision and actual computed styles remain unverified.

Two register templates had mobile overrides that forced 1120px/1050px tables and bypassed the shared stacked-record layout. Those overrides and redundant horizontal-scroll wrappers were removed. Existing data labels, fields, links and print rules remain. The Profile identity card was compacted, and its desktop grid now gives the information workspace more width while stacking below 1024px. Permission-dependent tabs auto-fit; Profile data, routes, permissions and actions were not changed.

The focused Student and blueprint route/render suite passed **344 tests** on 2026-12-20. This does not substitute for browser review. No Playwright, Selenium or accessible browser command was available in the local environment; target-size screenshots, computed styles, mobile overflow, current print output, and deployed asset verification remain incomplete. See the presentation requirement audit, impact matrix and preservation checklist for exact status.

The following remain genuine capability gaps or gated checks rather than completed presentation items: student document management, transfer/withdrawal/graduation/clearance workflows, multi-guardian relationship roles, production migration readiness and live uniform/account reconciliation. These require backend/schema/business rules or production evidence and were not changed by the presentation-only task.

## SM2.1 private student files

Student photographs and supporting documents are stored outside the public static tree. Local development uses `STUDENT_STORAGE_BACKEND=local` and `STUDENT_STORAGE_LOCAL_ROOT` (keep this on an access-controlled persistent volume). Hosted environments must use an S3-compatible private bucket with `STUDENT_STORAGE_BACKEND=s3`, `STUDENT_STORAGE_BUCKET`, `STUDENT_STORAGE_REGION`, and the provider's secret credentials. Set `STUDENT_STORAGE_ENDPOINT_URL` only for providers that require a custom S3 endpoint. Never make the bucket public or expose credentials in source control. Upload size defaults to 10 MiB and can be changed with `STUDENT_FILE_MAX_BYTES`.

Run guarded migration 083 in an approved non-production environment before exercising the feature. Grant document permissions individually through Manage Users → Modules; all actions are denied unless granted, and the user must also hold the Students module. Production migration/deployment and browser acceptance remain separate approval gates.
