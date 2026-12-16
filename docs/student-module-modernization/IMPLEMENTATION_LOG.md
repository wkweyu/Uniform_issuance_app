# Implementation Log

Chronological record of modernization work. Do not record a phase as complete until its changes and evidence are reviewed.

## 2026-12-14 — Documentation baseline started

- Inspected current Student routes, templates, service methods, and relevant test files.
- Confirmed the working tree contains many pre-existing unrelated modifications and untracked files. They are not part of this modernization and must not be staged or overwritten.
- Confirmed `tests/test_students.py` exists, contrary to a historical regression note.
- Created the modernization specification documents in this directory and shared design/agent guidance under `docs/`.
- No application code, templates, tests, database, or production environment changed.
- Tests not run; this documentation-only step does not claim test or visual verification.

## 2026-12-14 — PR 1 foundation (in progress)

- Added `static/css/student-erp.css` with scoped tokens and reusable page, card, toolbar, button, form-control, table, badge, and empty-state styles.
- Loaded the stylesheet conditionally for the `students` blueprint and added a Student-only body class in `templates/base.html`.
- Added a narrow `.gitignore` exception so the new Student stylesheet is trackable while the rest of `/static/` remains ignored. Existing logo exemptions were preserved.
- Preserved the existing favicon edit in `templates/base.html`; did not change the pre-existing edit itself.
- Did not alter shared navigation or school-logo rendering. The broken logo may be caused by tenant-specific `school.school_logo` configuration; replacing it without verification could remove valid school branding.
- No routes, controllers, services, models, queries, permissions, schema, or business behavior changed.
- Targeted tests: `python -m pytest tests/test_students.py tests/test_blueprint_route_integration.py -q` — 220 passed. Pytest emitted a cache permission warning for the pre-existing `.pytest_cache`; no cache permissions were changed.
- Visual adoption and screenshot comparison are pending. This is a foundation slice, not a completed visual redesign.

## 2026-12-14 — Student Directory slice (in progress)

- Replaced the oversize directory heading and grouped existing actions using Student-scoped styles.
- Kept current search/filter parameters and selection controls; added accessible labels to search, filters, selection, and edit controls.
- Removed the fixed-height inner scroll. Desktop remains a table; at widths up to 800px the same fields render as labeled record cards without horizontal scrolling.
- Updated missing gender/route/date display labels and formatted valid admission dates as `DD MMM YYYY`; stored values and business logic were not changed.
- Changed the result caption from “of total students” to “Students in results” because the current service does not supply a true total count.
- Preserved the existing print and selection toolbar behavior; no bulk-selection logic or endpoint was changed.
- Jinja template compilation succeeded. Targeted Student/service and route integration tests: 220 passed. Pytest cache warning is recorded above.
- Manual viewport, role, print, and screenshot checks remain pending; do not treat this slice as production-ready until reviewed.

## 2026-12-14 — Admission and Parents registers (in progress)

- Applied shared page headings, actions, filter controls, table styling, and existing-state badges to both register templates.
- Preserved current search/date filter parameters, links, columns, print header/footer, and print actions.
- Added data labels and responsive record-card presentation at tablet/mobile widths to avoid horizontal scrolling while keeping all fields available.
- Replaced existing empty-value placeholders where the source is absent; numeric zero remains visible.
- Corrected a CSS alignment declaration for guardian child badges.
- Jinja compilation and targeted tests are running/recorded in `TEST_RESULTS.md` after completion.
- Manual responsive/print review and role/privacy review remain pending.

## Future entries

For each PR record: date, PR/commit, files changed, page(s), authorization boundary check, validation evidence, reviewer, known limitations, and rollback reference.

## 2026-12-14 — Functional modernization reassessment and lifecycle correction

- Re-read the user's ERP Functional Modernization specification and expanded the existing scope/docs rather than creating a competing planning framework.
- Recorded branch `fix/student-profile-tabs`, starting HEAD `541f3336782f20dcb043474a388ed04e2522727a`, and the pre-existing unrelated modified/untracked worktree files. No unrelated file was staged, overwritten or cleaned.
- Repository assessment verified existing direct/bulk admission, admission register date/class/status filters, parent/sibling grouping, modern and legacy class history, Classes-owned batch promotion, profile academic/fee/uniform/subject/exam data, Attendance records/reporting, Transport assignment, and tenant-scoped service patterns. Full evidence and limitations are in `STUDENT_MODULE_GAP_ANALYSIS.md`.
- Identified that student status uses only the existing `blocked` flag. For a legacy `NULL`/blank value, the previous admin toggle wrote `NO`, although list logic treated the row as active. Updated `StudentService.toggle_status` so a non-blocked value transitions to `YES`; affirmative blocked values transition to `NO`. No status vocabulary, URL, permission, or schema changed.
- Added parameterized regression coverage for `NO`, `YES`, `NULL`, and blank status values plus SQL-level checks for admission-register completeness/filters and parent-register date/child aggregation. `python -m pytest tests/test_students.py tests/test_blueprint_route_integration.py -q -p no:cacheprovider`: **226 passed** in the final focused run. The immediate status-only run was 224 passed; baseline before the correction was 220 passed.
- Confirmed locally that raw `DB_PASSWORD` components are supplied to SQLAlchemy `URL.create`; a synthetic password containing `@` round-tripped correctly without exposing a password. This does not reveal or validate Render's live environment. The supplied application trace remains a TCP timeout before MySQL authentication.
- Uniform issuance profile action and receipt history are already present in the current source. The inspected `/submit_issuance` path records inventory movement and `uniform_receipts`, but has no Fees/Finance posting call. This conflicts with the operator's understanding that issuance is billed. No financial changes were made; reconcile the deployed revision/database-side behavior before touching billing.
- No local authenticated browser was available. Print output, deployed branch parity, safe role checks, live Attendance report parity, document storage, lifecycle exit workflows and safe production performance remain unverified or open as recorded in the assessment/backlog.
- No production DB migration/write, Render setting change, merge or deployment was performed.

## 2026-12-14 — Parents Register family navigation

- Reworked `StudentService.get_parents_register` to return structured child rows rather than concatenated display strings. Each linked child includes the admission number, full name, current class when available, and the existing active/blocked flag.
- Kept guardian search, registration-date range, school scope, relationship key fallback, route and permission unchanged. Current class is read from the existing modern allocation first, with the latest legacy allocation as fallback.
- Updated the Enrolled Children register chips to link to the existing Student Profile route and retain readable, clickable details; print styles render the same information without link styling.
- Added regression coverage for multiple children on one guardian, class/status mapping, tenant scope and the existing keyword/date filters. No database or financial writes were introduced.
- Automated test and template compilation results are recorded in `TEST_RESULTS.md`; browser/print review is still pending.

## 2026-12-14 — Student Profile workspace (in progress)

- Applied the shared Student page, card, button, status badge, and compact spacing styles to the existing profile composition.
- Kept existing identity, guardian, siblings, academic history, fee summary/breakdown/payments, uniforms, subjects, exams, edit, print, and status controls in place.
- Preserved existing route targets, form action and CSRF token, and the five profile section identifiers.
- Made fee tables use labeled responsive record cards on narrow screens while retaining all columns and values.
- Added tab/tabpanel semantics and Left/Right/Home/End keyboard navigation. Existing click-to-switch behavior remains.
- Improved missing-value presentation for selected profile and printed guardian fields while retaining numeric zero values; no source values or business rules changed.
- Compiled all four changed Student Jinja templates successfully. Targeted tests are running; record the result below when complete.
- Manual visual, keyboard, role, responsive, and print review remain pending because no browser preview was available in this workspace.

## 2026-12-14 — Admission, edit, and bulk import screens (in progress)

- Applied shared page headings, cards, buttons, form-control focus states, and compact spacing to manual admission and student edit forms.
- Kept the admission wizard steps, IDs, validation handlers, submit handler, all existing form names/required markers, and CSRF inputs unchanged.
- Applied shared layout and status badges to CSV upload and preview screens. Preview rows switch to labeled editable cards on narrow screens while retaining all columns and form controls.
- Preserved upload/download URLs, confirmation/cancel actions, hidden fields, and row removal behavior. Added accessible labels for the upload control and row removal button.
- No routes, controllers, services, models, queries, permissions, schema, or workflow rules changed.
- All eight changed Student Jinja templates compiled successfully. Targeted Student and route integration tests: 220 passed; the existing pytest cache access warning remains.
- Manual responsive, keyboard, validation, print, and role review remain pending.

## 2026-12-14 — Student profile tab behavior correction

- Follow-up review against the planned profile workspace found that the profile tabs depended on inline click handlers and toggling Tailwind's `.hidden` class. The guardian and siblings cards also remained permanently stacked in the left column, so switching sections could not shorten the overall profile page.
- Replaced the tab wiring with a delegated click handler, native `hidden` panel state, synchronized ARIA/tab focus state, and Left/Right/Home/End keyboard selection.
- Moved the existing guardian and siblings cards into a new Overview tab. Student identity, placement summary, status action, and all five existing content tabs remain available; no data, URL, or business behavior changed.
- Updated the shared Student stylesheet to enforce hidden tab-panel visibility and size the six-tab desktop grid. Mobile retains a two-column tab layout.
- Validation: `python -m pytest tests/test_students.py tests/test_blueprint_route_integration.py -q` — 220 passed; `node --check` passed for the profile inline script; `git diff --check` passed for the changed template and CSS.
- Live authenticated browser review of click behavior and desktop/mobile layout remains pending; automated route tests do not exercise browser JavaScript.

## 2026-12-14 — Admission register completeness and print correction

- After reviewing the live admission-book screenshots and regulation 63 of Kenya's Basic Education Regulations, the user explicitly authorized a scoped exception to the original presentation-only boundary so the register could retrieve and filter its source records correctly. No schema, permission, or lifecycle changes were authorized or made.
- Replaced the capped/current-directory data source for this page with a dedicated school-scoped admission-register query that includes all students, including records with missing admission dates and records outside the current academic year.
- Added admission date, learner gender, class/stream, category, guardian name and the already displayed primary guardian phone, and status. Search now covers admission number, learner name, guardian name/phone, and class. Added class, status, and admission date range filters. Archived class names are included in the filter list.
- Rebuilt print CSS to force a real landscape table with repeating headers, a fixed layout, filters/count in the printed heading, and page-break-safe rows. This overrides the shared Student mobile card layout that caused the printer to render each row as stacked cards.
- Files changed: `blueprints/students/routes.py`, `blueprints/students/services.py`, `templates/admission_book.html`, and this documentation.
- No migration or database/schema change. Search values are parameterized; tenancy remains scoped by `school_id`.
- Automated tests and browser/print preview were not run in this implementation step. Manual check of filtering, full record count, and printed pagination remains required before marking the page complete or deploying.

## 2026-12-14 — Parents Register review

- Added the existing registration date (`regDate`) to the screen and printed register; the page already used that field for its From/To filters but did not show it in the results.
- Fixed the parent table at narrow widths to remain a native table inside a horizontal scroll container, preventing the row number and other cell values from wrapping into vertical card fragments.
- Strengthened print-only table display rules to override the shared responsive card CSS, repeat the column headings, and keep rows intact where page space allows.
- Preserved the existing route, login requirement, school-scoped query, keyword and date filter parameters, data columns, and actions. No backend or schema changes.
- Validation: manual browser and print preview were not available; automated tests were not run. Confirm print preview pagination and mobile horizontal scrolling before deployment.

## 2026-12-14 — Student profile uniform workflow

- Added a profile-tab action that opens the existing uniform issuance route for the selected student and linked existing receipt references to their receipt detail pages.
- Corrected issuance-page GET context to supply the fields its template expects and to show the selected student's class-group prices alongside current stock.
- After successful issuance, the existing form now opens the generated receipt and displays server validation messages when submission fails.
- No new issuance or billing logic was introduced. Code review found `InventoryService.process_issuance` records stock movements and `uniform_receipts`, but no fee-ledger debit or accounts-posting call in this path. Billing integration must be verified before claiming this workflow posts charges; changing that accounting behavior is outside this profile/UI correction.
- Validation: no tests run. Syntax and whitespace checks recorded after editing. Authenticated browser issuance and fee-ledger reconciliation remain pending.

## 2026-12-16 — Student Directory pagination and print scope

- Replaced the directory's unfiltered 500-row cap with a tenant-scoped distinct result count and stable 50-row pages. The service clamps page size and page number, and chooses one current modern allocation plus the latest legacy allocation to avoid duplicate student rows from multiple allocations.
- Preserved the existing keyword, class, status, route and admission-date filters across page links. The explicit Print Filtered List view requests the complete filtered result set, skips unnecessary filter-dropdown reads, and opens the browser print dialog.
- Corrected Print Selected to print only checked rows on the current page and show the selected count. The toolbar now states that its selection is page-scoped.
- No schema, permission, route, or student lifecycle changes. Automated coverage verifies service filter/count/offset behavior, route context, print mode, and actual rendered pagination links.
- Full relevant test run and template compilation results are recorded in TEST_RESULTS.md; manual screen and print validation remains pending.

## 2026-12-16 - Student Profile Attendance integration

- Added a read-only Attendance panel to Student 360 using `AttendanceService`; no duplicate attendance storage or write action was introduced.
- The service returns per-status counts and up to 30 most recent saved rows, scoped by both school and student and joined to same-school student/class records. Optional start/end dates use inclusive bounds consistent with the existing Attendance report.
- The profile links to the existing Attendance dashboard. The new tab and data query are gated by the same `is_admin` check as the existing Attendance report, avoiding wider exposure through the more broadly available profile route. No route or permission policy changed. The UI states that unrecorded days do not count as present and avoids an attendance percentage because no denominator policy exists in the Attendance module.
- Validation: latest relevant Student, Attendance, route, and procurement-isolation suite passed **444 tests** in 81.82 seconds, including an admin-only query gate and non-admin rendering check. Live Attendance report comparison, safe role-account confirmation, and browser/keyboard/mobile checks remain pending.
- Files changed: `blueprints/attendance/services.py`, `blueprints/students/routes.py`, `templates/student_profile.html`, `static/css/student-erp.css`, `tests/test_attendance_isolation.py`, `tests/test_blueprint_route_integration.py`, and this modernization record.

## 2026-12-16 - Student Directory keyword alignment

- Expanded the existing directory keyword search to cover admission number, full student name, guardian name/phone, and effective current class, matching the Admission Book's search fields.
- The parentinfo join is added only when a keyword is present and remains constrained by the student's `school_id`; existing class/status/route/date filters and paging/print behavior are unchanged.
- Updated the search hint and regression coverage for generated SQL, scoped filter parameters, and rendered template text. No schema, route, permission, or workflow changes.
- Final relevant Student, Attendance, route and procurement-isolation suite: **444 passed** in 79.33 seconds; see `TEST_RESULTS.md`.
- Manual verification with representative student, guardian and class values plus query-plan/performance measurement remains pending.

## 2026-12-16 - Student Profile contextual actions and architecture record

- Added the existing student fee-statement redirect to the profile's top action row beside Print and Edit; no new route or finance logic was added.
- Added a render assertion for the student-specific statement link.
- Updated the information architecture to record Attendance as implemented for admins, using saved records and the existing service. At that point report-card links remained deferred because the report path could not resolve historical allocations; the historical lookup gap is addressed in the 2026-12-16 entry below. Profile links remain deferred pending permission-aware visibility review.
- The relevant suite passed **444 tests** in 81.82 seconds; the rendered profile test confirms the link. Live browser and role checks remain pending.

## 2026-12-16 - Historical exam results and report-card lookup

- Fixed student report-card results and tabulation to resolve allocations by the exam's school and academic year, including rows no longer marked current after promotion. Historical inclusion is an explicit `include_historical=True` option used by the report-card path; regular exam subject selection, mark-entry lists/counts, class tabulation, and mark-target validation retain their current-allocation filters. The missing-mark report now also resolves rows for the exam year.
- Existing role checks remain in place; class-teacher report access still requires an active assignment for the exam class and academic year.
- No schema or route changes. The allocation history is only as precise as the existing model: it has one allocation per student and academic year, so it cannot reconstruct an intra-year class change that overwrote that year's class row.
- Profile Exams still displays its existing summary; at this implementation point no report-card action was added because permission-aware profile visibility had not been verified. A subsequent change below adds the action behind the existing exam access rules.
- The full exam-focused suite plus Student Profile route integration passed **98 tests** across workbook, statistics, ranking, fee isolation, access, component service, assessment, and report-link rendering. Live role and historical report rendering checks remain pending.

## 2026-12-16 - Permission-aware Student Profile report-card links

- Added a report-card link to each exam summary only when the signed-in user is allowed to view that student's report for that exam. School administrators use the same admin bypass as the existing report route; other users are checked against exam administrator roles or an active class-teacher assignment for that exam class/year.
- The batch visibility query is school-scoped and resolves historical allocations by exam year. The report endpoint still applies its own permission check when opened.
- No route, permission rule, or schema change. Students without an eligible exam permission see the summary without a report action.
- Route rendering, scope lookup, administrator access and historical class-teacher resolution covered by the **98-test** exam and Student Profile route run. The broader Student/Attendance/route/procurement regression suite passed **444 tests** in 66.58 seconds. Browser checks with real role accounts remain pending.

## 2026-12-16 - Uniform billing integration source audit

- Traced the profile action through `/submit_issuance` to `InventoryService.process_issuance`. The repository path validates the student/items, records stock movements, inserts `uniform_receipts`, and commits; it contains no fee-ledger or accounts-posting call.
- Searched repository migrations and SQL sources for triggers/procedures referencing uniform receipts or uniform fee postings. The tracked migration only adds the receipt table's school ownership/index; no billing trigger definition was found in this checkout.
- This does not disprove the operator's report of a database-side integration in the deployed MariaDB. No change was made to billing, to avoid creating a duplicate debit. Verify the live database trigger/routine and a matching fee-ledger/account entry before calling the integration reconciled.

## 2026-12-16 - Register print responsive-style correction

- The supplied Admission Book and Parents Register print previews showed mobile-style stacked records and excessive page counts. The shared Student Module mobile table transformations used width-only media queries, which can also match narrow print page widths.
- Scoped the shared Student Module and Parents Register responsive breakpoints to `screen` media so print uses the register-specific tabular styles rather than the mobile card layout. Existing routes, filters, displayed records and business logic are unchanged.
- Added a regression assertion that these mobile breakpoints remain screen-only. Student service and route integration suite: **234 passed** in 60.43 seconds.
- No authenticated local browser/print renderer was available to verify the resulting PDF page count or page breaks. Treat this as a targeted source correction, not proof that print output is fully accepted; inspect both registers in Edge/Chrome print preview before release.


## 2026-12-16 - Parents Register print pagination follow-up

- Fixed print column-width selector specificity so the content-weighted widths override the Student Module's generic print cell widths. The student number, name, phone, national ID, email, residency, registration date, and enrolled children columns remain present. Child identity, class and status remain printed.
- Re-rendered a sanitized synthetic register with 1,271 rows in headless Edge. The A4 landscape PDF contains 99 pages (842 x 595 pt). This gives a reproducible local layout check; it is not a live-data or physical printer acceptance result.
- Added a regression test for the print column widths and mobile screen-only breakpoints. Student and route integration suite: 235 passed. Compileall and EOL-aware diff whitespace checks passed.


## 2026-12-16 - Student Profile tenant-scope regression coverage

- Audited the profile's StudentService reads and the FeesService term statement summary. Existing SQL already scopes student identity, class context/history, uniform receipt history, enrolled subjects, sibling rows, fee summary/payment history, exam summaries, transport context and term statement data to the current school.
- Added parameterized query assertions for each StudentService profile read and an explicit school-scope assertion for the termly fee summary. No runtime behavior or permissions changed.
- Validation: `python -m pytest tests/test_students.py tests/test_exam_fee_isolation.py -q -p no:cacheprovider` ? **57 passed** in 0.34 seconds. These stub-cursor tests verify query predicates and tenant parameters; they do not replace live cross-school access checks.

## 2026-12-16 - Structured Active/Blocked student history

- Added additive migration 081 for school-scoped student status events. It records previous/new Active or Blocked state, required reason, acting administrator and effective timestamp. No legacy history is backfilled and no existing student/status columns are changed.
- The existing admin-only toggle now validates the reason and actor, updates `studentinfo.blocked` and inserts the history event in one transaction. The profile shows the latest events only to admins; the history query is school-scoped and bounded.
- Added service, route/render, migration-order and additive-migration regression coverage. The status-history form uses the shared student form styling.
- Focused Student, route integration, fee-isolation and migration tests passed: **284 passed** in 62.50 seconds. Database migration 081 has not been applied; live admin/non-admin role checks remain pending.
- No merge, push, production write or deployment was performed.

## 2026-12-16 - Admin Student Data Quality report

- Added `/students/data-quality`, linked from the Student Directory for admins only. The page is read-only, supports the existing directory search fields, filters by exception type, and returns 50 records per page with stable page counts.
- Checks follow fields explicitly marked required in the existing admission/edit forms: first name, surname, gender, primary guardian record/phone, and a resolvable class placement using existing modern and legacy allocation data. Optional DOB, birth certificate, email and guardian name are not treated as requirements.
- Each exception links to the existing student profile and edit routes. Queries are school-scoped and do not create or modify student data. No schema changes or new authoritative records were introduced.
- Focused Student, route integration, fee-isolation and migration regression suite: **288 passed** in 59.11 seconds. Safe role accounts, real-data correctness and browser/mobile review remain pending.
- No merge, push or deployment was performed.

## 2026-12-16 - Admission Book and Uniforms workflow regression coverage

- Added route/render integration coverage proving Admission Book search, class, status and date filters reach the service, remain selected in the form, and render the admission date and print-specific landscape/repeating-header rules. Added invalid-date coverage confirming non-date filters remain active while the invalid range is cleared with an error message.
- Added profile rendering coverage for the existing Uniforms-tab action and an integration test proving it opens `/issue_uniform` with the selected admission number, class-group item prices, current stock, and current year/term context.
- No production workflow, schema or accounting logic changed. The repository issuance service still contains no visible Fees/Finance posting; a deployed database trigger or external integration has not been verified, so no claim is made that the issuance debit reconciles.
- Focused Student, exam-fee isolation, route integration and migration suite: **291 passed** in 75.37 seconds. Admission Book print CSS and rendered data are asserted, but an actual Admission Book PDF, authenticated browser interaction, live role checks and fee-ledger reconciliation remain pending.
- No merge, push, production write or deployment was performed.

## 2026-12-16 - Uniform issuance price and transaction integrity

- The issuance endpoint previously trusted the client-submitted unit price and line total. It now resolves the student's current class group, validates each item against the same-school uniform price catalog, rejects stale/missing/ambiguous catalog prices, and verifies the submitted unit price and rounded line total.
- The service records the catalog price and server-calculated line total. `adjust_stock` retains its existing commit-by-default behavior for other callers; uniform issuance opts out of per-item commits and commits only after all stock movements and receipt rows have been written. On failure, the existing rollback now covers the issuance transaction rather than leaving already committed stock changes. Transactional effects from any database trigger on receipt insertion share that transaction when the involved tables use a transactional engine.
- This does not add a Fees/Finance call or change an accounting formula. Repository code still does not reveal whether the deployed database posts the claimed fee debit/account entry; reconcile that against the live ledger and trigger/routine before calling billing verified.
- Focused tests cover authoritative class-group price lookup, tampered client price/total rejection, whole-number quantity validation, decimal-safe line totals, deferred stock commit, selected-student form context and profile entry point. Wider Student/exam/route/migration/inventory-isolation suite: **501 passed** in 85.08 seconds. Compileall passed for the inventory service and its isolation tests.
- No schema change, production write, merge, push or deployment was performed.

## 2026-12-16 - Uniform issuance inventory setup feedback

- The operator screenshot showed configured uniforms on the issuance page followed by `Item not found for the active school.` The local page combines class-group prices with a separate school-scoped `item_stock` record; a price row without its corresponding inventory row could therefore appear selectable and then fail during submission.
- The issuance form now distinguishes missing inventory setup from an existing item with zero stock, marks and disables items lacking a same-school stock row, and continues to validate stock on the server under a row lock. The backend missing-record error identifies the item and instructs the administrator to set up stock.
- The issue page still uses existing catalog prices and receipt workflow; no new fee posting or accounting behavior was introduced. This local change does not determine which item/stock row is missing in production or verify the reported fee/account integration.
- Targeted issuance and selected-student form tests: **12 passed**. The broader Student/exam/route/migration/inventory-isolation suite then passed **503 tests**. No production write, merge, push or deployment was performed.

## 2026-12-16 - Classes-owned promotion integrity

- Kept promotion in the existing Classes service and route. The service now requires active source/destination classes from the current school, consecutive configured academic years, source allocations whose students belong to that school, and no existing allocation for those students in the destination year. It enrolls promoted students in the destination class's configured same-school subjects, updates only the selected source allocation rows, and records promotion history in the same transaction.
- Class options return the current school-scoped roster count for the confirmation UI. The promotion page now displays that count and its text accurately describes destination-class subject enrollment. Invalid/non-integer year IDs on the existing class lookup return a JSON 400 response.
- No Students-owned duplicate workflow or schema change was added. Route and service regression coverage includes sequential-year rejection, repeat-promotion rejection, tenant scoping, destination-subject enrollment, roster counts and invalid lookup IDs.
- Focused Student/exam/route/migration/inventory-isolation suite: **509 passed** in 79.07 seconds. `compileall` passed. Production-style MariaDB concurrency/locking behavior, an authenticated browser promotion and cross-school production-role checks remain unverified.
- No production write, merge, push or deployment was performed.

## 2026-12-16 - Classes-owned allocation integrity

- The existing bulk class-allocation service checked only for a current allocation in the selected academic year before inserting. Profile placement queries use `is_current` without restricting to the selected year, and the modern allocation table has a unique `(student_id, academic_year_id)` key. A learner could therefore retain multiple current rows across years, and a removed learner's inactive same-year row could make reallocation fail on the unique key.
- The service now locks all school-scoped allocation rows for the selected students inside the write transaction. It rejects an already-current target-year placement, marks previous-year current rows inactive, reactivates a single existing inactive target-year row, or inserts a new row. Duplicate historical rows for the same student/year are rejected for reconciliation; partial batches roll back.
- No route, endpoint, schema, student identifier, or permission change was introduced. Same-year class edits still update the single existing allocation row; a verifiable same-year movement timeline needs an explicit policy and additive history model.
- Class service regression subset: **30 passed**. Broad Student/exam/route/migration/inventory-isolation suite: **512 passed** in 78.79 seconds. `compileall` and whitespace checks passed.
- MariaDB locking/concurrency, populated production-like data, and authenticated browser checks remain pending. No production write, merge, push or deployment was performed.

## 2026-12-16 - Uniform issuance CSRF enforcement

- The existing `/submit_issuance` JSON write was explicitly CSRF-exempt. Repository search found the Jinja issuance page as its only caller.
- Removed the exemption and added the page's generated Flask-WTF token to the existing JSON request using the standard `X-CSRFToken` header. The route, login requirement, payload field names and inventory/accounting service behavior are unchanged.
- An integration check enables CSRF protection, confirms a request without a token is rejected, and confirms a valid page token reaches the route's existing input validation. The focused integration check passed (**1 test**); the broad Student/exam/route/migration/inventory-isolation regression suite passed **513 tests** in 80.74 seconds.
- Undiscovered external API clients and production fee/account posting remain unverified. No production write, merge, push or deployment was performed.
- Separately rendered the Admission Book template with 500 sanitized records and retried headless Edge using an explicit temporary profile. Edge failed before PDF generation with a Windows access-denied/ Mojo platform-channel error; the print acceptance item remains open.
- Source audit found that the current receipt reference can repeat for the same student within a minute, while the supplied SQL snapshot has no unique `receipt_no` key and detail lookup groups by that value. The format was left unchanged until the live billing integration's reference contract can be checked.

## 2026-12-16 - Legacy academic-year value synchronization

- Source review found that `StudentService._sync_legacy_classallocation` received an `academic_years.id` but used it as `classallocation.thisYear` for both lookup and insert. FeesService legacy queries join `classallocation.thisYear` to `academic_years.year`; the local SQL snapshot defines that field as an integer year and shows academic-year IDs differ from year values.
- StudentService admission/edit and FeesService category correction now perform a school-scoped lookup by academic-year ID, then use the resolved year value for legacy row lookup/insert. A missing or cross-school year fails before the legacy write. Modern `class_allocation.academic_year_id` and fee-ledger academic-year IDs remain unchanged.
- Added tests for inserting and updating the legacy row with ID 3 mapped to year 2026, rejection when the year is unavailable in the active school, and FeesService class correction using year value 2026 for academic-year ID 4. `python -m pytest tests/test_students.py -q -p no:cacheprovider`: **31 passed**; focused StudentService and class-correction cases: **26 passed**; broader Student/exam/route/migration/inventory-isolation suite: **516 passed**.
- No schema, route, permission, or production data change. Live MariaDB schema/rows and authenticated admission/edit remain pending.

## 2026-12-16 - Student Profile Activity and issuance deployment review

- Added a read-only, newest-first Activity tab assembled from dated records the Student Profile already loads: admission, class allocations, fee payments, uniform receipts, subjects, plus admin-only attendance and status history. The timeline is capped, adds no SQL queries, and omits exam events because the inspected exam-series source has no event date.
- Expanded service and route-render regression coverage for the timeline, record ordering/limit, and admin visibility. Final broad Student/exam/route/migration/inventory-isolation suite: **517 passed** in 79.61 seconds. Focused uniform issuance profile, route and service checks: **5 passed**.
- The latest production screenshot still shows zero-stock quantity inputs enabled and lacks the local inventory-setup warning. The current worktree includes the warning/disabled controls and item-specific server validation; the screenshot therefore does not reflect these local changes. It does not identify the specific live inventory row or confirm fee/account posting.
- Browser review after deployment, live fee-ledger/account reconciliation, MariaDB migration/locking checks and remaining Phase 7 acceptance items are still open. No merge, push, production database write or deployment was performed.

## 2026-12-16 - Student Data Quality duplicate review

- Extended the existing admin-only Student Data Quality report with a review-only candidate check for an exact birth-certificate number repeated on multiple records in the same school. Matching trims surrounding whitespace and ignores case; blank and common placeholder values are excluded. The row shows how many records share the value, links up to five peer admission numbers, and retains the existing profile/edit links.
- No name-only or date-of-birth heuristic is used. Birth certificate remains optional; no missing-field defect is raised for it. The report does not merge, update, or delete students, and no schema change was introduced.
- Service tests cover school scoping, placeholder exclusion, filter behavior, pagination, group count and peer IDs; route rendering covers the visible match count, peer profile link and existing admin route gate. Final broad Student/exam/route/migration/inventory-isolation suite after peer-link rendering: **518 passed** in 81.78 seconds.
- Query performance on production-sized data and authenticated browser review remain pending. No production write, merge, push or deployment was performed.

## 2026-12-16 - Uniform issuance live screenshot recheck

- Rechecked the operator's `/issue_uniform?admno=362` screenshot against the current worktree. The screenshot still returns the generic `Item not found for the active school.` alert; current local issuance validation instead returns an item-specific inventory setup message, and the exact generic string remains only in the uniform-item deletion handler.
- The route/form/service changes that mark and disable catalog items without an active-school stock row are still uncommitted. This is consistent with the deployed page still allowing the attempted item selection; no production source or database access was available to confirm the selected row or deployment revision.
- Reran the focused issuance and profile-handoff checks: **12 passed, 207 deselected** in 3.16 seconds. These stubs verify local behavior only; the live screenshot and fee/account posting remain unverified.
- Follow-up source-history review across the locally available Git refs found no earlier Fees/Finance posting call in the issuance history. The deployed generic message matches the checked-in pre-change guard; the current fix is still only in the local worktree. Focused issuance, selected-student handoff, route validation, and CSRF checks: **13 passed, 437 deselected**. A live database trigger or external billing integration remains unverified.
- No additional production-side change, commit, push, or deployment was made.

## 2026-12-16 - Data Quality required category coverage

- Compared the admin-only data quality checks with the required controls in both manual Student Admission and Edit forms. Name, gender, category, primary guardian phone, and class placement are required; DOB, birth certificate, email, and guardian name remain optional.
- Added a school-scoped blank-category exception and filter using the existing `studentinfo.category` field. The report still only reads student data and links to the existing correction workflow; no schema, route, or permission change was made.
- Added regression coverage for the missing-category flag/filter and assertions that optional fields do not become required-field exceptions. Focused data-quality checks passed **4 tests**; the latest broad Student/exam/route/migration/inventory-isolation suite passed **520 tests** in 68.07 seconds.
- Browser, real-data and role-account review remain pending. No merge, push, production write or deployment was performed.

## 2026-12-16 - Parents Register print structure regression coverage

- Reviewed the Parents Register print rules against the prior preview showing mobile-style, vertically stacked cells. The local template scopes card layout to screen media and restores a landscape table, repeating table header and ordinary table cells in print.
- Added a route-render regression test proving search/date filters, the official print heading, printable dates and linked children are present together. Strengthened structural CSS assertions for landscape page size, table display and label pseudo-element removal.
- Focused service/template and route checks: **3 passed**. The latest broad Student/exam/route/migration/inventory-isolation suite passed **520 tests** in 68.07 seconds. Actual browser print preview and PDF pagination remain unverified; the previous local headless browser launch failed before PDF output. No production or deployment action was taken.

## 2026-12-16 - Same-year class movement history

- Source audit confirmed that `class_allocation` keeps one row per student/year and that profile edits, reactivation of an inactive target-year allocation, and Fees category/invoice corrections can overwrite its `class_id`. Cross-year promotion already retains linked allocations and `class_promotion_log`; those writes were deliberately left unchanged.
- Added additive migration 082 and a shared transaction-scoped writer. The three same-year write paths now record from/to class IDs, school/student/year, source, actor where available, and the existing reason for Fees correction. Profile Academic History and Activity display dated class moves. No historical backfill or new promotion workflow was added.
- Focused route, service, timeline and migration checks passed **10 tests**. The complete Student/exam/route/migration/inventory-isolation regression set passed **615 tests** in 72.46 seconds. CRLF-aware whitespace validation passed.
- Migration 082 has not been applied to a database; validate it with a safe MariaDB target before deploying code that queries it. Individual promotion/repetition/correction workflows, authenticated browser review and live MariaDB transaction/concurrency behavior remain open. No production write, merge, push or deployment was performed.

## 2026-12-16 — Preserve phone-only guardian contact and record bulk validation gap

- Compared manual admission, bulk CSV preview/finalization and Data Quality rules. The manual form requires guardian phone but allows guardian name to be blank; both admission services previously conditioned guardian lookup/write on name presence, risking silent loss of a submitted phone-only contact.
- Updated manual and bulk admission to treat either a non-empty name or phone as a guardian record. A same-school phone match is still reused; otherwise the blank name and supplied phone are stored on the linked parent record. No route, schema, permission or billing behavior changed.
- Added regression tests for manual and bulk phone-only admissions. Focused verification passed **4 tests**, covering those cases and reuse of existing phone-matched guardians.
- The bulk preview/final service still does not enforce all manual required fields: preview defaults gender/category and only rejects missing/duplicate AdmNo, while the final service does not reject blank first/surname/guardian phone. Documented this verified mismatch without silently changing import policy; an explicit intake-policy decision is needed before tightening it.
- Focused guardian-contact and existing phone-match regression checks: **4 passed**. The broad Student/exam/route/migration/inventory-isolation suite passed **522 tests** in 68.08 seconds. Browser, production-data and role checks remain open. No commit, merge, push, production write or deployment was performed.

## 2026-12-16 - Admission Register print metadata and duplicate-row review

- The print-only heading referenced `now`, but `/students/admission-book` did not pass it, leaving the generated timestamp blank. The route now supplies the generation time; a deterministic render assertion covers it.
- `class_allocation` permits one allocation per student per academic year. The Admission Register's previous current-row join could therefore repeat a student when older data kept multiple years marked current. The query now selects the latest current academic-year placement (calendar year, then allocation ID for ties), preserving the single student master row and existing legacy allocation fallback.
- Strengthened register checks cover admission number/name/guardian/phone/class search predicates, school scope, no outer row limit, latest-current allocation resolution, retained filters, admission date and print timestamp. Focused checks: **3 passed**; Student tests plus Admission Book route checks: **35 passed**; broad Student/exam/route/migration/inventory-isolation suite: **518 passed** in 87.48 seconds.
- A sanitized 500-row Chrome print attempt failed before PDF generation with Windows access-denied/Mojo errors, matching the prior Edge failure. Print pagination and legibility remain unverified; no generated PDF or live database result is claimed.
- No schema, route URL, permission or business write changed. No production write, commit, merge, push or deployment was performed.

## 2026-12-16 - Student Profile tab deep-link state

- Profile tab clicks and left/right/Home/End keyboard navigation now update the `profile_tab` query parameter without reloading the page. Existing query parameters, including Attendance date filters, are retained; `popstate` restores the tab indicated by the URL.
- Added profile-render regression assertions. The focused Attendance/profile route test passed (**1 passed**). A Node runtime harness exercised click selection, keyboard activation/focus, URL filter preservation, and `popstate` restoration; the inline script syntax and CRLF-aware diff check passed.
- No endpoint, database query, permission, or financial behavior changed. Actual browser and assistive-technology review remain pending.

## 2026-12-16 - Student and Uniform route compatibility audit

- Compared the Student and Inventory route declarations in the worktree with `HEAD`, including path, methods, function name, and decorator stack. All existing Student and Uniform URLs/methods are retained; existing login/admin decorators are unchanged. The authorized `/students/data-quality` endpoint is the only added route.
- `/submit_issuance` retains its POST URL and login guard; its old `csrf.exempt` decorator is removed, with the issuance page now sending the standard CSRF token. No route rename or permission relaxation was found.
- Admission Book, Parents Register, Data Quality, and Student Profile service/route tests passed: **21 passed, 244 deselected** in 8.71 seconds.
- Updated the route-preservation checklist from this source comparison. Runtime URL map and live role behavior still require a safe authenticated browser check.

## 2026-12-16 - Lifecycle migration 081 MariaDB validation

- Confirmed the local configured database target is loopback and named as a test schema before connecting. MariaDB reports version **10.11.18**. The migration runner's checksum check confirms migration 081 is journaled with the current file contents.
- Read-only schema inspection verified the existing status-history table's expected columns, InnoDB engine, `utf8mb4_unicode_ci` collation and both composite indexes. The migration DDL also executed successfully as a session-temporary table; closing the connection removed that temporary validation object.
- Focused migration, service-history and route checks passed: **9 passed, 257 deselected**.
- No student data or persistent schema was written. This does not authorize or perform the production migration; safe-browser lifecycle transitions and production migration are still pending.
- The full documented Student/exam/route/migration/inventory-isolation suite passed after the profile deep-link update: **518 passed** in 65.86 seconds.

## 2026-12-16 - Bulk admission validation alignment

- Compared the manual admission/edit required fields, CSV preview, final service, and Data Quality checks. The CSV preview silently supplied `M` and `Day` for blank gender/category and did not consistently surface missing names, phone, class, or Transport route; finalization did not repeat those checks.
- Added one shared row normalizer for preview and final service. It trims names/contact, canonicalizes supported gender/category spellings, and reports required-field failures. CSV admission number remains required; guardian name remains optional. The preview displays row errors and leaves absent gender/category unselected.
- The final service repeats validation before taking the admission lock or writing. It checks class resolution and, for Transport, resolves an active same-school route before student writes; the existing transport invoice path reuses that route's charge. Existing route URL, CSV field names, valid-row transaction, guardian reuse and fee ownership are retained.
- The CSV preview now detects duplicate admission numbers inside the uploaded file case-insensitively, while final service duplicate checking remains authoritative at write time. This gives the operator a chance to correct a duplicate before submitting.
- Focused validation/import checks: **8 passed** in 2.59 seconds. Broad Student/exam/route/migration/inventory-isolation regression suite: **527 passed** in 70.30 seconds.
- Authenticated browser import, mixed valid/invalid CSV submission, legacy CSV variants, mobile and keyboard checks remain pending. No production data was read or written; no commit, merge, push, or deployment was performed.
- Added bounded finalization feedback without changing the service's existing `(success_count, error_count)` return contract or redirect: the service retains safe row number/admission number/reason details, and the route flashes aggregate totals plus up to eight row issues. The route truncates identifiers/reasons and does not expose caught exception text to users.
- Added route/service regression checks for duplicate IDs differing only by case in a single preview and for the post-submit bounded failure summary. The focused follow-up passed **6 tests**; the full combined suite passed **528 tests** in 69.94 seconds.
- The preview now carries the original CSV source line as an optional hidden field, so final error details still identify the source row after the operator removes earlier rows. Direct service callers that omit the field retain a safe submitted-row fallback. Focused row-reference tests passed within a **6-test** selection; the full suite after this change passed **528 tests** in 70.12 seconds.

## 2026-12-16 - Same-year movement migration local schema validation

- Independently verified the migration runner's approved target as a loopback MariaDB test schema before any DDL. No production host, credential, or student data was used.
- Ran migration 082 against the approved schema, then verified all expected columns, both composite indexes, InnoDB engine and `utf8mb4_unicode_ci` collation.
- The table did not exist before the check. Dropped only the temporary table created by this validation; no persistent schema or data change remains.
- Exercised the shared history writer with synthetic identifiers on the temporary table and verified insert/read, rollback, and commit behavior. Removed the synthetic record before dropping the table.
- Migration 082 remains a separately ordered prerequisite for deploying code that queries or writes same-year movement history. No production migration, merge, push or deployment was performed.

## 2026-12-17 - Restore uniform issuance fee posting

- Compared the current Inventory service with the pre-modularization issuance implementation. The earlier workflow posted both the legacy uniform debit (`fodebit`) and modern student charge (`fee_ledger`); the current path had retained stock and receipt writes but dropped both owner-module financial postings.
- Added `FeesService.post_uniform_issuance_charge` and invoked it through the same transaction/connection used for stock movements and receipts. It validates school-scoped student/year/term, updates or inserts the existing `fodebit` uniform debit, writes a `CHARGE` ledger row, recalculates ledger balances, and links an active same-school Uniform votehead when configured. A missing votehead retains legacy-compatible debit/ledger posting with no votehead classification.
- Added regression coverage for both financial records, votehead mapping, transaction ownership and rollback when fee posting fails. Focused issuance selection: **13 passed**. Broad Student/exam/route/migration/inventory-isolation suite: **618 passed** in 70.00 seconds.
- The production screenshot still shows `Item not found for the active school` despite displaying Cardigan stock. It matches the issuance validator in pre-change `HEAD`; the worktree validator now returns an item-specific stock-setup error. Compare the deployed revision and selected item's same-school rows to identify why GET's displayed stock and POST validation differ. No production database was queried or changed, and no commit, merge, push or deployment was performed.
- Live account mapping/reconciliation, production trigger/routine behavior and receipt-reference uniqueness remain unverified. See `KNOWN_LIMITATIONS.md` and `TEST_RESULTS.md`.

## 2026-12-17 - Extend Student Directory advanced filters

- The Phase 6 audit found the Directory had search, class, status, route and admission-date filters but omitted two existing stored attributes explicitly named by the functional specification: gender and student category.
- Added school-scoped gender filtering for stored `M`/`F` and legacy `Male`/`Female` values, and category filtering for the existing Day, Boarding and Transport values. Unsupported URL values are ignored by the route allow-list.
- Kept the existing `/students` endpoint and data model. Search form, pagination links and full filtered print link retain both new filters; reset controls recognize them.
- Focused service/route/render checks: **5 passed**. Broad Student/exam/route/migration/inventory-isolation suite: **619 passed** in 72.53 seconds. Responsive and browser/print validation remain pending; no schema or permission changes.

## 2026-12-17 - Add historical placement-year search to Student Directory

- The Phase 6 search review found that the main directory only resolved current placement, despite existing modern and legacy allocation records being available for historical academic years.
- Added a school-scoped placement-year filter. Modern allocations resolve by `academic_year_id`; legacy allocations use their stored calendar year. The existing no-filter view continues to use current modern placement and the latest legacy allocation.
- Added the school year's archived classes to the class filter options when a placement year is selected. Pagination, reset behavior and full filtered print preserve the year selection; print output identifies the selected placement year.
- Added service and route coverage for the historical predicates, year-specific class options, invalid nonnumeric input, print scope and filter retention. No schema, URL, permission, or workflow changes.
- Focused Student/route regression run passed **277 tests** in 72.54 seconds. The broad Student/exam/route/migration/inventory-isolation suite passed **620 tests** in 72.07 seconds. The refined year-specific class lookup also passed a 6-test focused run. Manual populated-data/browser/print verification remains pending.

## 2026-12-17 - Normalize Admission Book dates and print widths

- The local SQL snapshot defines `studentinfo.Date_Adm` as `VARCHAR(64)`, so legacy ISO timestamps could bypass the template's datetime formatter and print as raw database values.
- Added a display formatter for date objects, ISO date strings, ISO timestamps and explicit timezone offsets. It retains meaningful time information, labels missing values `Not recorded`, and leaves unexpected legacy text visible for administrative review. Filtering and stored values are unchanged.
- Removed conflicting width declarations from the Admission Book header. The existing table colgroup is now the single print-width source and all ten column percentages total 100%; A4 landscape, repeating table header and filters remain intact.
- Date formatting checks passed (**9**); the admission route/template rendering check passed (**1**). The broad Student/exam/route/migration/inventory-isolation suite passed **628 tests** in 72.56 seconds.
- No schema, route, permission or business workflow change. Actual browser PDF pagination and page fit remain unverified because the local browser failed before rendering.

## 2026-12-17 - Align uniform issuance catalog and stock read

- The issuance page previously loaded the class-group price catalog and school stock in separate reads, then matched them in Python by item name. This left more opportunity for the displayed price/stock and the POST validation read to diverge.
- Replaced those two GET reads with one school-scoped query joining `uniform_prices` to `item_stock` by both item name and school. The form keeps the existing URL and JSON field names; it now sends the item name from a dedicated data attribute instead of reconstructing it from the quantity input's name. Missing inventory rows remain disabled with setup guidance.
- Added service and route regression coverage for the joined item/stock read, selected-student form, submitted item name, and CSRF handling. Focused checks passed (**3 passed**); the broad Student/exam/route/migration/inventory-isolation suite passed (**629 passed** in 73.21 seconds).
- The earlier Render dashboard screenshot identified deployed commit `0af040e`. Both that commit and branch `HEAD` (`541f333`) contain the generic `Item not found for the active school.` stock lookup error; the current worktree has a more specific message. The worktree GET uses one school-scoped catalog/stock join and the form sends the displayed name directly. This improves consistency and diagnostics but does not prove the original live mismatch is resolved: the previous GET query was also school-scoped, so the exact submitted value and matching production rows still need inspection. No production database was queried or changed; no commit, merge, push or deployment was performed.

## 2026-12-17 - Enforce existing module grants in Student Profile

- The functional specification requires existing security controls to remain in force. Source review found that the profile loaded Fee balances, payment history and term summary for all authenticated student viewers, and exposed uniform history/issuance actions without checking the owning Fees or Inventory Uniform module grants.
- The profile now reuses the request-scoped `user_module_access` lookup before querying either section. The Fees tab/action, activity details, financial print summary, and legacy student statement alias require `fees`; Uniform history, tab/action, and timeline details require `inventory_uniform`. No new access grant, route or schema was added.
- Automated Students-only coverage verifies the sensitive service methods are not called and their data/actions are absent from rendered HTML, while authorized/super-admin behavior remains present. The focused check passed (1); all route integration tests passed (236); the broad Student/Fees/Exam/route/migration/Inventory-isolation suite passed (629) in 72.35 seconds.
- Safe browser checks with actual school roles remain pending. The Render deployment and production data are unchanged.

## 2026-12-17 - Align Edit Profile action with its existing route guard

- The Student Profile rendered an Edit Profile link for all authenticated viewers although `students.edit_student` uses the existing `admin_required` decorator.
- The link now follows that route's existing `is_admin` condition. No backend access rule or route was changed.
- The route/render regression confirms the admin retains the link and a non-admin Student viewer does not. The focused profile test passed (**1**); the broad Student/Fees/Exam/route/migration/Inventory-isolation suite passed (**629**) in 72.55 seconds.

## 2026-12-17 - Make stale uniform stock errors actionable

- The current issuance validator already reports an item-specific missing-stock condition. The message now advises reloading and checking the active school's stock because inventory can change after the form loads.
- The focused missing-stock service regression passed (**1**). This is local diagnostic improvement only; it does not establish the production item row or deployed revision.

## 2026-12-17 - Run full repository regression suite

- Ran `python -m pytest -q -p no:cacheprovider`: **951 passed, 8 failed** (959 collected) in 108.02 seconds.
- All eight failures are content assertions in the unmodified platform route test file. The platform source and test are unchanged in this worktree; the first failure reproduces in isolation. No platform behavior was changed as part of the Student Module scope.
- The relevant Student/Fees/Exam/route/migration/Inventory-isolation suite passed **629 tests** before the final message-only uniform diagnostic edit; that exact missing-stock test passes after the edit.

## 2026-12-17 - Verify independent Student Profile module grants

- Extended the Student Profile permission integration check beyond the no-Fees/no-Uniform case. A Fees-only user must see and query fee data without uniform history/actions; an Inventory-Uniform-only user must see and query uniform data without fee balances, statement links, or print summaries.
- Checked tab selection through the existing profile URL state and verified the legacy student statement alias forwards only when Fees access exists.
- Focused Student Profile permission test: **1 passed**. Broad Student/Fees/Exam/route/migration/Inventory-isolation suite: **629 passed** in 76.92 seconds.
- No authorization rules or grants changed. Live confirmation with separate school role accounts remains pending.

## 2026-12-17 - Verify zero-stock uniform issuance controls

- Extended the selected-student issuance form regression to cover a catalog item with a same-school stock record but a zero balance, alongside the existing missing-stock-record case. Both are disabled and show the appropriate inventory guidance; stock-positive items retain the existing selected-student flow.
- The focused form/missing-stock/quantity-limit selection passed **3 tests**. The combined Student/Fees/Exam/route/migration/Inventory-isolation suite passed **629 tests** in 76.90 seconds.
- This verifies the local form and server guards only. The deployed page still needs the corresponding revision and active-school inventory configuration before the production behavior can be confirmed.

## 2026-12-17 - Reconcile uniform issuance screenshot with branch state

- The new `/issue_uniform?admno=362` screenshot still shows the generic `Item not found for the active school.` alert. That exact stock-lookup message is present in the deployed Render revision identified earlier as `0af040e`; it is not the missing-stock message in the current feature-branch source.
- Application change commit: `0175a80` (`Modernize student workflows and integrations`). At that point it was one commit ahead of `origin/fix/student-profile-tabs`; a separate release-state documentation commit now leaves the local branch two commits ahead. The application change includes the selected-student issuance link, a same-school catalog/stock join, disabled controls for missing or zero stock, item-specific server validation, and the existing fee posting transaction. Neither commit has been pushed or deployed.
- The screenshot does not establish which row was submitted; some inputs are obscured by the alert, and displayed stock alone does not prove which payload item reached the server. If a stock-positive item still fails after this revision is deployed, capture the submitted item name and inspect that item's `uniform_prices` and `item_stock` rows for the active school before retrying.
- Focused automated form/service coverage and the latest broad **629-test** regression remain the evidence for local behavior. Live item-level database state, fee/account exactly-once reconciliation, and browser confirmation remain open. No production database was queried or changed.
