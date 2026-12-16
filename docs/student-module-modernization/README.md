# Student Module ERP Functional Modernization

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

Latest full-repository regression: **951 passed, 8 failed** (959 collected). All eight failures are unmodified platform-route presentation assertions and the first reproduces in isolation; they remain outside Student Module scope. The relevant Student/Fees/Exam/route/migration/Inventory-isolation suite passes **629 tests**. See `TEST_RESULTS.md` for commands and failure names.

Phase 0 assessment is documented. Local implementation slices cover selected work in Phases 1 through 6: corrected Active/Blocked transitions and reasoned history (production use requires migration 081), Classes-owned promotion and allocation integrity, forward-only same-year class movement history (migration 082), calendar-year synchronization for the legacy class allocation bridge in Students and Fees, Parents Register relationship presentation, Student Directory pagination/print scope and search alignment with the Admission Book, gender/category and historical placement-year filters with filter-preserving paging/print, Student Profile Attendance integration and a bounded Activity timeline, permission-aware report-card links, the admin-only Data Quality report with required-field checks (including category) and review-only same-school duplicate birth-certificate checks, and selected-student Uniform issuance with catalog-price validation, atomic stock/receipt/debit/ledger posting, inventory setup feedback, a single school-scoped catalog/stock read, direct item-name submission, unavailable-stock controls, and the existing Flask-WTF CSRF check. Uniform financial posting now delegates to FeesService and supports the configured same-school Uniform votehead; live production account mapping and reconciliation remain unverified. Student Profile tabs preserve the selected panel in the URL and keep other query filters. Fee and uniform profile data/actions now follow the existing school-level Fees and Inventory Uniform module grants; unauthorized sections are not queried or rendered. Automated route coverage now verifies Students-only, Fees-only, and Inventory-Uniform-only views independently. Bulk admission preview and server finalization share required-field normalization; gender/category defaults are removed, in-file duplicate admission numbers are flagged, Transport requires a valid active same-school route, and the existing finalization summary includes bounded row failure details. The latest broad Student/exam/route/migration/inventory-isolation suite passed **629 tests** in 76.90 seconds. Phase 2 remains partial: same-year movements are now captured going forward, but individual promotion/repetition/correction workflows are not represented by the current owner-module routes. Phase 6 includes a read-only Activity tab assembled from the profile's already-loaded dated histories; Student clearance, document management, and other missing workflows remain deferred pending verified business/security requirements. Phase 7 verification is still in progress. Migration 081's checksum and resulting schema shape have been validated on local MariaDB 10.11.18; migration 082's DDL, resulting schema shape, and shared writer commit/rollback behavior have been validated on the explicitly approved local MariaDB test database using synthetic identifiers; the temporary test table was dropped after cleanup. Neither migration has been applied to production. Manual browser and Admission/Parents Register print review, authenticated bulk-import correction/finalization, safe role-account checks, production performance, undiscovered uniform API client compatibility, uniqueness and integration expectations for uniform receipt references, and live uniform fee-ledger/account reconciliation remain release requirements. No merge or deployment is authorized by this work.

Latest admission/data-quality follow-up: the Admission Register route supplies its print timestamp and resolves multiple legacy-current allocations to one latest calendar-year placement per student. Manual and bulk admission preserve a supplied guardian phone when guardian name is blank, including reuse of same-school phone matches. Bulk CSV preview and finalization enforce the reviewed required fields, normalize supported gender/category values, flag in-file duplicate admission numbers, and show bounded row failure reasons with original CSV line numbers after submission. The latest full relevant regression run passed **629 tests** in 76.90 seconds. Admission Book date/timestamp formatting and consistent print column sizing have focused regression coverage; no browser page count is claimed. Authenticated browser import and sanitized browser PDF attempts remain unverified; the PDF attempts failed during local browser startup, so print pagination remains open. The uniform form now sends the catalog item name directly from a data attribute, disables items without an active-school stock record or available quantity, and the GET/POST use same-school item data locally. The production screenshot still shows the pre-change generic rejection, so deployment revision and exact submitted item/data remain unverified. The profile now hides Fees and uniform detail without their grants; automated tests cover Students-only and each grant independently, while role-account browser confirmation remains pending.

### Branch and deployment state

The application change is committed locally as `0175a80`, with a separate release-state documentation commit, on `fix/student-profile-tabs`; the branch is two commits ahead of `origin/fix/student-profile-tabs`. Neither commit has been pushed or deployed. The latest uniform screenshot still shows the earlier deployed behavior and does not prove whether a stock-positive item fails. No production database state has been checked. Deployment remains gated on the listed migration, accounting, browser, role and print acceptance items.
