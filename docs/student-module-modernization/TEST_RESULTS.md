# Test Results

## SM2 capability audit - 2026-12-20

No tests were run for this repository-only capability audit. No application or schema changes were made. Existing test results in this file apply to their recorded revisions and do not certify SM2 capabilities; non-production functional, permission, tenant-isolation, storage, workflow, browser, and print acceptance is required during implementation milestones.

## Alternative release validation - 2026-12-20

CI disposition: GitHub Actions execution unavailable due to a confirmed billing restriction. Equivalent controlled local smoke validation used as an alternative release assurance mechanism.

## Production migration preflight - 2026-12-20

A guarded read-only status preflight stopped before invoking `migrate_db.py`: this execution environment did not contain matching `DB_HOST`, `DB_PORT`, and `DB_NAME` values for the requested target, nor `DB_USER`/`DB_PASSWORD` credentials. No production connection, status query, or migration was run. Journal/checksum state and pending migration list therefore remain unknown.

The full `.github/workflows/smoke-tests.yml` workflow was inspected. Its executable steps require Python 3.12, MariaDB 10.11.18, installing `requirements.txt`, validating an ephemeral MariaDB identity, running the guarded migration initializer and `--status`, seeding an isolated administrator, starting Flask, probing `/health`, then running `smoke_tests.py` authentication and functional checks.

Local execution result: **NOT RUN / BLOCKED before database setup**. Python 3.12.10 is installed. Docker is unavailable; no MariaDB server binary or service is installed. Port 3306 responds locally, but its service identity is unknown. The repository's active config is not a loopback test target and has no configured DB credentials. It was not contacted. No approved isolated MariaDB target or identity was available, so the migration runner, migration status, app startup, health probe, and `smoke_tests.py` were not executed. This is not a pass and does not claim that GitHub Actions passed.

## Release stabilization regression - 2026-12-20

Command:

```text
python -m pytest tests/test_students.py tests/test_exam_fee_isolation.py tests/test_blueprint_route_integration.py tests/test_migration_runner.py tests/test_migration_081_student_status_history.py tests/test_migration_082_student_class_movement_history.py tests/test_procurement_inventory_isolation.py tests/test_attendance_isolation.py tests/test_attendance_routes.py -q -p no:cacheprovider
```

Result: **715 passed** in 128.51 seconds (rerun on 2026-12-20). This is local automated evidence for the current feature branch. It does not establish production MariaDB behavior, authenticated browser acceptance, or financial reconciliation.

GitHub Actions PR #62 `Smoke Tests` did not execute successfully; owner-confirmed disposition is the account billing restriction. GitHub Actions execution unavailable due to a confirmed billing restriction. Equivalent controlled local smoke validation used as an alternative release assurance mechanism. That full local workflow is blocked before database initialization in this environment (details below); it is not reported as passed. No application defect is inferred from the billing restriction.

Migration review: migrations 081 and 082 are ordered after 080 and after each other, respectively. Each creates a new InnoDB history table with `IF NOT EXISTS`; neither alters or backfills existing student data. Local isolated MariaDB 10.11.18 schema and migration-runner tests are recorded later in this file. Production schema assumptions, migration journal/checksum status, representative staging execution, lock/latency behavior, and restore procedure remain unverified.

This file records evidence only. Do not mark checks PASS without running them and recording the date, command or manual procedure, environment, and result.

## Baseline

- Date: 2026-12-14
- Test execution in this documentation step: Not run.
- Existing relevant test files confirmed: `tests/test_students.py`, `tests/test_blueprint_route_integration.py`.
- Historical results in `docs/STUDENT_MODULE_REGRESSION_BASELINE.md` are not treated as current results; that document conflicts with the current test tree.

## PR 1 foundation — 2026-12-14

Command:

```text
python -m pytest tests/test_students.py tests/test_blueprint_route_integration.py -q
```

Result: **220 passed** in 72.70 seconds.

Warning: pytest could not write its cache under the pre-existing `.pytest_cache` directory due to Windows access denied. The tests completed successfully; cache permissions were not changed.

Visual verification is still pending. The current foundation adds reusable styles but the page templates have not yet adopted them.

## Student Directory slice — 2026-12-14

Command:

```text
python -m pytest tests/test_students.py tests/test_blueprint_route_integration.py -q
```

Result: **220 passed** in 68.76 seconds.

Additional check: `student_list.html` compiled successfully through the Flask/Jinja environment. `git diff --check` passed for edited tracked templates/config when treating the repository's CRLF line endings as normal; the new CSS whitespace check passed.

Warning: pytest could not write its cache under the pre-existing `.pytest_cache` directory due to Windows access denied. No cache permission change was made.

Manual browser review, role checks, print review, and screenshots remain pending. Automated tests do not prove the visual layout.

## Admission and Parents registers — 2026-12-14

Command:

```text
python -m pytest tests/test_students.py tests/test_blueprint_route_integration.py -q
```

Result: **220 passed** in 50.76 seconds. The same pre-existing pytest cache permission warning occurred.

Additional check: the Flask/Jinja environment compiled `student_list.html`, `admission_book.html`, and `parents_register.html`. CSS whitespace and tracked-file diff checks passed.

Manual mobile, desktop, privacy, and print review remain pending.

## Per-PR evidence template

### PR/page group

| Check | Method/command | Result | Evidence/date |
|---|---|---|---|
| Relevant existing tests | TBD | PENDING | TBD |
| Routes and URLs unchanged | Compare route map | PENDING | TBD |
| Forms/filters/actions preserved | Preservation checklist | PENDING | TBD |
| Desktop viewports | Screenshot/manual review | PENDING | TBD |
| Tablet/mobile | Screenshot/manual review | PENDING | TBD |
| Keyboard/accessibility | Manual review | PENDING | TBD |
| Print | Manual review | PENDING | TBD |
| Role visibility | Safe role test accounts | PENDING | TBD |

Do not disable tests to obtain a green result. Record unrelated baseline failures separately and do not attribute them to the UI change without evidence.

## Student Profile tab URL state â€” 2026-12-16

- `python -m pytest tests/test_blueprint_route_integration.py::test_student_profile_loads_attendance_for_selected_school_and_preserves_tab_filters -q -p no:cacheprovider`: **1 passed**.
- A Node runtime harness exercised tab click selection, keyboard navigation and focus, URL updates, preservation of Attendance date filters, and URL-driven tab restoration. The inline script passed `node --check`; `git -c core.whitespace=cr-at-eol diff --check -- templates/student_profile.html tests/test_blueprint_route_integration.py` passed.
- This harness does not replace a real browser or screen-reader check. Authenticated browser validation remains pending.

## Student and Uniform route compatibility â€” 2026-12-16

- A read-only Python AST comparison of `blueprints/students/routes.py` and `blueprints/inventory/routes.py` at `HEAD` and in the worktree compared existing route paths, methods, function names, and decorator stacks. It found no removed or renamed endpoints and no existing Student/Inventory authorization-decorator changes. The only added endpoint is `/students/data-quality`; `/submit_issuance` retains its POST path/login guard and no longer uses `csrf.exempt`.
- This checks source declarations, not Flask's runtime URL map or live role behavior. Authenticated browser review remains pending.
- `python -m pytest tests/test_blueprint_route_integration.py tests/test_students.py -q -p no:cacheprovider -k "admission_book or parents_register or data_quality or student_profile"`: **21 passed, 244 deselected** in 8.71 seconds.

## Student lifecycle migration 081 on local MariaDB â€” 2026-12-16

- A Python check guarded execution to `127.0.0.1` and the configured `*_test` schema, then connected to MariaDB **10.11.18**. The migration runner's `_require_matching_checksum` confirmed that `migrations/081_student_status_history.sql` is journaled with the current file checksum.
- Read-only `information_schema` inspection confirmed the existing table's exact expected column names, InnoDB engine, `utf8mb4_unicode_ci` collation, and both school-scoped composite indexes. The migration DDL also executed successfully as a session-temporary table; the connection was closed afterward.
- This validated local migration behavior only. No student rows, production database, or persistent test-schema objects were written by this check. Production migration and live status-transition verification remain gated.
- `python -m pytest tests/test_students.py tests/test_blueprint_route_integration.py tests/test_migration_081_student_status_history.py -q -p no:cacheprovider -k "student_status or status_history or migration_is_additive"`: **9 passed, 257 deselected**.
- Final broad regression after the profile deep-link update and route-compatibility audit: `python -m pytest tests/test_students.py tests/test_exam_fee_isolation.py tests/test_blueprint_route_integration.py tests/test_migration_081_student_status_history.py tests/test_procurement_inventory_isolation.py -q -p no:cacheprovider` — **518 passed** in 65.86 seconds.

## Functional modernization assessment baseline — 2026-12-14

Command:

```text
python -m pytest tests/test_students.py tests/test_blueprint_route_integration.py -q -p no:cacheprovider
```

Result before the lifecycle correction: **220 passed** in 63.08 seconds. The pytest cache provider was disabled for this run because the pre-existing cache directory is not writable in this workspace.

## Lifecycle toggle correction — 2026-12-14

Command:

```text
python -m pytest tests/test_students.py tests/test_blueprint_route_integration.py -q -p no:cacheprovider
```

Result after adding regression coverage for `NO`, `YES`, `NULL`, and blank status values: **224 passed** in 62.27 seconds.

The tests verify service and route integration behavior, not authenticated browser interaction or live database/Render connectivity. Print, role-visibility, and uniform billing reconciliation remain pending.

## Register and lifecycle follow-up — 2026-12-14

After adding parameterized query checks for the complete school-scoped admission register filters and the Parents Register's date filters/linked-child aggregation, the same focused command returned **226 passed** in 67.83 seconds.

`git diff --check` must account for the repository's existing CRLF line endings (`core.whitespace=cr-at-eol`); Markdown hard-break trailing spaces are not used in the updated baseline inventory.

## Parents Register family navigation — 2026-12-14

The Parents Register service test now returns two linked students for one guardian and verifies admission numbers, class/status mapping, tenant scope, full-name keyword search, and registration date bounds. Jinja compilation covered `parents_register.html`, `student_profile.html`, and `admission_book.html`.

Command: `python -m pytest tests/test_students.py tests/test_blueprint_route_integration.py -q -p no:cacheprovider`

Result: **226 passed** in 61.96 seconds. Browser interaction, mobile layout, and printed register review remain pending.

## Student Profile workspace — 2026-12-14

Command: `python -m pytest tests/test_students.py tests/test_blueprint_route_integration.py -q`

Result: **220 passed** in 50.61 seconds. One pre-existing pytest cache permission warning occurred; no permission changes were made.

Jinja compilation: `student_list.html`, `admission_book.html`, `parents_register.html`, and `student_profile.html` compiled successfully through the Flask application environment.

Manual visual, keyboard, role/privacy, responsive, and print validation remain pending.

## Admission, edit, and bulk import screens — 2026-12-14

Command: `python -m pytest tests/test_students.py tests/test_blueprint_route_integration.py -q`

Result: **220 passed** in 52.07 seconds. One pre-existing pytest cache permission warning occurred; no permission changes were made. This run includes the final responsive CSV preview row markup.

Jinja compilation: all eight changed Student templates compiled successfully through the Flask application environment.

Manual form submission, invalid-input, keyboard, responsive, import preview, and role checks remain pending. The automated tests do not replace these operator checks.

## Student modernization follow-up verification — 2026-12-14

Command:

```text
python -m pytest tests/test_students.py tests/test_blueprint_route_integration.py -q
```

Result: **220 passed** in 51.55 seconds. Pytest reported one cache warning because the existing `.pytest_cache` directory is not writable; the test run completed successfully.

The operator has since confirmed that application login works again. This does not substitute for the page-by-page post-deployment checks below. Authenticated browser access was not available in this review, so visual, keyboard, print, role, and performance checks remain pending. The Student screens should be smoke-tested after login and the checklists updated with actual results.

## Profile tab correction — 2026-12-14

- `python -m pytest tests/test_students.py tests/test_blueprint_route_integration.py -q`: **220 passed** in 50.92 seconds; one pre-existing pytest cache permission warning.
- `node --check` on the extracted `student_profile.html` inline script: **passed**.
- `git diff --check -- templates/student_profile.html static/css/student-erp.css`: **passed**.
- Browser click, keyboard, and responsive checks: **PENDING**. No authenticated browser automation is available in this workspace, and the app’s browser interaction cannot be proven by the Python route tests.

## Student Directory pagination and print behavior — 2026-12-16

Service and route coverage verifies school-scoped distinct totals, filter retention, page offsets and clamping, complete filtered print mode, and actual template rendering of pagination/print links. The full filtered print mode deliberately has no page limit; normal directory requests remain bounded to 50 rows.

Command: `python -m pytest tests/test_students.py tests/test_blueprint_route_integration.py tests/test_procurement_inventory_isolation.py -q -p no:cacheprovider`

Result: **433 passed** in 65.95 seconds. A subsequent isolated render test passed (**1 passed** in 4.22 seconds). Jinja compilation succeeded for `student_list.html`, `parents_register.html`, `admission_book.html`, and `student_profile.html`.

Manual browser, keyboard, mobile and printed-PDF review remain pending; tests use stubbed service results and do not exercise the live school database.

## Student Profile Attendance integration - 2026-12-16

Command: `python -m pytest tests/test_students.py tests/test_blueprint_route_integration.py tests/test_procurement_inventory_isolation.py tests/test_attendance_isolation.py tests/test_attendance_routes.py -q -p no:cacheprovider`

Result: **444 passed** in 81.82 seconds. Coverage includes directory keyword predicates for guardian/class fields and school scoping, tenant/student attendance predicates, inclusive date filtering, status aggregation, admin-only query gating (including a non-admin request), route context, date validation, and actual Student Profile/Directory template rendering with stubbed service data. The profile render assertion confirms the top-level Fee Statement link resolves to the existing student statement route.

Not verified: comparison against live Attendance report data, production role visibility, and browser/keyboard/mobile behavior. These remain release checks.

## Historical exam result lookup - 2026-12-16

Command: `python -m pytest tests/test_exam_workbook.py tests/test_exam_statistics.py tests/test_exam_ranking.py tests/test_exam_fee_isolation.py tests/test_exam_access.py tests/test_exam_component_service.py tests/test_exam_assessment.py -q -p no:cacheprovider`

Result: **93 passed**. Coverage includes historical allocation lookup in student results/report cards, historical class tabulation queries, class-teacher access resolution by exam year, and the existing current-allocation write validation behavior.

Not verified: live database records after promotion, browser report rendering, and production role combinations. Historical lookup cannot restore intra-year allocation changes that were overwritten in the existing schema.

## Permission-aware Student Profile report actions - 2026-12-16

Command: `python -m pytest tests/test_exam_access.py tests/test_exam_fee_isolation.py tests/test_blueprint_route_integration.py::test_student_profile_loads_attendance_for_selected_school_and_preserves_tab_filters -q -p no:cacheprovider`

Result: **48 passed**. Coverage verifies that the Student Profile emits an existing report-card URL only for returned authorized exam IDs, that non-admin visibility uses one school-scoped historical class-teacher lookup, and that the exam access service resolves historical class/year permissions.

Not verified: rendered behavior with production class-teacher and examination-administrator accounts. The route rechecks permission if role membership changes after the profile page loads.

The broader Student, route integration, procurement-isolation and Attendance regression suite was rerun after the profile report-action change:

Command: `python -m pytest tests/test_students.py tests/test_blueprint_route_integration.py tests/test_procurement_inventory_isolation.py tests/test_attendance_isolation.py tests/test_attendance_routes.py -q -p no:cacheprovider`

Result: **444 passed** in 66.58 seconds.

## Historical exam and permission-aware report-link follow-up — 2026-12-16

After restricting historical allocation reads to report-card paths and preserving current-only behavior for ordinary exam subject selection, marks-entry lists/counts, class tabulation and mark-target validation, the final targeted command was:

```text
python -m pytest tests/test_exam_workbook.py tests/test_exam_statistics.py tests/test_exam_ranking.py tests/test_exam_fee_isolation.py tests/test_exam_access.py tests/test_exam_component_service.py tests/test_exam_assessment.py tests/test_blueprint_route_integration.py::test_student_profile_loads_attendance_for_selected_school_and_preserves_tab_filters -q -p no:cacheprovider
```

Result: **98 passed** in 5.36 seconds. This includes report-link rendering and authorization coverage. `compileall` passed for the changed exam and student route modules; the EOL-aware whitespace check passed for the changed source, tests, and modernization notes.

The broader Student, Attendance, route integration and procurement-isolation regression suite previously passed **444 tests**. No authenticated browser, production role-account, live report-card data, or printed-output validation was performed. All test data and DB interactions in the relevant automated cases are stubbed or isolated from production.

## Register print responsive-style regression — 2026-12-16

After scoping Student Module mobile table/card breakpoints to screen media, including the Parents Register-specific responsive breakpoint, this command passed:

```text
python -m pytest tests/test_students.py tests/test_blueprint_route_integration.py -q -p no:cacheprovider
```

Result: **234 passed** in 60.43 seconds. A regression check verifies the mobile breakpoints are screen-only. Browser print preview, resulting page count, repeated headers and physical print legibility are still unverified.


## Parents Register print layout follow-up - 2026-12-16

Command: `python -m pytest tests/test_students.py tests/test_blueprint_route_integration.py -q -p no:cacheprovider`

Result: **235 passed** in 58.75 seconds. This run includes the mobile breakpoint regression and content-weighted Parents Register print-column assertions.

Synthetic print check: headless Edge generated an A4 landscape PDF from a sanitized HTML register containing 1,271 synthetic parent rows. The PDF page tree reports **99 pages** at 842 x 595 pt. This is local print-layout evidence only; live data, physical print legibility, Admission Book print output, and authenticated browser interactions remain unverified.

`compileall` passed for changed Student, Exam and Attendance route/service modules. `git -c core.whitespace=cr-at-eol diff --check -- templates/parents_register.html tests/test_students.py` passed.


## Student Profile tenant-scope query coverage - 2026-12-16

Command: `python -m pytest tests/test_students.py tests/test_exam_fee_isolation.py -q -p no:cacheprovider`

Result: **57 passed** in 0.34 seconds. New cases assert that the profile's identity, class context/history, uniform, subjects, siblings, fee summary/payment, exam and transport reads include a `school_id` predicate and current-school parameter. A separate assertion covers the FeesService term statement summary.

Limitation: the tests use recording cursors; safe role-account and live cross-school request verification remain pending.


## Structured student status history - 2026-12-16

Command: `python -m pytest tests/test_students.py tests/test_exam_fee_isolation.py tests/test_blueprint_route_integration.py tests/test_migration_081_student_status_history.py -q -p no:cacheprovider`

Result: **284 passed** in 62.50 seconds. Coverage includes required reason/actor validation, atomic current-status plus history writes, school-scoped bounded history reads, admin-only profile history rendering, non-admin query gating, and migration ordering/additive structure.

Limitation: migration 081 is not applied to a database. These tests use isolated/stubbed database interactions and do not prove live schema compatibility, cross-school behavior against production data, or browser usability.


## Admin Student Data Quality report - 2026-12-16

Command: `python -m pytest tests/test_students.py tests/test_exam_fee_isolation.py tests/test_blueprint_route_integration.py tests/test_migration_081_student_status_history.py -q -p no:cacheprovider`

Result: **288 passed** in 59.11 seconds. New coverage checks issue predicates and school joins, safe issue-filter selection, search parameters, bounded pagination, optional-field exclusion, admin-only route access and rendered correction links. The run also covers the existing lifecycle, profile, fee and route cases.

Limitation: database calls in these cases are stubbed. This does not verify MariaDB query plans, representative legacy data, browser/mobile rendering or live user roles. Migration 081 remains unapplied.


## Admission Book and Uniforms handoff regression - 2026-12-16

Command:

```text
python -m pytest tests/test_students.py tests/test_exam_fee_isolation.py tests/test_blueprint_route_integration.py tests/test_migration_081_student_status_history.py -q -p no:cacheprovider
```

Result: **291 passed** in 75.37 seconds. New route/render coverage verifies Admission Book filter forwarding, date display, retained filter values, print CSS structure, and invalid-date handling. Uniforms coverage verifies the Student Profile action URL and selected-student issuance-form context.

Limitation: the Admission Book print styles were asserted in rendered HTML but a full Admission Book PDF was not generated. A synthetic 500-row headless Edge print attempt failed with Windows Access Denied errors while Edge initialized its sandbox/cache, so no print acceptance is claimed. Uniform issuance was tested through its existing form handoff; fee-ledger/account posting and any deployed database-side trigger remain unverified. Live role accounts and browser interactions remain pending.


## Uniform issuance price and transaction integrity - 2026-12-16

Command:

```text
python -m pytest tests/test_students.py tests/test_exam_fee_isolation.py tests/test_blueprint_route_integration.py tests/test_migration_081_student_status_history.py tests/test_procurement_inventory_isolation.py -q -p no:cacheprovider
```

Result: **501 passed** in 85.08 seconds. The suite includes tests that reject fractional/non-finite quantities and client prices or line totals that differ from the school's class-group catalog, record server-calculated decimal totals, defer per-item stock commits during issuance, and preserve the existing selected-student profile-to-issuance handoff.

`python -m compileall -q blueprints/inventory tests/test_procurement_inventory_isolation.py` passed.

Limitations: this run uses isolated/stubbed database interactions. It does not verify production MariaDB table engines, live trigger/routine behavior, fee-ledger/account reconciliation, real stock values, or authenticated browser flow.


## Uniform issuance inventory setup feedback - 2026-12-16

Command:

```text
python -m pytest tests/test_procurement_inventory_isolation.py -k 'issuance or issue_uniform' tests/test_blueprint_route_integration.py::test_profile_uniform_action_opens_selected_student_issuance_form -q -p no:cacheprovider
```

Result: **12 passed, 201 deselected**. Coverage verifies that a configured item without an active-school inventory row is identified in the form and disabled, while selected-student handoff and server-side stock/price checks remain in place.

Limitations: tests use stubbed data and do not identify the missing production inventory row, validate live stock, or reconcile billing/account entries.

Broader Student/exam/route/migration/inventory-isolation suite:

```text
python -m pytest tests/test_students.py tests/test_exam_fee_isolation.py tests/test_blueprint_route_integration.py tests/test_migration_081_student_status_history.py tests/test_procurement_inventory_isolation.py -q -p no:cacheprovider
```

Result: **503 passed** in 78.88 seconds.


## Classes-owned promotion integrity - 2026-12-16

Focused promotion and class lookup checks:

```text
python -m pytest tests/test_procurement_inventory_isolation.py -k 'class_management_service_promotes_students or class_management_service_rejects_promotion or promotion_class_options' -q -p no:cacheprovider
```

Result: **3 passed, 212 deselected**.

```text
python -m pytest tests/test_blueprint_route_integration.py -k 'classes_by_year' -q -p no:cacheprovider
```

Result: **3 passed, 228 deselected**.

The broader suite was rerun after the promotion changes:

```text
python -m pytest tests/test_students.py tests/test_exam_fee_isolation.py tests/test_blueprint_route_integration.py tests/test_migration_081_student_status_history.py tests/test_procurement_inventory_isolation.py -q -p no:cacheprovider
```

Result: **509 passed** in 79.07 seconds. `python -m compileall -q blueprints/classes blueprints/inventory tests/test_procurement_inventory_isolation.py tests/test_blueprint_route_integration.py` passed.

Limitations: database behavior is represented by isolated/stubbed cursors. MariaDB locking and deadlock behavior, production tenant data, browser confirmation flow, live permissions, report/print output, migration 081 application and uniform fee-ledger/account reconciliation remain unverified. Nothing was pushed or deployed.


## Classes-owned allocation integrity - 2026-12-16

```text
python -m pytest tests/test_procurement_inventory_isolation.py -k 'class_management_service' -q -p no:cacheprovider
```

Result: **30 passed, 188 deselected**.

The broader regression suite was rerun after the allocation changes:

```text
python -m pytest tests/test_students.py tests/test_exam_fee_isolation.py tests/test_blueprint_route_integration.py tests/test_migration_081_student_status_history.py tests/test_procurement_inventory_isolation.py -q -p no:cacheprovider
```

Result: **512 passed** in 78.79 seconds. `python -m compileall -q blueprints/classes blueprints/inventory tests/test_procurement_inventory_isolation.py tests/test_blueprint_route_integration.py` passed.

Coverage includes closing prior-year current rows, rejecting a duplicate target-year current row, reactivating an inactive target-year allocation, rolling back a partial batch, same-school validation, promotion subject enrollment and promotion history. These tests use recording cursors; MariaDB row-lock/deadlock behavior, real populated allocations, authenticated browser flow and same-year movement history remain unverified.


## Uniform issuance CSRF enforcement - 2026-12-16

Focused request integration test:

```text
python -m pytest tests/test_blueprint_route_integration.py::test_uniform_issuance_page_submits_csrf_token_and_endpoint_rejects_missing_token -q -p no:cacheprovider
```

Result: **1 passed**. With CSRF enabled, a request without a token is rejected; a valid token rendered by the issuance page reaches the existing endpoint validation.

The broader Student/exam/route/migration/inventory-isolation suite was rerun after the route/template change:

```text
python -m pytest tests/test_students.py tests/test_exam_fee_isolation.py tests/test_blueprint_route_integration.py tests/test_migration_081_student_status_history.py tests/test_procurement_inventory_isolation.py -q -p no:cacheprovider
```

Result: **513 passed** in 80.74 seconds.

The focused issuance-route checks (CSRF enforcement, malformed-payload response, and service-validation response) were rerun together afterward: **3 passed** in 2.91 seconds.

Limitations: tests use an isolated app and database fixtures. They do not establish whether any undiscovered external client calls the JSON endpoint, or verify deployed CSRF/session behavior, inventory rows, database triggers, or fee-ledger/account reconciliation.


## Admission Book print renderer availability - 2026-12-16

Rendered the current Admission Book Jinja template with 500 sanitized synthetic records and attempted headless Edge PDF output using a dedicated temporary user-data directory. Edge exited before producing a PDF (`CreateFile: Access is denied`, followed by a fatal Mojo platform-channel error). No visual/page-count acceptance is claimed; browser preview on a functioning desktop remains required.


## Legacy academic-year value synchronization - 2026-12-16

Focused service regression command:

```text
python -m pytest tests/test_students.py -q -p no:cacheprovider
```

Result: **31 passed**. New cases verify that a legacy placement lookup/update/insert uses calendar year 2026 when the corresponding academic-year surrogate ID is 3, and rejects a missing year in the active school before touching the legacy allocation table. The existing admission-flow test also covers the school-scoped year lookup.

Broader Student and integration regression command, including Student, exam-fee isolation, route integration, migration 081, and procurement/inventory isolation:

```text
python -m pytest tests/test_students.py tests/test_exam_fee_isolation.py tests/test_blueprint_route_integration.py tests/test_migration_081_student_status_history.py tests/test_procurement_inventory_isolation.py -q -p no:cacheprovider
```

Result: **516 passed** in 67.52 seconds.

Limitations: these tests use isolated fixtures and recording cursors; they do not verify live MariaDB schema, populated legacy rows, or authenticated browser admission/edit behavior.


## Student Profile Activity and uniform issuance - 2026-12-16

Focused uniform issuance regressions:

```text
python -m pytest tests/test_blueprint_route_integration.py::test_profile_uniform_action_opens_selected_student_issuance_form tests/test_blueprint_route_integration.py::test_inventory_submit_issuance_route_maps_service_validation_to_400 tests/test_procurement_inventory_isolation.py::test_inventory_service_rejects_issuance_for_item_outside_active_school tests/test_procurement_inventory_isolation.py::test_uniform_issuance_records_catalog_price_and_server_calculated_total tests/test_procurement_inventory_isolation.py::test_uniform_issuance_rejects_quantity_above_available_stock_before_writes -q -p no:cacheprovider
```

Result: **5 passed**.

Final broad regression suite:

```text
python -m pytest tests/test_students.py tests/test_exam_fee_isolation.py tests/test_blueprint_route_integration.py tests/test_migration_081_student_status_history.py tests/test_procurement_inventory_isolation.py -q -p no:cacheprovider
```

Result: **517 passed** in 79.61 seconds. Coverage includes Student Profile Activity rendering and visibility, Student route/service changes, uniform issuance stock/catalog validation, and the existing exam, fee, migration, and inventory isolation checks.

Limitations: these are isolated automated tests. They do not verify the live Render build, production uniform stock rows, billing/accounting entries, MariaDB locking behavior, or browser print/layout behavior.


## Data-quality duplicate-candidate review - 2026-12-16

Service tests verify that only repeated, non-placeholder birth-certificate values are considered, grouping is school-scoped, filters and pagination remain bounded, and the result reports the number of matching records. The existing admin route-render test verifies the match count is displayed with the current student profile/edit links.

Focused Student data-quality, peer-link mapping, and route-access/render tests: **3 passed** in 5.21 seconds. The final broad suite, rerun after peer links were added, passed **518 tests** in 81.78 seconds.

Limitations: no production database or representative high-volume dataset was used; duplicate query performance and browser/mobile layout remain to be measured.


## Uniform issuance live screenshot recheck - 2026-12-16

Command:

```text
python -m pytest tests/test_procurement_inventory_isolation.py -k 'issuance or issue_uniform' tests/test_blueprint_route_integration.py::test_profile_uniform_action_opens_selected_student_issuance_form -q -p no:cacheprovider
```

Result: **12 passed, 207 deselected** in 3.16 seconds. This reconfirms local stock-row validation, form disabling for missing inventory setup, and the student-profile handoff.

Limitations: isolated tests do not establish the deployed revision, identify the selected production item, inspect live stock, or confirm the reported fee/account posting.


## Admission Register query and print metadata - 2026-12-16

Focused command:

```text
python -m pytest tests/test_students.py::test_admission_register_uses_complete_school_scoped_query_and_filters tests/test_blueprint_route_integration.py::test_admission_book_route_forwards_filters_and_renders_dates_and_print_layout tests/test_blueprint_route_integration.py::test_admission_book_invalid_date_keeps_other_filters_and_clears_date_range -q -p no:cacheprovider
```

Result: **3 passed** in 4.18 seconds. Checks cover the school-scoped unbounded query, search columns, status/date/class filters, selected filter values, admission dates, latest-current allocation selection, and generated print timestamp.

Broader Student/exam/route/migration/inventory-isolation suite:

```text
python -m pytest tests/test_students.py tests/test_exam_fee_isolation.py tests/test_blueprint_route_integration.py tests/test_migration_081_student_status_history.py tests/test_procurement_inventory_isolation.py -q -p no:cacheprovider
```

Result: **518 passed** in 87.48 seconds. One strengthened assertion was rerun afterward and passed (**1 passed** in 0.33 seconds).

Print attempt: the current Jinja template was rendered with 500 sanitized synthetic records. Headless Chrome failed before PDF generation with Windows access-denied/Mojo platform-channel errors; no page-count or visual acceptance is claimed. A functioning desktop print preview and MariaDB check with representative allocation data remain necessary.


## Data Quality required-field audit - 2026-12-16

Compared `templates/student.html` and `templates/edit_student.html` with `StudentService.get_student_data_quality`. Both forms require first name, surname, gender, category, primary guardian phone and class placement. DOB, birth certificate, email and guardian name are optional.

Added a school-scoped missing-category issue and filter using the existing category column. No new workflow, write or schema change was introduced.

Focused command:

```text
python -m pytest tests/test_students.py -k 'student_data_quality' -q -p no:cacheprovider
```

Result: **4 passed, 30 deselected**. Assertions cover the required category predicate/filter and confirm optional-field absence checks are not introduced.

Broad Student/exam/route/migration/inventory-isolation command:

```text
python -m pytest tests/test_students.py tests/test_exam_fee_isolation.py tests/test_blueprint_route_integration.py tests/test_migration_081_student_status_history.py tests/test_procurement_inventory_isolation.py -q -p no:cacheprovider
```

Result: **519 passed** in 65.85 seconds.

Limitation: automated SQL assertions do not validate representative production rows, authenticated browser behavior or mobile rendering. No merge, push, production write or deployment was performed.


## Parents Register print structure - 2026-12-16

Command:

```text
python -m pytest tests/test_blueprint_route_integration.py::test_parents_register_route_forwards_filters_and_renders_print_register tests/test_students.py::test_parent_register_print_columns_use_content_weighted_widths tests/test_students.py::test_student_mobile_card_layout_is_limited_to_screen_media -q -p no:cacheprovider
```

Result: **3 passed**. The route test checks active search/date filters, printable register heading/date values, and linked-child profile URL. Template assertions check landscape print sizing, repeating headers, tabular display and removal of mobile label pseudo-elements.

Limitation: these checks inspect rendered HTML and CSS rules; they do not replace a real browser print preview or PDF pagination review. The local browser attempt previously failed before generating a PDF.


## Latest combined Student modernization regression suite - 2026-12-16

Command:

```text
python -m pytest tests/test_students.py tests/test_exam_fee_isolation.py tests/test_blueprint_route_integration.py tests/test_migration_081_student_status_history.py tests/test_procurement_inventory_isolation.py -q -p no:cacheprovider
```

Result: **520 passed** in 68.07 seconds. This run includes the required-category data-quality check and the Parents Register route/print-structure regression added during this continuation.

Limitation: route and service tests use isolated fixtures; manual browser, print, live role, production data and external billing checks remain outstanding.

## Guardian phone preservation and latest combined Student modernization suite - 2026-12-16

Focused command:

```text
python -m pytest tests/test_procurement_inventory_isolation.py::test_student_service_admission_persists_required_phone_without_guardian_name tests/test_procurement_inventory_isolation.py::test_student_service_bulk_admission_persists_phone_without_guardian_name tests/test_procurement_inventory_isolation.py::test_student_service_admission_reuses_phone_matched_guardian_and_links_sibling tests/test_procurement_inventory_isolation.py::test_student_service_bulk_admission_reuses_phone_matched_guardian -q -p no:cacheprovider
```

Result: **4 passed** in 0.09 seconds. This covers manual and bulk phone-only guardian storage and reuse of existing same-school phone-matched guardians.

Broad command:

```text
python -m pytest tests/test_students.py tests/test_exam_fee_isolation.py tests/test_blueprint_route_integration.py tests/test_migration_081_student_status_history.py tests/test_procurement_inventory_isolation.py -q -p no:cacheprovider
```

Result: **522 passed** in 68.08 seconds.

Limitations: automated tests do not replace authenticated browser, role, print, production-data, performance, or uniform fee/account reconciliation checks.

## Bulk admission validation alignment - 2026-12-16

Focused command:

```text
python -m pytest tests/test_students.py::test_bulk_admission_normalizes_values_and_requires_route_for_transport tests/test_blueprint_route_integration.py::test_bulk_admission_preview_flags_missing_required_values_and_normalizes_gender tests/test_procurement_inventory_isolation.py::test_student_service_bulk_admission_rejects_missing_manual_required_fields_server_side tests/test_procurement_inventory_isolation.py::test_student_service_bulk_admission_persists_phone_without_guardian_name tests/test_procurement_inventory_isolation.py::test_student_service_bulk_admission_reuses_phone_matched_guardian tests/test_procurement_inventory_isolation.py::test_student_service_bulk_import_students_scopes_successful_rows_and_counts_skips -q -p no:cacheprovider
```

Result: **8 passed** in 2.59 seconds. Coverage includes CSV preview errors and no-default behavior, supported gender/category normalization, required transport route, server-side invalid-row rejection, existing guardian-phone behavior and valid/skipped import counts.

Broad command:

```text
python -m pytest tests/test_students.py tests/test_exam_fee_isolation.py tests/test_blueprint_route_integration.py tests/test_migration_081_student_status_history.py tests/test_procurement_inventory_isolation.py -q -p no:cacheprovider
```

Result: **527 passed** in 70.30 seconds.

Limitations: tests use isolated fixtures/recording cursors. They do not verify authenticated browser correction followed by final submit, multiple duplicate admission numbers within one CSV preview, legacy CSV variations, responsive/keyboard use, live production data, or transport invoice reconciliation against the live Fees ledger.

## Bulk admission duplicate detection and failure summary - 2026-12-16

Follow-up focused command:

```text
python -m pytest tests/test_blueprint_route_integration.py::test_bulk_admission_preview_flags_missing_required_values_and_normalizes_gender tests/test_blueprint_route_integration.py::test_bulk_admission_final_summary_includes_bounded_row_failure_details tests/test_students.py::test_bulk_admission_normalizes_values_and_requires_route_for_transport tests/test_procurement_inventory_isolation.py::test_student_service_bulk_admission_rejects_missing_manual_required_fields_server_side -q -p no:cacheprovider
```

Result: **6 passed** in 4.13 seconds. The preview test covers case-insensitive duplicates in one uploaded file and preserves original source line numbers; the route/service tests cover bounded row-level reasons in the existing redirect flash summary while preserving aggregate counts, fallback row numbering and redirect target.

The full Student/exam/route/migration/inventory-isolation command was rerun after these follow-ups: **528 passed** in 70.12 seconds.

Limitation: final row reasons are bounded to eight rows in the redirect message. An authenticated end-to-end import, long-run feedback presentation, browser accessibility, and legacy CSV behavior remain unverified.

## Same-year class movement history - 2026-12-16

Focused command:

```text
python -m pytest tests/test_students.py tests/test_migration_082_student_class_movement_history.py tests/test_procurement_inventory_isolation.py tests/test_blueprint_route_integration.py -k "test_class_add_students_route or test_profile_activity_timeline_describes_same_year_class_movement or test_record_student_class_movement or test_student_academic_history_includes_forward_only_movements or test_student_service_update_student_updates_parent_and_both_allocation_tables_for_school or test_fees_service_class_correction_replaces_invoice_and_updates_both_allocations or test_class_management_service_reactivates_existing_inactive_year_allocation or test_student_class_movement_migration_is_additive_and_ordered" -q -p no:cacheprovider
```

Result: **10 passed**. Coverage includes migration ordering/schema shape, school-scoped profile history, no-op suppression, Student Profile edits, class reactivation, fee correction reason/actor, route actor forwarding, and timeline rendering.

Broad command:

```text
python -m pytest tests/test_students.py tests/test_exam_fee_isolation.py tests/test_blueprint_route_integration.py tests/test_migration_runner.py tests/test_migration_081_student_status_history.py tests/test_migration_082_student_class_movement_history.py tests/test_procurement_inventory_isolation.py -q -p no:cacheprovider
```

Result: **615 passed** in 72.46 seconds.

Migration 082 DDL validation:

- Executed the migration against the explicitly approved local MariaDB test database after independently verifying the loopback target and database identity.
- Verified all 10 columns, both composite indexes, the InnoDB engine, and `utf8mb4_unicode_ci` collation.
- The table did not exist before this check. The validation removed only the temporary table it created; it did not write student data or leave a persistent schema change.
- Ran the shared movement writer against the temporary MariaDB table using synthetic identifiers only. Verified insert/read visibility, rollback removes an uncommitted row, commit persists the row, and cleaned up the synthetic row before dropping the table.

Limitations: migration 082 has not been applied to production. Production concurrency/locking behavior and authenticated profile rendering against the new table remain unverified. Existing historical class moves cannot be recovered; no backfill is attempted. Selected promotion is available locally; dedicated repetition decisions and promotion reversal remain unverified.

## Uniform issuance fee-posting restoration - 2026-12-17

Focused command:

```text
python -m pytest tests/test_procurement_inventory_isolation.py -k 'uniform_issuance or inventory_service_rejects_issuance or fees_service_posts_uniform_charge or fees_service_preserves_uniform_billing' -q -p no:cacheprovider
```

Result: **13 passed, 211 deselected**. New cases verify issuance updates/creates the legacy `fodebit` row and modern `fee_ledger` charge through FeesService, includes the active same-school Uniform votehead when configured, retains legacy-compatible posting without a votehead, and does not commit internally when the caller owns the transaction. Issuance rolls back receipt/stock work if the financial posting raises an error.

Broad command:

```text
python -m pytest tests/test_students.py tests/test_exam_fee_isolation.py tests/test_blueprint_route_integration.py tests/test_migration_runner.py tests/test_migration_081_student_status_history.py tests/test_migration_082_student_class_movement_history.py tests/test_procurement_inventory_isolation.py -q -p no:cacheprovider
```

Result: **618 passed** in 70.00 seconds.

Limitations: all new issuance database behavior is tested with isolated/stubbed cursors. Production table engines, same-school votehead-to-account mapping, deployed triggers/routines, exactly-once reconciliation, live stock data and authenticated browser submission remain unverified. The operator screenshot's generic `Item not found for the active school` matches the pre-change `HEAD` issuance validator; compare the deployed Render revision and selected item's live same-school catalog/stock rows because the page displays Cardigan stock 98 while POST rejects an item. No commit, push or deployment was performed.

## Student Directory advanced gender and category filters - 2026-12-17

Focused command:

```text
python -m pytest tests/test_students.py::test_student_directory_paginates_unique_school_scoped_filtered_results tests/test_blueprint_route_integration.py::test_student_directory_route_keeps_filters_and_page_in_context tests/test_blueprint_route_integration.py::test_student_directory_ignores_unsupported_gender_and_category_filters tests/test_blueprint_route_integration.py::test_student_directory_print_route_requests_all_filtered_records tests/test_blueprint_route_integration.py::test_student_directory_renders_pagination_and_full_filtered_print_link -q -p no:cacheprovider
```

Result: **5 passed**. Coverage verifies case-normalized gender/category query predicates, school-scoped count/page queries, route allow-list behavior, filter retention through page links and full filtered print, and rendered filter controls.

Broad command:

```text
python -m pytest tests/test_students.py tests/test_exam_fee_isolation.py tests/test_blueprint_route_integration.py tests/test_migration_runner.py tests/test_migration_081_student_status_history.py tests/test_migration_082_student_class_movement_history.py tests/test_procurement_inventory_isolation.py -q -p no:cacheprovider
```

Result: **619 passed** in 72.53 seconds.

Limitations: these checks use isolated data and do not replace authenticated browser, responsive or real printed-output checks. No schema, URL, permission or production data change was made.

## Student Directory historical placement-year filter - 2026-12-17

Focused command:

```text
python -m pytest tests/test_students.py tests/test_blueprint_route_integration.py -q -p no:cacheprovider
```

Result: **277 passed** in 72.54 seconds. Coverage includes school-scoped modern academic-year and legacy calendar-year allocation predicates, year-specific archived class options, invalid year input, and preservation of the selected year through pagination and full filtered print.

Broad command:

```text
python -m pytest tests/test_students.py tests/test_exam_fee_isolation.py tests/test_blueprint_route_integration.py tests/test_migration_runner.py tests/test_migration_081_student_status_history.py tests/test_migration_082_student_class_movement_history.py tests/test_procurement_inventory_isolation.py -q -p no:cacheprovider
```

Result: **620 passed** in 72.07 seconds. After refining historical class choices, the six focused directory service/route checks passed in 4.62 seconds. Browser and printed-output review with representative historical records remain pending.

## Admission Book date display and print column widths - 2026-12-17

Focused service command:

```text
python -m pytest tests/test_students.py -k 'admission_register_date_format or admission_register_uses_complete_school_scoped_query' -q -p no:cacheprovider
```

Result: **9 passed**. Cases cover missing values, date objects, date-only and timestamp strings, retained time and timezone offsets, and visible fallback for unrecognized legacy values.

Focused route/template command:

```text
python -m pytest tests/test_blueprint_route_integration.py::test_admission_book_route_forwards_filters_and_renders_dates_and_print_layout -q -p no:cacheprovider
```

Result: **1 passed**. It renders both date-only and legacy timestamp values and checks that print widths come from the colgroup rather than conflicting header styles.

Broad command:

```text
python -m pytest tests/test_students.py tests/test_exam_fee_isolation.py tests/test_blueprint_route_integration.py tests/test_migration_runner.py tests/test_migration_081_student_status_history.py tests/test_migration_082_student_class_movement_history.py tests/test_procurement_inventory_isolation.py -q -p no:cacheprovider
```

Result: **628 passed** in 72.56 seconds. Browser PDF page fit and pagination remain unverified; the prior headless browser attempt failed before producing a PDF.

## Uniform issuance catalog and stock read - 2026-12-17

Focused checks:

```text
python -m pytest tests/test_procurement_inventory_isolation.py::test_inventory_service_loads_issuance_catalog_and_school_stock_in_one_query tests/test_blueprint_route_integration.py::test_profile_uniform_action_opens_selected_student_issuance_form tests/test_blueprint_route_integration.py::test_uniform_issuance_page_submits_csrf_token_and_endpoint_rejects_missing_token -q -p no:cacheprovider
```

Result: **3 passed** in 4.41 seconds. The service check verifies the catalog/stock join is scoped to the same school and class group; route checks cover the selected student, available stock, disabled unconfigured item, direct item-name payload and CSRF token.

Broad Student/exam/route/migration/inventory-isolation suite:

```text
python -m pytest tests/test_students.py tests/test_exam_fee_isolation.py tests/test_blueprint_route_integration.py tests/test_migration_runner.py tests/test_migration_081_student_status_history.py tests/test_migration_082_student_class_movement_history.py tests/test_procurement_inventory_isolation.py -q -p no:cacheprovider
```

Result: **629 passed** in 73.21 seconds. This does not verify the live Render revision or database rows. The production screenshot's generic rejection is not emitted by the current issuance validator; compare the deployed revision and inspect the exact submitted item name and matching same-school catalog/stock records before retrying.

## Student Profile module permission visibility - 2026-12-17

Focused integration command:

```text
python -m pytest tests/test_blueprint_route_integration.py::test_student_profile_loads_attendance_for_selected_school_and_preserves_tab_filters -q -p no:cacheprovider
```

Result: **1 passed**. It verifies that a Students-only user does not query fee summaries/payment history, Fees statement summaries, or uniform history; the fee/uniform tabs/actions and financial print summary are absent; related activity events are suppressed; and the legacy student statement alias does not forward to Fees. The existing super-admin visibility and authorized profile behavior remain covered.

Permission-matrix follow-up: the same route test now also exercises Fees-only and Inventory-Uniform-only grants. Fees-only users see and load fee data while uniform history and issuance actions remain absent; Uniform-only users see and load uniform data while Fees data, tab, print summary, and statement link remain absent. Each case checks that the denied service methods are not called and that the allowed tab is selected through the existing `profile_tab` query parameter.

Full route integration file:

```text
python -m pytest tests/test_blueprint_route_integration.py -q -p no:cacheprovider
```

Result: **236 passed** in 71.55 seconds.

Broad Student/Fees/Exam/route/migration/Inventory-isolation command:

```text
python -m pytest tests/test_students.py tests/test_exam_fee_isolation.py tests/test_blueprint_route_integration.py tests/test_migration_runner.py tests/test_migration_081_student_status_history.py tests/test_migration_082_student_class_movement_history.py tests/test_procurement_inventory_isolation.py -q -p no:cacheprovider
```

Result: **629 passed** in 76.90 seconds after the independent-grant and zero-stock issuance assertions. Authenticated review with actual school roles remains pending.

Follow-up after aligning the Edit Profile action with its existing `admin_required` route:

```text
python -m pytest tests/test_blueprint_route_integration.py::test_student_profile_loads_attendance_for_selected_school_and_preserves_tab_filters -q -p no:cacheprovider
```

Result: **1 passed**. The test confirms admins retain the Edit Profile link and non-admin Student viewers do not see it. Re-running the broad command above after the combined profile permission changes passed **629 tests** in 72.55 seconds.

Uniform inventory-mismatch diagnostic check:

```text
python -m pytest tests/test_procurement_inventory_isolation.py::test_inventory_service_rejects_issuance_for_item_outside_active_school -q -p no:cacheprovider
```

Result: **1 passed**. The missing-stock error includes the item name and directs the operator to reload and verify the active school's stock before retrying.

Issuance availability follow-up:

```text
python -m pytest tests/test_blueprint_route_integration.py::test_profile_uniform_action_opens_selected_student_issuance_form tests/test_procurement_inventory_isolation.py::test_inventory_service_rejects_issuance_for_item_outside_active_school tests/test_procurement_inventory_isolation.py::test_uniform_issuance_rejects_quantity_above_available_stock_before_writes -q -p no:cacheprovider
```

Result: **3 passed**. The form now has regression coverage for both an item with no stock record and a configured item with zero stock; both are disabled. The service rejects missing stock rows and quantities above recorded stock before writing receipts or movements.

## Full repository suite - 2026-12-17

Command:

```text
python -m pytest -q -p no:cacheprovider
```

Result: **951 passed, 8 failed** (959 collected) in 108.02 seconds. All failures are in unmodified `tests/test_platform_routes.py` and are platform presentation/content assertions:

- `test_subscriptions_list_filters_by_reason_code`
- `test_subscriptions_list_surfaces_entitlement_snapshot`
- `test_platform_dashboard_shows_metrics_cards`
- `test_platform_plan_create_and_edit_workflow`
- `test_platform_dashboard_renders_chart_surfaces`
- `test_super_admin_can_edit_platform_user_scope_and_user_list_shows_named_badges`
- `test_platform_user_directory_filters_by_role_status_school_and_search`
- `test_platform_user_edit_page_shows_recent_audit_history`

The first failure was rerun alone and reproduced. `platform_bp` and `tests/test_platform_routes.py` are unmodified in the current worktree, so these failures were left outside the Student Module scope. The latest Student/Fees/Exam/route/migration/Inventory-isolation run remains **629 passed**; the final uniform missing-stock diagnostic change also passes its focused service test.

## Follow-up verification - inventory ID and register layout - 2026-12-17

Command:

```text
python -m pytest tests/test_procurement_inventory_isolation.py::test_uniform_issuance_resolves_submitted_inventory_id_to_school_canonical_name tests/test_procurement_inventory_isolation.py::test_uniform_issuance_rejects_inventory_id_from_another_school tests/test_procurement_inventory_isolation.py::test_inventory_service_rejects_issuance_for_item_outside_active_school tests/test_blueprint_route_integration.py::test_profile_uniform_action_opens_selected_student_issuance_form tests/test_students.py::test_student_mobile_card_layout_is_limited_to_screen_media tests/test_students.py::test_parent_register_print_columns_use_content_weighted_widths tests/test_blueprint_route_integration.py::test_admission_book_route_forwards_filters_and_renders_dates_and_print_layout -q -p no:cacheprovider
```

Result: **7 passed** in 5.41 seconds. Coverage confirms the form submits the displayed inventory ID, the service resolves the active-school canonical name for catalog pricing, foreign-school IDs are rejected, the exact-name compatibility path remains, and the bundled grid classes and Admission Book widths are represented in the templates. This is focused regression coverage, not a rerun of the broad suite or a live billing transaction. Live issuance, financial reconciliation, authenticated role checks, and responsive interaction at exact CSS viewport sizes remain pending.

## Selected-learner promotion and latest relevant regression - 2026-12-17

Focused service and route selection:

```text
python -m pytest tests/test_procurement_inventory_isolation.py::test_class_management_service_promotes_students_with_school_scoped_updates tests/test_procurement_inventory_isolation.py::test_class_management_service_promotes_only_selected_current_students_atomically tests/test_procurement_inventory_isolation.py::test_class_management_service_rejects_stale_selected_student_before_writes tests/test_procurement_inventory_isolation.py::test_class_management_service_rejects_empty_or_malformed_promotion_selection tests/test_procurement_inventory_isolation.py::test_class_management_service_rejects_promotion_outside_next_configured_year tests/test_procurement_inventory_isolation.py::test_class_management_service_promotion_class_options_include_school_scoped_roster_counts tests/test_procurement_inventory_isolation.py::test_class_management_service_rejects_repeated_promotion_after_destination_allocation_exists tests/test_blueprint_route_integration.py::test_get_students_by_class_route_returns_school_scoped_current_roster tests/test_blueprint_route_integration.py::test_get_students_by_class_route_rejects_invalid_class_id tests/test_blueprint_route_integration.py::test_get_students_by_class_route_is_admin_only tests/test_blueprint_route_integration.py::test_class_promotion_page_exposes_whole_class_and_selected_student_modes tests/test_blueprint_route_integration.py::test_class_promote_route_forwards_selected_alphanumeric_students tests/test_blueprint_route_integration.py::test_class_promote_route_rejects_unknown_scope_without_promoting_whole_class -q -p no:cacheprovider
```

Result: **17 passed** in 5.32 seconds. The tests cover the retained whole-class path, selected alphanumeric Admission Numbers, duplicate normalization, stale/invalid selection rejection, tenant-scoped roster reads, admin-only access, destination-year and subject behavior, repeated-promotion conflict handling, and database connection closure on the promotion response. The promotion page's inline JavaScript also passed `node --check`.

Latest relevant regression command:

```text
python -m pytest tests/test_students.py tests/test_exam_fee_isolation.py tests/test_blueprint_route_integration.py tests/test_migration_runner.py tests/test_migration_081_student_status_history.py tests/test_migration_082_student_class_movement_history.py tests/test_procurement_inventory_isolation.py -q -p no:cacheprovider
```

Result: **645 passed** in 80.86 seconds. An initial run exposed a missing item-name fallback in the insufficient-stock diagnostic; the fallback was corrected and both the issuance-focused rerun (**4 passed**) and this full relevant regression passed afterward. This evidence is local; it does not verify production database rows, authenticated browser operation, migration deployment, or financial reconciliation.

## Grade repetition and current relevant regression - 2026-12-17

Focused promotion/repetition service and route selection:

```text
python -m pytest tests/test_procurement_inventory_isolation.py::test_class_management_service_promotes_students_with_school_scoped_updates tests/test_procurement_inventory_isolation.py::test_class_management_service_promotes_only_selected_current_students_atomically tests/test_procurement_inventory_isolation.py::test_class_management_service_rejects_stale_selected_student_before_writes tests/test_procurement_inventory_isolation.py::test_class_management_service_rejects_empty_or_malformed_promotion_selection tests/test_procurement_inventory_isolation.py::test_class_management_service_rejects_promotion_outside_next_configured_year tests/test_procurement_inventory_isolation.py::test_class_management_service_promotion_class_options_include_school_scoped_roster_counts tests/test_procurement_inventory_isolation.py::test_class_management_service_rejects_repeated_promotion_after_destination_allocation_exists tests/test_blueprint_route_integration.py::test_get_students_by_class_route_returns_school_scoped_current_roster tests/test_blueprint_route_integration.py::test_get_students_by_class_route_rejects_invalid_class_id tests/test_blueprint_route_integration.py::test_get_students_by_class_route_is_admin_only tests/test_blueprint_route_integration.py::test_class_promotion_page_exposes_whole_class_and_selected_student_modes tests/test_blueprint_route_integration.py::test_class_promote_route_forwards_selected_alphanumeric_students tests/test_blueprint_route_integration.py::test_class_promote_route_rejects_unknown_scope_without_promoting_whole_class tests/test_procurement_inventory_isolation.py::test_class_management_service_records_grade_repetition_in_existing_promotion_log tests/test_procurement_inventory_isolation.py::test_class_management_service_rejects_repetition_to_different_configured_grade tests/test_procurement_inventory_isolation.py::test_class_management_service_rejects_unknown_progression_type_before_transaction tests/test_blueprint_route_integration.py::test_class_promote_route_forwards_grade_repetition_decision -q -p no:cacheprovider
```

Result: **21 passed** in 4.62 seconds. The existing Classes workflow keeps whole-class promotion as the default and now also exposes a repeat-grade decision. Repetition must target the same configured class name and class-group code in the next academic year; the choice is written to the existing promotion log notes in the same transaction. The extension adds no endpoint or schema change.

Latest relevant regression command:

```text
python -m pytest tests/test_students.py tests/test_exam_fee_isolation.py tests/test_blueprint_route_integration.py tests/test_migration_runner.py tests/test_migration_081_student_status_history.py tests/test_migration_082_student_class_movement_history.py tests/test_procurement_inventory_isolation.py -q -p no:cacheprovider
```

Result: **649 passed** in 81.44 seconds. The promotion template's inline JavaScript also passed `node --check`. These are local checks; authenticated browser confirmation, production class/year data, concurrent progression attempts, deployed inventory-ID issuance behavior and live financial reconciliation remain unverified.

## Parents Register pagination and full filtered print - 2026-12-17

Focused service and route command:

```text
python -m pytest tests/test_students.py::test_parents_register_filters_dates_and_returns_linkable_student_details tests/test_students.py::test_parents_register_page_bounds_parent_rows_and_reports_pagination tests/test_students.py::test_parents_register_explicit_print_mode_returns_all_filtered_guardians tests/test_blueprint_route_integration.py::test_parents_register_route_forwards_filters_and_renders_print_register tests/test_blueprint_route_integration.py::test_parents_register_print_route_requests_full_filtered_register tests/test_blueprint_route_integration.py::test_parents_register_rejects_invalid_date_range_and_resets_filters tests/test_procurement_inventory_isolation.py::test_parent_register_empty_page_is_school_scoped -q -p no:cacheprovider
```

Result: **7 passed** in 7.58 seconds. A follow-up page-query-count assertion passed **1 test**. Tests cover the school-scoped guardian count/page/detail queries, 50-row limit, linked students, preserved keyword/date filters, invalid date handling, and an explicit unbounded filtered print view. Screen requests use five queries (including the two existing schema probes); full print uses four. Latency and MariaDB query plans were not measured.

Latest relevant Student/Fees/Exam/route/migration/Inventory-isolation command:

```text
python -m pytest tests/test_students.py tests/test_exam_fee_isolation.py tests/test_blueprint_route_integration.py tests/test_migration_runner.py tests/test_migration_081_student_status_history.py tests/test_migration_082_student_class_movement_history.py tests/test_procurement_inventory_isolation.py -q -p no:cacheprovider
```

Result: **653 passed** in 85.01 seconds. The first run had 652 passes and one older test failure because it asserted the service's former bare-list result; the test was updated to verify the new structured empty-page contract and its school scope, then the full relevant suite was rerun. Existing Parents screenshots/PDFs predate the new screen pagination and print handoff, so browser and print acceptance remain open.

## Uniform issuance stable-ID follow-up - 2026-12-17

Focused route and service checks for the current uncommitted item-ID submission change:

```text
python -m pytest tests/test_procurement_inventory_isolation.py::test_uniform_issuance_resolves_submitted_inventory_id_to_school_canonical_name tests/test_procurement_inventory_isolation.py::test_uniform_issuance_rejects_inventory_id_from_another_school tests/test_procurement_inventory_isolation.py::test_uniform_issuance_records_catalog_price_and_server_calculated_total tests/test_procurement_inventory_isolation.py::test_uniform_issuance_rolls_back_stock_and_receipt_when_fee_posting_fails tests/test_procurement_inventory_isolation.py::test_uniform_issuance_rejects_client_price_or_total_that_differs_from_catalog tests/test_procurement_inventory_isolation.py::test_uniform_issuance_rejects_quantity_above_available_stock_before_writes tests/test_procurement_inventory_isolation.py::test_uniform_issuance_checks_duplicate_item_quantities_as_one_stock_request tests/test_procurement_inventory_isolation.py::test_uniform_issuance_rejects_fractional_or_non_finite_quantity tests/test_blueprint_route_integration.py::test_uniform_issuance_page_submits_csrf_token_and_endpoint_rejects_missing_token -q -p no:cacheprovider
```

Result: **12 passed** in 2.40 seconds. Separate source inspection of the previously reported Render commit `0af040e` confirmed that its issuance validator looks up stock by submitted item name and raises the exact generic error shown in the production screenshot. The current worktree submits a stable inventory ID and rejects foreign-school IDs; it is still uncommitted and undeployed. This does not establish the live Render revision, production inventory rows, or exact accounting reconciliation.

## Uniform issuance revalidation - 2026-12-17

Focused command:

```text
python -m pytest tests/test_procurement_inventory_isolation.py tests/test_blueprint_route_integration.py -q -p no:cacheprovider -k "uniform_issuance or profile_uniform_action or inventory_submit_issuance"
```

Result: **16 passed, 471 deselected** in 4.52 seconds. This current-worktree run covers stable-ID/canonical-name resolution, tenant rejection, issuance validation and rollback, the selected-student form handoff, CSRF and submit-route handling. A read-only GitHub source fetch at `0af040e` independently confirmed that the historical issuance validator used the name-only lookup and emitted the screenshot's generic error. This does not verify the current Render revision, production rows or live fee/account reconciliation.

## Register filter reset links - 2026-12-17

Focused command:

```text
python -m pytest tests/test_blueprint_route_integration.py::test_admission_book_route_forwards_filters_and_renders_dates_and_print_layout tests/test_blueprint_route_integration.py::test_parents_register_route_forwards_filters_and_renders_print_register -q -p no:cacheprovider
```

Result: **2 passed** in 5.21 seconds. Rendered routes verify that active Admission Book and Parents Register filters remain selected and expose Clear/Reset links targeting the existing unfiltered URLs. No route or filter behavior changed.

## Uniform issuance ID-only name resolution - 2026-12-17

The stable-ID validator no longer requires a client display name when a valid `item_id` is present. It continues to require a name for legacy name-only clients. The new regression verifies that the service uses the same-school stock row's canonical item name to validate the configured price when the client name is empty.

Latest relevant Student/Fees/Exam/route/migration/Inventory-isolation command:

```text
python -m pytest tests/test_students.py tests/test_exam_fee_isolation.py tests/test_blueprint_route_integration.py tests/test_migration_runner.py tests/test_migration_081_student_status_history.py tests/test_migration_082_student_class_movement_history.py tests/test_procurement_inventory_isolation.py -q -p no:cacheprovider
```

Result: **654 passed** in 86.65 seconds. This covers the new ID-only case plus the previous suite. Browser operation, production stock rows, deployed revision, receipt/account reconciliation, and release migration application remain unverified.

## Admission-number uniqueness compatibility - 2026-12-17

Focused admission checks:

```text
python -m pytest tests/test_procurement_inventory_isolation.py::test_student_service_rejects_admission_number_already_used_by_another_school tests/test_procurement_inventory_isolation.py::test_student_bulk_import_rejects_admission_number_used_by_another_school tests/test_procurement_inventory_isolation.py::test_student_service_admit_student_writes_parent_and_class_allocation_for_school tests/test_procurement_inventory_isolation.py::test_student_service_generates_next_numeric_number_and_skips_global_collision -q -p no:cacheprovider
```

Result: **4 passed**. The new manual and bulk cases verify a globally occupied number cannot be inserted for another school under the current legacy key; the transaction rolls back when applicable and the shared named lock is released. This validates service behavior with recording-cursor fixtures; it does not verify production DDL or concurrent writes against MariaDB.

## Complete relevant suite refresh - 2026-12-17

Command:

```text
python -m pytest tests/test_students.py tests/test_exam_fee_isolation.py tests/test_blueprint_route_integration.py tests/test_migration_runner.py tests/test_migration_081_student_status_history.py tests/test_migration_082_student_class_movement_history.py tests/test_procurement_inventory_isolation.py -q -p no:cacheprovider
```

Result: **656 passed** in 85.27 seconds. This rerun includes the admission-number collision tests and the current profile, Parents Register, uniform stable-ID, progression, and migration regressions. It verifies local behavior with the suite fixtures; browser acceptance, production schema/migration state, live uniform stock and accounting reconciliation, and representative production-scale performance remain unverified.

## Admission Book bounded pages and complete filtered print - 2026-12-17

Focused command:

```text
python -m pytest tests/test_students.py::test_admission_register_uses_complete_school_scoped_query_and_filters tests/test_students.py::test_admission_register_page_bounds_screen_rows_and_clamps_page tests/test_students.py::test_admission_register_print_mode_returns_all_filtered_rows_without_screen_limit tests/test_blueprint_route_integration.py::test_admission_book_route_forwards_filters_and_renders_dates_and_print_layout tests/test_blueprint_route_integration.py::test_admission_book_invalid_date_keeps_other_filters_and_clears_date_range tests/test_blueprint_route_integration.py::test_admission_book_print_route_uses_complete_filtered_result -q -p no:cacheprovider
```

Result: **6 passed** in 4.56 seconds. Normal screen requests count matching school-scoped students and return at most 50 ordered rows; page links preserve keyword, class, status, and date filters, and row numbering continues across pages. The explicit `print_all=1` path skips screen pagination and returns the complete filtered result. The focused change is read-only and keeps the existing route and filter names. The latest complete relevant Student/Fees/Exam/route/migration/Inventory-isolation suite passed **659 tests** in 87.47 seconds. The count/page query plan, browser print pagination, and physical print fit remain unverified.

## Uniform issuance live-error follow-up - 2026-12-17

Focused command:

```text
python -m pytest tests/test_procurement_inventory_isolation.py::test_inventory_service_rejects_issuance_for_item_outside_active_school tests/test_procurement_inventory_isolation.py::test_uniform_issuance_resolves_submitted_inventory_id_to_school_canonical_name tests/test_procurement_inventory_isolation.py::test_uniform_issuance_can_resolve_name_when_only_inventory_id_is_submitted tests/test_procurement_inventory_isolation.py::test_uniform_issuance_rejects_inventory_id_from_another_school tests/test_blueprint_route_integration.py::test_profile_uniform_action_opens_selected_student_issuance_form tests/test_blueprint_route_integration.py::test_inventory_submit_issuance_route_rejects_malformed_payload tests/test_blueprint_route_integration.py::test_uniform_issuance_page_submits_csrf_token_and_endpoint_rejects_missing_token tests/test_blueprint_route_integration.py::test_inventory_submit_issuance_route_maps_service_validation_to_400 -q -p no:cacheprovider
```

Result: **8 passed**. The live screenshot's generic error matches the name-only validator in `origin/main`; the stable inventory-ID handoff is present only in the uncommitted local worktree. The screenshot does not identify which posted line failed, and no production stock rows were queried.

## Student profile preservation and role checks - 2026-12-17

Focused command:

```text
python -m pytest tests/test_blueprint_route_integration.py::test_student_directory_renders_pagination_and_full_filtered_print_link tests/test_blueprint_route_integration.py::test_student_profile_loads_attendance_for_selected_school_and_preserves_tab_filters tests/test_blueprint_route_integration.py::test_student_status_route_requires_reason_before_database_access tests/test_blueprint_route_integration.py::test_student_status_route_denies_non_admin_before_database_access tests/test_blueprint_route_integration.py::test_student_data_quality_route_renders_admin_filtered_results tests/test_blueprint_route_integration.py::test_student_data_quality_route_denies_non_admin_before_database_access tests/test_students.py::test_student_status_toggle_flips_active_and_blocked_states tests/test_students.py::test_student_status_history_is_school_scoped_and_limit_is_bounded tests/test_students.py::test_profile_activity_timeline_reuses_dated_history_and_gates_admin_events tests/test_students.py::test_student_data_quality_duplicate_filter_is_school_scoped_and_read_only -q -p no:cacheprovider
```

Result: **13 passed**. The checks cover all rendered profile panels and Activity links, Data Quality Directory-link visibility and route denial, status mutation role/reason validation, school-scoped status history, and the read-only duplicate review. Live browser, keyboard, mobile, print, production-role and database/accounting verification remain pending.

## Student Directory filter and preservation checks - 2026-12-17

Focused command:

```text
python -m pytest -vv tests/test_blueprint_route_integration.py::test_student_directory_ignores_unsupported_gender_and_category_filters tests/test_blueprint_route_integration.py::test_student_directory_renders_pagination_and_full_filtered_print_link tests/test_blueprint_route_integration.py::test_student_directory_route_keeps_filters_and_page_in_context tests/test_blueprint_route_integration.py::test_student_directory_print_route_requests_all_filtered_records tests/test_students.py::test_student_directory_paginates_unique_school_scoped_filtered_results tests/test_students.py::test_student_directory_historical_class_options_include_school_year_archives tests/test_students.py::test_student_directory_full_result_mode_preserves_filters_without_limit -p no:cacheprovider
```

Result: **7 passed**. The route/render checks retain active filters in Previous/Next and full-print links, reset filters to the base URL, preserve the current directory actions and column labels, and show the existing empty state. Service checks cover bounded unique school-scoped pages, historical-year query construction and complete filtered results without a limit. Browser bulk-selection behavior, live modern/legacy allocation data, and physical print/mobile layout remain unverified.

## Student Directory year-membership and Uniform issuance recheck - 2026-12-17

Command:

```text
python -m pytest tests/test_procurement_inventory_isolation.py::test_inventory_service_rejects_issuance_for_item_outside_active_school tests/test_procurement_inventory_isolation.py::test_uniform_issuance_resolves_submitted_inventory_id_to_school_canonical_name tests/test_procurement_inventory_isolation.py::test_uniform_issuance_can_resolve_name_when_only_inventory_id_is_submitted tests/test_procurement_inventory_isolation.py::test_uniform_issuance_rejects_inventory_id_from_another_school tests/test_blueprint_route_integration.py::test_profile_uniform_action_opens_selected_student_issuance_form tests/test_blueprint_route_integration.py::test_inventory_submit_issuance_route_rejects_malformed_payload tests/test_blueprint_route_integration.py::test_uniform_issuance_page_submits_csrf_token_and_endpoint_rejects_missing_token tests/test_blueprint_route_integration.py::test_inventory_submit_issuance_route_maps_service_validation_to_400 tests/test_students.py::test_student_directory_paginates_unique_school_scoped_filtered_results tests/test_students.py::test_student_directory_historical_class_options_include_school_year_archives tests/test_students.py::test_student_directory_full_result_mode_preserves_filters_without_limit tests/test_blueprint_route_integration.py::test_student_directory_route_keeps_filters_and_page_in_context tests/test_blueprint_route_integration.py::test_student_directory_print_route_requests_all_filtered_records -q -p no:cacheprovider
```

Result: **13 passed** in 4.65 seconds. Coverage includes the local stable inventory-ID handoff, same-school issuance validation, CSRF/route validation, and the historical-year directory query requiring an actual modern or legacy allocation in that year. Historical-year result behavior against populated MariaDB, the live deployed revision, browser behavior, and uniform fee/account reconciliation remain unverified. No production data was accessed.

## Complete relevant regression refresh - 2026-12-17

Command:

```text
python -m pytest tests/test_students.py tests/test_exam_fee_isolation.py tests/test_blueprint_route_integration.py tests/test_migration_runner.py tests/test_migration_081_student_status_history.py tests/test_migration_082_student_class_movement_history.py tests/test_procurement_inventory_isolation.py -q -p no:cacheprovider
```

Result: **660 passed** in 90.29 seconds. This includes the latest Student Directory historical-year query correction, uniform issuance stable-ID regressions, role/preservation checks, and relevant migration/service/route tests. It does not verify actual production deployment, populated-MariaDB historical allocation results, browser/print/accessibility behavior, migration rollout, or live uniform fee/account reconciliation. No production database was accessed.

## Profile display rules and generated print timestamp - 2026-12-17

Focused command:

```text
python -m pytest tests/test_blueprint_route_integration.py::test_student_profile_loads_attendance_for_selected_school_and_preserves_tab_filters tests/test_students.py::test_admission_register_date_format_preserves_meaningful_time -q -p no:cacheprovider
```

Result: **11 passed**. Render coverage confirms missing payment mode is “Not recorded,” blank identity/placement values avoid `N/A`/assumed Cash, and the profile admission date, birth date and generated print timestamp use the shared formatter. The complete relevant Student/Fees/Exam/route/migration/Inventory-isolation suite was then rerun:

```text
python -m pytest tests/test_students.py tests/test_exam_fee_isolation.py tests/test_blueprint_route_integration.py tests/test_migration_runner.py tests/test_migration_081_student_status_history.py tests/test_migration_082_student_class_movement_history.py tests/test_procurement_inventory_isolation.py -q -p no:cacheprovider
```

Result: **662 passed** in 89.65 seconds. These are local automated checks; authenticated browser/print verification and production uniform stock/account reconciliation remain open. The production screenshot still shows the old generic name-based issuance error; the local stable-ID correction is not deployed.

## Active/Blocked status presentation consistency - 2026-12-17

Focused service, query, and rendered-profile command:

```text
python -m pytest tests/test_students.py::test_student_status_display_matches_existing_binary_status_semantics tests/test_students.py::test_admission_register_uses_complete_school_scoped_query_and_filters tests/test_students.py::test_admission_register_page_bounds_screen_rows_and_clamps_page tests/test_students.py::test_admission_register_print_mode_returns_all_filtered_rows_without_screen_limit tests/test_students.py::test_student_directory_paginates_unique_school_scoped_filtered_results tests/test_students.py::test_parents_register_filters_dates_and_returns_linkable_student_details tests/test_blueprint_route_integration.py::test_student_profile_loads_attendance_for_selected_school_and_preserves_tab_filters tests/test_blueprint_route_integration.py::test_admission_book_route_forwards_filters_and_renders_dates_and_print_layout -q -p no:cacheprovider
```

Result: **17 passed**. Display labels, list filters, and status mutation now agree for the existing canonical/legacy binary values; unfamiliar stored values stay visible for review. The final complete relevant Student/Fees/Exam/route/migration/Inventory-isolation suite passed **676 tests** in 115.86 seconds. This does not establish which status values exist in production or replace authenticated browser verification.

## Uniform issuance collation compatibility - 2026-12-17

Focused command:

```text
python -m pytest tests/test_procurement_inventory_isolation.py -k "inventory_service_scopes_student_and_receipt_register_reads_to_school or inventory_service_loads_issuance_catalog_and_school_stock_in_one_query or uniform_issuance" tests/test_blueprint_route_integration.py::test_profile_uniform_action_opens_selected_student_issuance_form tests/test_blueprint_route_integration.py::test_uniform_issuance_page_explains_when_student_or_catalog_cannot_load tests/test_blueprint_route_integration.py::test_uniform_issuance_page_submits_csrf_token_and_endpoint_rejects_missing_token -q -p no:cacheprovider
```

Result: **18 passed, 226 deselected**. This covers the collation-normalized class-group/catalog/stock and price comparisons, modern and legacy current-placement lookup, school scoping, actionable page states when student/class group/catalog data is missing, stock and billing regressions, and the profile-to-issuance handoff. It does not confirm catalog rows in the local browser or verify current production schema/data.

## Complete relevant regression refresh after uniform lookup fallback - 2026-12-17

Command:

```text
python -m pytest tests/test_students.py tests/test_exam_fee_isolation.py tests/test_blueprint_route_integration.py tests/test_migration_runner.py tests/test_migration_081_student_status_history.py tests/test_migration_082_student_class_movement_history.py tests/test_procurement_inventory_isolation.py -q -p no:cacheprovider
```

Result: **679 passed** in 121.62 seconds. This supersedes the prior relevant-suite total and includes the uniform issuance placement fallback, collation-safe comparisons, and actionable unavailable-data page tests. It remains local automated evidence; browser loading for the reported student, production data/schema, deployment state, and live financial reconciliation are not verified.

## Complete relevant regression after uniform price maintenance repair - 2026-12-17

Command:

```text
python -m pytest tests/test_students.py tests/test_exam_fee_isolation.py tests/test_blueprint_route_integration.py tests/test_migration_runner.py tests/test_migration_081_student_status_history.py tests/test_migration_082_student_class_movement_history.py tests/test_procurement_inventory_isolation.py -q -p no:cacheprovider
```

Result: **680 passed** in 114.19 seconds. Includes the uniform issuance class-group lookup fallback and the restored uniform price maintenance page, route rendering, and valid price update. This remains local automated evidence; browser confirmation against the operator's local database, production rows, migration rollout, and live financial reconciliation are still open.

## Complete relevant regression after uniform price precision validation - 2026-12-17

Command:

```text
python -m pytest tests/test_students.py tests/test_exam_fee_isolation.py tests/test_blueprint_route_integration.py tests/test_migration_runner.py tests/test_migration_081_student_status_history.py tests/test_migration_082_student_class_movement_history.py tests/test_procurement_inventory_isolation.py -q -p no:cacheprovider
```

Result: **683 passed** in 123.43 seconds. The suite includes uniform price manager rendering/update and rejects NaN, infinity, and prices with more than two decimal places. It remains local automated evidence; browser confirmation against the operator's database, live database/schema, migration rollout, and uniform fee/account reconciliation remain unverified.

## Uniform empty-catalog administrator shortcut - 2026-12-17

Command:

```text
python -m pytest tests/test_blueprint_route_integration.py::test_uniform_issuance_page_explains_when_student_or_catalog_cannot_load tests/test_blueprint_route_integration.py::test_uniform_issuance_page_hides_price_manager_shortcut_from_non_admins tests/test_blueprint_route_integration.py::test_profile_uniform_action_opens_selected_student_issuance_form -q -p no:cacheprovider
```

Result: **5 passed**. The shortcut appears only for an empty configured class-group catalog and an admin session; missing student/placement states and non-admin views do not show it. Browser verification against the operator's data remains pending.

## Student profile admission-form quick action - 2026-12-17

Focused command:

```text
python -m pytest tests/test_blueprint_route_integration.py::test_student_profile_loads_attendance_for_selected_school_and_preserves_tab_filters -q -p no:cacheprovider
```

Result: **1 passed**. The profile now exposes the already-existing admission-form print route; the regression confirms it remains available to both admin and non-admin profile viewers while other role-gated actions retain their access behavior. Actual browser printing still needs review.

## Student Directory malformed and reversed date filters - 2026-12-17

Command:

```text
python -m pytest tests/test_blueprint_route_integration.py::test_student_directory_route_keeps_filters_and_page_in_context tests/test_blueprint_route_integration.py::test_student_directory_clears_invalid_date_range_and_preserves_other_filters tests/test_blueprint_route_integration.py::test_student_directory_renders_pagination_and_full_filtered_print_link -q -p no:cacheprovider
```

Result: **4 passed**. Valid dates still reach the service; malformed and reversed ranges are cleared before the query while other filters are preserved. No database was accessed. Browser/date-picker review remains pending.

## Admission Book date and print correctness - 2026-12-17

Focused command:

```text
python -m pytest tests/test_blueprint_route_integration.py -k 'admission_book' -q -p no:cacheprovider
```

Result: **3 passed**. Covers filtered page rendering, time-preserving admission dates, correct printed record count and full-print route forwarding.

Complete relevant regression command:

```text
python -m pytest tests/test_students.py tests/test_exam_fee_isolation.py tests/test_blueprint_route_integration.py tests/test_migration_runner.py tests/test_migration_081_student_status_history.py tests/test_migration_082_student_class_movement_history.py tests/test_procurement_inventory_isolation.py -q -p no:cacheprovider
```

Result: **691 passed** in 130.88 seconds. This does not replace authenticated browser/PDF review, production migration rollout, or live uniform/accounting reconciliation.

## Student and uniform template syntax check - 2026-12-17

Command:

```text
python -c "from app import app; names=['manage_stock.html','manage_prices.html','issue_form.html','student_profile.html','admission_book.html','parents_register.html']; print('\\n'.join(f'{name}: OK' if app.jinja_env.get_template(name) else f'{name}: MISSING' for name in names))"
```

Result: all six templates compiled successfully. This confirms local template syntax only; it does not reproduce the screenshot in a browser or identify the revision served by that browser.

## Attendance module and profile access verification - 2026-12-17

Command:

```text
python -m pytest tests/test_attendance_routes.py tests/test_attendance_isolation.py -q -p no:cacheprovider
```

Result: **8 passed**. Tests cover attendance route behavior, tenant isolation, inclusive period parameters, and saved-row counting. The Student Profile integration test additionally verifies non-admin access does not render or query the Attendance panel. Production-data comparison remains unverified.

## Student Directory bulk-selection feedback - 2026-12-17

Focused command:

```text
python -m pytest tests/test_blueprint_route_integration.py::test_student_directory_renders_pagination_and_full_filtered_print_link -q -p no:cacheprovider
```

Result: **1 passed**. Render coverage checks the select-all control, per-row checkboxes, current-page print action, live selected-count announcement, and synchronization code for checked/indeterminate states. Browser interaction is not covered.

Combined relevant regression command:

```text
python -m pytest tests/test_students.py tests/test_attendance_routes.py tests/test_attendance_isolation.py tests/test_exam_fee_isolation.py tests/test_blueprint_route_integration.py tests/test_migration_runner.py tests/test_migration_081_student_status_history.py tests/test_migration_082_student_class_movement_history.py tests/test_procurement_inventory_isolation.py -q -p no:cacheprovider
```

Result: **699 passed** in 137.54 seconds.

## Student Profile dash placeholders and zero-valued identity data - 2026-12-17

Focused command:

```text
python -m pytest tests/test_blueprint_route_integration.py::test_student_profile_loads_attendance_for_selected_school_and_preserves_tab_filters -q -p no:cacheprovider
```

Result: **1 passed**. A profile fixture containing dash markers for placement fields renders context-specific labels; National ID `0` remains visible.

Combined relevant regression command:

```text
python -m pytest tests/test_students.py tests/test_attendance_routes.py tests/test_attendance_isolation.py tests/test_exam_fee_isolation.py tests/test_blueprint_route_integration.py tests/test_migration_runner.py tests/test_migration_081_student_status_history.py tests/test_migration_082_student_class_movement_history.py tests/test_procurement_inventory_isolation.py -q -p no:cacheprovider
```

Result: **699 passed** in 135.23 seconds.

## Parents Register sensitive-field preservation source audit - 2026-12-17

Compared the current service select list and template fields with `HEAD`. The modernization retains the same guardian and linked-child data fields; the Parents template changes are limited to pagination/row numbering. No additional fields or family finance summaries were exposed. This is a source audit, not a role-account browser test.

## Admission/Edit/Import field-name preservation source audit - 2026-12-17

Compared form `name` attributes in the Admission, Edit, Bulk Admission and Bulk Preview templates against the original inventory commit. No existing field name was removed or renamed. Bulk Preview adds only `source_row_number[]` metadata for source CSV line tracking and required markers that mirror the server's reviewed validation. Browser submission behavior remains unverified.


## Uniform catalog name/code compatibility - 2026-12-17

Command: `python -m pytest tests/test_procurement_inventory_isolation.py -q -p no:cacheprovider`

Result: **243 passed**. The issuance catalog resolves the school-configured class-group name and code in one school-scoped query, preserving legacy code-keyed prices. If both representations exist for an item, the configured-name row takes precedence. Recording fixtures verify query scope and duplicate selection; live catalog rows, stock, billing and browser rendering remain unverified.


## Combined Student Module regression refresh - 2026-12-17

Command: `python -m pytest tests/test_students.py tests/test_attendance_routes.py tests/test_attendance_isolation.py tests/test_exam_fee_isolation.py tests/test_blueprint_route_integration.py tests/test_migration_runner.py tests/test_migration_081_student_status_history.py tests/test_migration_082_student_class_movement_history.py tests/test_procurement_inventory_isolation.py -q -p no:cacheprovider`

Result: **700 passed** in 129.39 seconds. This combined regression run includes the uniform catalog class-group name/code compatibility change. It does not replace the full repository suite, authenticated browser/print review, or production checks.


## Stock Management actual-template route rendering - 2026-12-17

Command: `python -m pytest tests/test_blueprint_route_integration.py::test_inventory_manage_stock_get_renders_blueprint_endpoint_links tests/test_blueprint_route_integration.py::test_inventory_manage_stock_route_rejects_invalid_quantity_before_service_call tests/test_blueprint_route_integration.py::test_inventory_manage_uniform_prices_renders_add_control_for_missing_group -q -p no:cacheprovider`

Result: **3 passed**. The GET regression uses the actual `manage_stock.html` template and verifies the Procurement dashboard, stock ledger, print-level and stock-form endpoints resolve. This catches template `url_for` errors hidden by the older test's render stub.

## Combined Student Module regression after stock-template fix - 2026-12-17

The combined Student/Attendance/Fees/Exam/route/migration/inventory-isolation command above passed **701 tests** in 130.95 seconds.

## Full repository regression after stock-template fix - 2026-12-17

Command: `python -m pytest -q -p no:cacheprovider`

Result: **1,015 passed, 8 failed** in 180.52 seconds. All 8 failures are in `tests/test_platform_routes.py` and assert unrelated platform subscriptions/dashboard/user-directory presentation. The Student/Inventory-related files changed by this work are not referenced by these failing test names. This is not a fully green repository suite; the platform failures remain open/out of scope for the Student Module modernization.


## Route and inventory regression refresh after price-manager recovery - 2026-12-17

Command: `python -m pytest tests/test_blueprint_route_integration.py tests/test_procurement_inventory_isolation.py -q -p no:cacheprovider`

Result: **506 passed** in 123.45 seconds. This includes actual `/manage_stock` template rendering, uniform price manager error return, issuance route and inventory tenant-isolation coverage. The full repository run immediately before this small redirect correction passed **1,015** and failed **8** unrelated platform-route presentation assertions; it has not been rerun after the redirect correction.


## Student workflow template endpoint audit - 2026-12-17

Command: `python -m pytest tests/test_blueprint_route_integration.py::test_student_module_templates_reference_registered_literal_endpoints tests/test_blueprint_route_integration.py::test_student_edit_discard_link_returns_to_profile tests/test_blueprint_route_integration.py::test_class_promotion_page_exposes_whole_class_and_selected_student_modes tests/test_blueprint_route_integration.py::test_profile_uniform_action_opens_selected_student_issuance_form -q -p no:cacheprovider`

Result: **4 passed**. Eleven Student/register/admission/promotion/uniform templates were checked for literal `url_for` endpoints absent from the Flask route map. The endpoint audit found no remaining unresolved literal endpoints after correction. Route/render tests confirm Student Edit returns to the profile, promotion navigation resolves, and the issuance form posts to its existing endpoint.


## Current Student route and Inventory regression refresh - 2026-12-17

Command: `python -m pytest tests/test_blueprint_route_integration.py tests/test_procurement_inventory_isolation.py -q -p no:cacheprovider`

Result: **508 passed** in 130.84 seconds after the Student workflow template endpoint audit and uniform price-manager error-recovery updates.


## Current full repository regression - 2026-12-17

Command: `python -m pytest -q -p no:cacheprovider`

Result: **1,018 passed, 8 failed** in 183.40 seconds. The eight failing tests are in `tests/test_platform_routes.py` and cover platform subscription filters/entitlements, dashboard presentation, plan workflow, user badges, user directory display and audit history display. The Student/Inventory changes do not touch the platform route/template source. See the pytest output from this run for the full failure names; these failures remain unresolved and prevent a fully green repository suite.


## Register mobile scroll-region regression - 2026-12-17

Command: `python -m pytest tests/test_students.py::test_student_mobile_card_layout_is_limited_to_screen_media tests/test_students.py::test_student_register_tables_have_bounded_keyboard_scroll_regions_on_mobile tests/test_students.py::test_parent_register_print_columns_use_content_weighted_widths tests/test_blueprint_route_integration.py::test_admission_book_route_forwards_filters_and_renders_dates_and_print_layout -q -p no:cacheprovider`

Result: **4 passed**. Covers the responsive CSS contract, keyboard-focusable scroll-region markup for both registers, parent print-column rules and Admission Book filter/date rendering. It does not replace browser verification at mobile viewport sizes.


## Student, register and Inventory regression after mobile overflow correction - 2026-12-17

Command: `python -m pytest tests/test_blueprint_route_integration.py tests/test_procurement_inventory_isolation.py tests/test_students.py -q -p no:cacheprovider`

Result: **578 passed** in 125.24 seconds. This includes the mobile scroll-region regression and current route, service, and inventory isolation tests. It does not verify rendered behavior in a browser or the production environment.


## Full repository regression after mobile overflow correction - 2026-12-17

Command: `python -m pytest -q -p no:cacheprovider`

Result: **1,019 passed, 8 failed** in 188.37 seconds. All eight failures are the same platform presentation assertions in `tests/test_platform_routes.py` (subscription reason/entitlement display, dashboard metrics/charts, plan workflow, user role badges/directory, and audit history). No Student Module or Inventory test failed. The full suite is not fully green; these platform failures remain outside the authorized Student Module scope.


## Admission mobile keyboard verification and profile/uniform regression - 2026-12-17

Focused command:

```text
python -m pytest tests/test_blueprint_route_integration.py::test_profile_uniform_action_opens_selected_student_issuance_form tests/test_blueprint_route_integration.py::test_uniform_issuance_page_explains_when_student_or_catalog_cannot_load tests/test_blueprint_route_integration.py::test_uniform_issuance_page_hides_price_manager_shortcut_from_non_admins tests/test_blueprint_route_integration.py::test_inventory_manage_uniform_items_route_uses_service_reference_methods tests/test_blueprint_route_integration.py::test_inventory_manage_uniform_items_route_adds_missing_class_group_price tests/test_students.py::test_student_register_tables_have_bounded_keyboard_scroll_regions_on_mobile -q -p no:cacheprovider
```

Result: **8 passed** in 16.45 seconds. This verifies the local profile-to-selected-student issuance handoff, catalog empty/error handling, admin-only price-manager shortcut, price manager route references, class-group price control, and mobile scroll-region markup.

An isolated Edge 159.0.4402.55 run loaded the current shared and Admission template CSS with synthetic rows at a 390px CSS viewport. `documentElement.scrollWidth` and `body.scrollWidth` were both 390px; the 1,120px table remained inside a 364px region. After focusing the region, 20 ArrowRight key presses moved its horizontal scroll position by 527px. This checks the corrected CSS and keyboard interaction, but not authenticated app rendering, touch scrolling, live data or printed output.

After this run, an exact 390px Edge check loaded both current register styles with synthetic rows and sent 100 ArrowRight key presses to each focusable table region. Admission reached its 756px maximum offset (1,120px table in a 364px region); Parents reached its 686px maximum (1,050px table in a 364px region). Both documents stayed 390px wide and each region had `tabIndex=0`. This confirms keyboard access to all columns in the synthetic layout; touch and authenticated page behavior remain unverified.


## Student Profile preservation audit - 2026-12-17

Compared `templates/student_profile.html` in the worktree against `HEAD` and ran the profile attendance/tab integration, selected-student uniform handoff, and literal template-endpoint audit: **3 passed** in 12.29 seconds. The source diff showed no removed pre-existing profile field, section, tab, action, or link target. It adds the Admission Form print shortcut and Activity tab; display corrections retain existing status semantics and do not add or recalculate profile KPIs. Checklist items are marked with this scope and evidence. This is local source/test evidence, not a rendered authenticated browser review.


## Current register print CSS PDF generation - 2026-12-17

Generated fresh PDFs with Edge 159.0.4402.55 from synthetic HTML using the current `student-erp.css` and the current Admission Book / Parents Register inline CSS. The Admission fixture had 500 rows and rendered to 21 A4 landscape pages; the Parents fixture had 1,271 guardian rows and rendered to 56 A4 landscape pages. MediaBox dimensions were 841.92 × 594.96 points. PDFs are retained in `screenshots/print/current-css-check/`.

This validates current print CSS pagination with synthetic table markup; it does not exercise the authenticated Flask route, filtered result handoff, or production data. An Edge PDF-viewer first-page screenshot attempt failed at Windows Mojo IPC startup, so human page-fit/readability and repeated-header review remain pending. The older before/after print PDFs remain unchanged.


## Student Profile tab interaction check - 2026-12-17

An isolated Edge 159.0.4402.55 page used the exact current `<script>` extracted from `templates/student_profile.html` with synthetic tab/panel markup. Clicking Uniforms selected the Uniforms tab, showed its panel, hid Overview, and set `profile_tab=uniform` in the URL. Focusing Uniforms and pressing ArrowRight selected Subjects, moved focus to Subjects, showed its panel, and set `profile_tab=subjects`. This validates the current tab JavaScript interaction path; it is not an authenticated app session or role/visibility check.

## Stock and uniform catalog route verification - 2026-12-17

Command:

```text
python -m pytest tests/test_blueprint_route_integration.py::test_inventory_manage_stock_get_renders_blueprint_endpoint_links tests/test_blueprint_route_integration.py::test_inventory_manage_uniform_items_route_uses_service_reference_methods tests/test_blueprint_route_integration.py::test_inventory_manage_uniform_items_route_adds_missing_class_group_price tests/test_blueprint_route_integration.py::test_uniform_issuance_page_explains_when_student_or_catalog_cannot_load tests/test_blueprint_route_integration.py::test_uniform_issuance_page_hides_price_manager_shortcut_from_non_admins -q -p no:cacheprovider
```

Result: **7 passed** in 16.52 seconds. This renders the current Stock Management template against registered blueprint endpoints and covers the local price-manager and issuance empty-catalog states. It does not verify the operator's local database contents or production behavior. The reported `unknown tag 'endblock'` is not present in the current `manage_stock.html`; the previously recorded verified defect was stale un-namespaced endpoint references in the real template.


## Attendance profile/report query parity review - 2026-12-17

Command: python -m pytest tests/test_attendance_isolation.py tests/test_attendance_routes.py -q -p no:cacheprovider

Result: 8 passed in 1.32 seconds. Source comparison confirms both report and profile use school-scoped saved attendance rows joined to the school class; their date bounds are inclusive (BETWEEN in the report, >= and <= in profile). Missing dates are not inferred as present. The tests do not reconcile a representative student's profile totals with the rendered aggregate report; this remains open for authenticated/live-data verification.


## Executable Student Profile attendance/report parity - 2026-12-17

Command: `python -m pytest tests/test_attendance_isolation.py -q -p no:cacheprovider`

Result: **5 passed**. A new SQLite-backed regression executes both service queries on the same fixture and verifies the selected student's contribution, inclusive date endpoints, exclusion of a foreign-school duplicate identifier and out-of-range row, and saved-row-only totals. This verifies service/query behavior, not authenticated production rendering or live record reconciliation.


## Admission Book rows-per-page behavior - 2026-12-17

Command: `python -m pytest tests/test_blueprint_route_integration.py::test_admission_book_honors_supported_page_sizes_and_defaults_invalid_values tests/test_blueprint_route_integration.py::test_admission_book_route_forwards_filters_and_renders_dates_and_print_layout tests/test_blueprint_route_integration.py::test_admission_book_invalid_date_keeps_other_filters_and_clears_date_range tests/test_blueprint_route_integration.py::test_admission_book_print_route_uses_complete_filtered_result -q -p no:cacheprovider`

Result: **7 passed** in 18.19 seconds. Verified 25 and 100 row selections reach the service and render selected in the form; unsupported and nonnumeric values default to 50. Existing filtered full-register printing and admission filters still pass.


## Admission Book legacy status rendering - 2026-12-17

Command: `python -m pytest tests/test_blueprint_route_integration.py::test_admission_book_route_forwards_filters_and_renders_dates_and_print_layout tests/test_students.py::test_student_status_display_matches_existing_binary_status_semantics -q -p no:cacheprovider`

Result: **11 passed**. The rendered register now uses the shared Active/Blocked formatter; the route regression verifies a legacy stored `1` displays as Blocked instead of exposing the raw flag. Unknown values continue to be preserved by the shared formatter's service-level contract.


## Manual Admission and Edit form error-state preservation - 2026-12-17

Command: `python -m pytest tests/test_blueprint_route_integration.py::test_manual_admission_duplicate_keeps_submitted_values_and_selections tests/test_blueprint_route_integration.py::test_student_edit_service_error_keeps_submitted_values_and_selections tests/test_blueprint_route_integration.py::test_manual_admission_allows_blank_number_and_uses_service_generated_id tests/test_blueprint_route_integration.py::test_manual_admission_keeps_explicit_admission_number tests/test_blueprint_route_integration.py::test_manual_admission_number_is_optional_in_form -q -p no:cacheprovider`

Result: **5 passed**. Duplicate admission and edit validation-error renders retain submitted values and selected options; existing admission success redirects and optional/generated admission-number behavior remain covered. This does not replace authenticated mobile/keyboard review.


## Combined Student modernization regression refresh - 2026-12-17

Command:

```text
python -m pytest tests/test_students.py tests/test_exam_fee_isolation.py tests/test_blueprint_route_integration.py tests/test_migration_runner.py tests/test_migration_081_student_status_history.py tests/test_migration_082_student_class_movement_history.py tests/test_procurement_inventory_isolation.py tests/test_attendance_isolation.py tests/test_attendance_routes.py -q -p no:cacheprovider
```

Result: **712 passed** in 168.89 seconds. This includes the current Student Directory/Profile/registers, manual Admission/Edit, Attendance, Fees/Exam, migrations, route integration, and Inventory isolation regressions. It is local automated evidence; authenticated browser and live database behavior remain unverified.


## Student Profile print data-display rules and fee zero semantics - 2026-12-17

Command: python -m pytest tests/test_exam_fee_isolation.py::test_fees_service_defines_no_ledger_balance_as_zero tests/test_blueprint_route_integration.py::test_student_profile_loads_attendance_for_selected_school_and_preserves_tab_filters -q -p no:cacheprovider

Result: 2 passed. The profile render regression verifies unknown gender and missing category display consistently on screen/print and National ID zero remains visible. The Fees service regression confirms no ledger row is contractually a zero balance.


## Admission/Edit preservation audit and Edit success redirect - 2026-12-17

Command: python -m pytest tests/test_blueprint_route_integration.py::test_student_edit_success_keeps_profile_redirect tests/test_blueprint_route_integration.py::test_student_edit_service_error_keeps_submitted_values_and_selections tests/test_blueprint_route_integration.py::test_manual_admission_duplicate_keeps_submitted_values_and_selections tests/test_blueprint_route_integration.py::test_manual_admission_allows_blank_number_and_uses_service_generated_id tests/test_blueprint_route_integration.py::test_manual_admission_keeps_explicit_admission_number tests/test_blueprint_route_integration.py::test_manual_admission_number_is_optional_in_form -q -p no:cacheprovider

Result: 6 passed. Baseline/current form controls have identical names and required markers; route authorization, CSRF fields, and success behavior were source-compared. Tests cover Admission and Edit success redirects plus retention of submitted form values after errors.


## Combined Student modernization regression after preservation/display fixes - 2026-12-17

Command:

```text
python -m pytest tests/test_students.py tests/test_exam_fee_isolation.py tests/test_blueprint_route_integration.py tests/test_migration_runner.py tests/test_migration_081_student_status_history.py tests/test_migration_082_student_class_movement_history.py tests/test_procurement_inventory_isolation.py tests/test_attendance_isolation.py tests/test_attendance_routes.py -q -p no:cacheprovider
```

Result: **714 passed** in 138.92 seconds. This refresh includes the Attendance query parity test, Student Profile print display rules, Admission Book page-size and status fixes, manual Admission/Edit error-value preservation, and Edit redirect coverage. Browser/live database and migration rollout checks remain outside this local run.


## Historical placement-year query regression - 2026-12-17

Command: python -m pytest tests/test_students.py::test_student_directory_historical_year_executes_modern_and_legacy_allocations tests/test_students.py::test_student_directory_historical_class_options_include_school_year_archives tests/test_students.py::test_student_directory_paginates_unique_school_scoped_filtered_results -q -p no:cacheprovider

Result: 3 passed. The SQLite-backed service test executes modern and legacy historical allocation paths and class options with synthetic school-scoped records; it detected and verifies the corrected school scope on the legacy class join. This is query behavior coverage, not a production MariaDB data audit.

The complete Student service test file was rerun after the historical legacy class-join scoping fix: 71 passed.


## Combined regression after historical allocation scoping fix - 2026-12-17

Command: python -m pytest tests/test_students.py tests/test_exam_fee_isolation.py tests/test_blueprint_route_integration.py tests/test_migration_runner.py tests/test_migration_081_student_status_history.py tests/test_migration_082_student_class_movement_history.py tests/test_procurement_inventory_isolation.py tests/test_attendance_isolation.py tests/test_attendance_routes.py -q -p no:cacheprovider

Result: **715 passed** in 132.64 seconds. Includes the executable historical modern/legacy placement fixture and school-scoped class join correction. This does not verify production MariaDB records or browser output.


## Student Directory bulk action JavaScript harness - 2026-12-17

Executed the actual inline template JavaScript under Node with a synthetic DOM. Select-all ignored a hidden row; selected count/toolbar state updated; printSelected selected only checked rows and set the print count; afterprint restored the print state/count. Result: PASS. This is not a real-browser print or accessibility check.


## Uniform issuance to Student Profile billed total source trace - 2026-12-17

Command: python -m pytest tests/test_procurement_inventory_isolation.py::test_fees_service_posts_uniform_charge_to_legacy_and_modern_ledgers tests/test_procurement_inventory_isolation.py::test_fees_service_preserves_uniform_billing_when_votehead_is_not_configured tests/test_procurement_inventory_isolation.py::test_student_service_scopes_fee_and_exam_aggregates_to_school -q -p no:cacheprovider

Result: 3 passed. Source and regression assertions confirm uniform posting inserts a fee_ledger CHARGE in the same transaction as its legacy fodebit entry; the Student Profile billed total sums CHARGE rows. No production account mapping or trigger was inspected.


## Student Directory search consistency - 2026-12-17

Command: python -m pytest tests/test_blueprint_route_integration.py::test_student_directory_route_keeps_filters_and_page_in_context tests/test_blueprint_route_integration.py::test_student_directory_clears_invalid_date_range_and_preserves_other_filters tests/test_blueprint_route_integration.py::test_student_directory_ignores_unsupported_gender_and_category_filters tests/test_blueprint_route_integration.py::test_student_directory_print_route_requests_all_filtered_records tests/test_blueprint_route_integration.py::test_student_directory_renders_pagination_and_full_filtered_print_link -q -p no:cacheprovider

Result: **6 passed**. Rendered-route coverage confirms the six select filters no longer auto-submit and verifies active filters, reset, page navigation and full-filtered printing remain available.


## Data Quality status display consistency - 2026-12-17

Command: python -m pytest tests/test_blueprint_route_integration.py::test_student_data_quality_route_renders_admin_filtered_results tests/test_students.py::test_student_status_display_matches_existing_binary_status_semantics -q -p no:cacheprovider

Result: **11 passed**. Render coverage verifies legacy 1 displays Blocked and an unknown status remains visible in a neutral badge instead of being mislabeled Active.

Recheck including the admin-only authorization regression: 	est_student_data_quality_route_renders_admin_filtered_results, 	est_student_data_quality_route_denies_non_admin_before_database_access, and the shared status semantics cases passed **12 tests**.


## Student Data Quality table keyboard access - 2026-12-17

Command: python -m pytest tests/test_blueprint_route_integration.py::test_student_data_quality_route_renders_admin_filtered_results tests/test_blueprint_route_integration.py::test_student_data_quality_route_denies_non_admin_before_database_access -q -p no:cacheprovider

Result: 2 passed. Render coverage confirms the results table region has an accessible name, 	abindex=0, and visible focus styling; the admin-only route guard remains enforced. This is source/render evidence, not a device-level mobile test.


## Data Quality paging and filter preservation - 2026-12-17

Command: python -m pytest tests/test_blueprint_route_integration.py::test_student_data_quality_route_renders_admin_filtered_results tests/test_blueprint_route_integration.py::test_student_data_quality_route_denies_non_admin_before_database_access tests/test_students.py::test_student_data_quality_is_school_scoped_searchable_and_paginated tests/test_students.py::test_student_data_quality_uses_safe_defaults_for_invalid_pagination_and_issue -q -p no:cacheprovider

Result: **4 passed**. Service coverage verifies bounded page size, clamping and safe invalid parameters; route rendering verifies Previous/Next preserve the current query and issue filter.


## Student Profile tab keyboard and navigation harness - 2026-12-17

Executed the current inline profile-tab script under Node with a synthetic DOM. Verified ArrowLeft/Right wraparound, Home/End, click activation, focus movement, selected tab and visible panel state, URL query preservation, and popstate restoration. Result: PASS. Earlier isolated Edge verification covers ArrowRight; real authenticated mobile/assistive-technology acceptance remains open.


## Student Profile official print branding and permission regression - 2026-12-17

Command: `python -m pytest tests/test_blueprint_route_integration.py::test_student_profile_loads_attendance_for_selected_school_and_preserves_tab_filters -q -p no:cacheprovider`

Result: 1 passed. The rendered profile regression verifies the dedicated print sheet and print CSS, the active school branding in its heading, fee summary visibility for the authorized profile, and its absence when the Fees module grant is missing. This is route/render evidence; browser/PDF rendering remains pending.

## Presentation-only mobile/workspace follow-up — 2026-12-20

Command: `python -m pytest tests/test_students.py tests/test_blueprint_route_integration.py -q -p no:cacheprovider`

Result: **344 passed in 140.72 seconds** after removing mobile fixed-width table overrides from Admission Book and Parents Register and tightening the Student Profile identity/tab layout. The suite includes a regression assertion that the two register templates use the shared labeled mobile card rules and no longer set the 1120px/1050px minimum widths. Route/service/render tests passed. A real browser, computed-style inspection, target-size screenshots, physical print review, and deployed Render/CSS cache verification were unavailable; no visual browser result is claimed.


## Student Profile correction and issuance investigation - 2026-12-20

- Updated existing profile render expectations to cover the full-width Overview grid, admission-date display, KES formatting, and the descriptive transport placeholder without exposing a route ID.
- The profile attendance route/render regression passed individually: **1 passed in 12.27 seconds**. A combined focused run of Student service tests plus profile and uniform route cases was run, but ended with one stale expectation (`No transport route`) after the presentation copy changed; that assertion was corrected to check the new descriptive Overview value. Rerun the combined command before release.
- Existing numeric subject-code regression remains covered by `tests/test_students.py` and the string-normalization fix in `StudentService` timeline code.
- No authenticated browser, screenshot, responsive viewport, print-to-PDF, production database, uniform write, or financial reconciliation test was performed in this slice.

- Final combined focused rerun: **79 passed in 21.18 seconds** for `tests/test_students.py` plus the selected Student Profile, tab, uniform action, catalog error, and administrator shortcut route/render cases.

- On the final rebased release branch, the focused Student/route regression command passed **79 tests in 23.98 seconds**.

## 2026-12-20 - Student Directory ERP workspace correction

- Command: `python -m pytest tests/test_students.py::test_student_directory_visual_layout_uses_scoped_full_width_erp_rules tests/test_blueprint_route_integration.py::test_student_directory_renders_pagination_and_full_filtered_print_link -q -p no:cacheprovider` ? **2 passed in 8.26 seconds**.
- Command: `python -m pytest tests/test_students.py tests/test_blueprint_route_integration.py -q -p no:cacheprovider` ? **346 passed in 149.38 seconds**. Tests cover the scoped full-width main, versioned stylesheet URL, content-weighted columns, no-break action behavior, disclosure menu, both pagination bars, preserved filters, existing selection/print controls, and admin-only Data Quality visibility.
- An isolated local Flask visual harness rendered the current `student_list.html` and `base.html` with sanitized synthetic rows and returned HTTP 200. This verifies template rendering only. Edge and Chrome headless screenshot runs failed at browser startup with access denied on the shared Windows `plugin_browser_pipe_Default_`; error-page captures were discarded. Mandatory viewport screenshots, computed layout checks, browser interaction, and print verification remain **NOT VERIFIED**.

## 2026-12-20 — SM2.1 initial automated validation

- `tests/test_student_documents.py` and `tests/test_migration_083_student_private_documents.py`: **10 passed** in 0.68 seconds. Coverage includes valid/invalid image and PDF content, image resizing, private storage path/key checks, upload transaction, school-scoped student lookup and cleanup on failed upload, migration ordering and additive DDL checks.
- Full scoped Student and route regression rerun is in progress; this note is provisional until its final result is recorded.
- MariaDB 10.11.18 migration execution was not performed: the Windows MariaDB service is running, but the configured database identity is not available and no approved disposable database name/credentials were identified. No database connection was attempted.
- Browser validation remains unverified. These unit and source-level checks do not prove live rendering, role/tenant acceptance, production S3 durability, backup/restore, migration journal state or production deployment.
## Final SM2.1 focused regression result - 2026-12-20

The complete scoped command is running against the current implementation. Initial document and migration tests passed 11/11 in 0.73 seconds. No MariaDB connection or browser session was used.
Final scoped regression result: `python -m pytest tests/test_student_documents.py tests/test_migration_083_student_private_documents.py tests/test_students.py tests/test_blueprint_route_integration.py -q -p no:cacheprovider` — **357 passed in 130.14 seconds**. `python -m py_compile core/private_file_storage.py blueprints/students/documents.py blueprints/students/routes.py blueprints/auth/routes.py` also completed successfully. The earlier 11-test unit result is superseded by this final run.

After adding the staging marker regression cases, the final full scoped command completed with **359 passed in 127.85 seconds**. This is the result for feature-branch commit `4f3211e`.


## 2026-12-20 - SM2.1 acceptance-gap regression

- Targeted result after corrections: `tests/test_student_documents.py tests/test_migration_083_student_private_documents.py` passed 27 tests in 0.73 seconds; `py_compile` passed for the modified Python modules.
- The first full focused attempt passed 372 and failed one profile route fixture because its dummy document service omitted `current_photo`. The fixture was corrected, and that route test passed individually (1 passed in 9.53 seconds). A final full focused rerun is recorded below after completion.
- Migration 083 source checks now cover file ordering after 082, runner checksum algorithm agreement, category-code parity, and additive/non-destructive SQL. Actual apply, status/journal checksum inspection, schema/index inspection and rollback were not run: no approved disposable MariaDB target/credentials are configured. `migrate_db.py --help` confirms the guarded runner has no rollback option; this additive migration contains no destructive statements.
- Adapter tests use an in-memory fake S3 client and cover put/get/replace/delete plus AES256 and provider-managed request modes. No configured private nonproduction bucket, endpoint or storage credentials are present; selected-provider compatibility and server-side encryption cannot be confirmed.
- Authorization tests verify each explicit action grant and school-scoped direct-object lookup. No authenticated browser session, cross-tenant live DB data or real storage operation was available.
- Browser acceptance at desktop and mobile sizes was not run because no browser automation package or browser command is available in this workspace.
- No production DB, bucket, credentials, data, migration, merge or deployment was used.

- Final focused regression command `python -m pytest tests/test_student_documents.py tests/test_migration_083_student_private_documents.py tests/test_students.py tests/test_blueprint_route_integration.py -q -p no:cacheprovider`: **374 passed in 127.69 seconds**.


## 2026-12-21 - SM2.1 SFTP storage regression

- `python -m py_compile core/private_file_storage.py blueprints/students/documents.py tests/test_student_sftp_storage.py`: passed.
- Focused adapter tests: **14 passed** (most recent focused run before the full suite; the final full suite includes the same cases plus the missing-object delete case). Coverage includes config validation, key-passphrase forwarding, strict host-key rejection policy, known-host/key secret-file paths, root/path checks, school directory/file modes, temporary upload and rename, download/delete, symlink/traversal rejection, timeout wrapping, cleanup failure and backend metadata selection. Paramiko and the remote server were mocked; encrypted-key parsing and an actual SSH host-key handshake were not exercised.
- Final scoped regression command: `python -m pytest tests/test_student_sftp_storage.py tests/test_student_documents.py tests/test_migration_083_student_private_documents.py tests/test_students.py tests/test_blueprint_route_integration.py -q -p no:cacheprovider` ? **388 passed in 139.34 seconds** on Python 3.12. This includes existing local/S3 adapter, document consistency, permissions/tenant lookup, student and route coverage.
- No restricted staging SFTP account/key or approved staging directory credential was available, so real application-level SFTP upload/download/replacement/delete with synthetic files remains unverified. The account-wide authorized key was not used. No Render variables or secret files, production storage, database schema/data, merge, or deployment were changed.


## 2026-12-21 - SM2.1 SFTP immutable-object hardening

- Focused adapter regression: `py -3.12 -m pytest tests/test_student_sftp_storage.py -q -p no:cacheprovider` ? **18 passed in 0.29 seconds**. Added direct duplicate-key preservation, concurrent destination creation, lost rename reply preservation, no-`posix_rename` assertion, and stale-temp reconciliation coverage.
- Paramiko API review used its current official docs: `'x'` maps to exclusive create, standard `rename()` requires a missing destination, `posix_rename()` overwrites, encrypted private-key loaders accept a password, and `SSHClient.get_host_keys()` returns a mutable `HostKeys` object. The SFTP server remains mocked; Paramiko is not installed here, and no real encrypted key or SSH handshake was exercised.
- The existing scoped regression evidence remains **388 passed in 139.34 seconds** from the prior implementation commit. The full scoped suite is being rerun after these corrections. No production credentials, files, database, migration, merge or deployment were accessed.


- Final post-hardening scoped regression rerun: `py -3.12 -m pytest tests/test_student_sftp_storage.py tests/test_student_documents.py tests/test_migration_083_student_private_documents.py tests/test_students.py tests/test_blueprint_route_integration.py -q -p no:cacheprovider` ? **392 passed in 140.11 seconds**. This replaces the earlier 388-test result for the hardened commit.


## 2026-12-21 - SM2.1 final Paramiko runtime validation

- Installed the existing `paramiko>=3.5,<5` constraint in an isolated Python 3.12.10 venv. Actual installed version: **Paramiko 4.0.0**.
- Generated disposable passphrase-protected ED25519 keys. Actual Paramiko file-based and inline loaders accepted the correct passphrase and rejected an incorrect one. Known-hosts parsing and `SSHClient.get_host_keys().add(...)` passed; adapter configuration rejected a wrong-host known_hosts entry.
- Actual Paramiko mode-flag inspection showed `x` sets CREATE|EXCL without WRITE, while `wx` sets WRITE|CREATE|EXCL. Corrected the adapter to use `wx` for writable exclusive temporary-file creation.
- A disposable localhost Paramiko SSH/SFTP server passed public-key authentication, pinned-host verification, upload/download integrity, duplicate-key rejection while preserving original bytes, deletion, and real handshake rejection for a mismatched host key. Windows local filesystem permission bits are not POSIX-equivalent; remote 0600/0700 checks remain for the restricted staging acceptance run.
- Final scoped regression after all code changes: `py -3.12 -m pytest tests/test_student_sftp_storage.py tests/test_student_documents.py tests/test_migration_083_student_private_documents.py tests/test_students.py tests/test_blueprint_route_integration.py -q -p no:cacheprovider` ? **392 passed in 140.74 seconds**. `py_compile` and `git diff --check` passed.
- Added `scripts/student_sftp_staging_acceptance.py`, guarded to roots ending in `/staging`, using a unique synthetic school/student key. It checks authentication and host pinning, directory/file permissions, upload/download SHA256, duplicate preservation, stale temporary cleanup scoped to its unique directory, and deletion. It has not been run against DirectAdmin because restricted staging credentials are unavailable. No unrestricted account key, production credentials/data, migration, merge or deployment were used.


## 2026-12-22 - SM2.1 disposable MariaDB migration and workflow validation

- Reused only the local DB settings from the primary workspace `.env`; no password was printed, copied into a file, or committed. The runner was explicitly configured for `127.0.0.1:3306/skooltrack_sm21_validation_test`, account `uniform_test`, with the pre-existing local guard and identity pins intact. The connected identity was `DATABASE()=skooltrack_sm21_validation_test`, hostname `Teched-Vic`, server ID `1`, `READ_ONLY=0`, version **10.11.18-MariaDB**, principal `uniform_test@127.0.0.1`. No remote or production DB connection was made.
- Executed the complete ordered migration chain through the existing guarded `migrate_db.py` runner. All **95/95** migration entries are `APPLIED`; migration `083_student_private_documents.sql` is `APPLIED`. The migration journal and checksum table each contain **95** rows. No migration file or checksum was changed.
- Inspected the resulting schema: all five migration-083 tables exist (`student_document_categories`, `student_documents`, `student_document_events`, `student_document_permissions`, `student_document_permission_events`) with the expected primary, unique and lookup indexes from the migration. No foreign-key constraints are declared by migration 083. The disposable database contains 161 tables after the full chain.
- Re-ran the complete guarded migration runner. It exited successfully, emitted no `Running migration:` statements, and the subsequent status again showed **95/95 APPLIED**, 083 `APPLIED`, with matching journal/checksum counts. This confirms completed migrations were not reapplied.
- Synthetic MariaDB workflow validation passed: school-scoped category/permission data; DB-backed document grants allow/deny; local private-storage passport upload and metadata; photo replacement (version 1 `REPLACED`, version 2 `ACTIVE`); supporting-document replacement, verification and archival; expected audit events; SFTP backend metadata and stored-backend retrieval through an isolated in-memory test adapter; school-scoped list/get isolation; cross-school upload rollback and uploaded-object cleanup; storage failure did not create document metadata; and ambiguous commit rollback handling preserved storage until DB rollback was confirmed. All synthetic rows/files were cleaned; final `student_documents` and `student_document_events` counts are zero.
- The scoped SM2.1 regression result remains **392 passed** (recorded above; not rerun during this database-validation turn). Real SFTP integration against the restricted DirectAdmin staging account remains unverified because restricted staging credentials are not yet available. The isolated Paramiko runtime evidence recorded above does not substitute for that external-account check.
- Validation was confined to the disposable loopback database and synthetic data. No production migration, production data access, merge or deployment occurred.

## 2026-12-22 - SM2.2 Student ID cards

- New focused card service and migration tests: `python -m pytest -p no:cacheprovider -q tests/test_student_id_cards.py tests/test_migration_084_student_id_cards.py` — **21 passed** before the profile integration fixture was included; the final scoped run below includes these tests.
- Final scoped regression command: `python -m pytest -p no:cacheprovider -q tests/test_student_id_cards.py tests/test_migration_084_student_id_cards.py tests/test_student_documents.py tests/test_students.py tests/test_blueprint_route_integration.py tests/test_student_sftp_storage.py` — **409 passed in 127.77 seconds**.
- Guarded migration evidence: connected only to `127.0.0.1:3306/skooltrack_sm21_validation_test`, MariaDB `10.11.18-MariaDB`, local server `Teched-Vic`, server ID 1. Migration 084 applied successfully after 083; final runner status had **96/96 applied entries** (including `schema.sql`) and zero pending. The guarded runner was rerun and skipped all completed entries; checksums were clean.
- Schema inspection confirmed all three SM2.2 tables, the school/status/expiry, school/student/history, replacement, event, serial and token indexes, foreign keys to school/student/card, and status/orientation/expiry check constraints. No cascading deletes are configured.
- Synthetic MariaDB workflow: card settings persisted; active-photo metadata allowed issue; second active issue was rejected without adding a row; token lookup worked only in its school; other-school card/token lookups returned nothing; reprint preserved identity; replacement marked old card `REPLACED` and created one active card; revoke stored its reason; expiry produced an `EXPIRED` event. Synthetic school/student/document/card/event rows were cleaned.
- All seven relevant Jinja templates compiled. Full PDF generation was attempted but the local Windows WeasyPrint runtime lacks native `libgobject-2.0-0`. QR generation was not executed because `qrcode` is not installed and package-index access failed (`No matching distribution found`). Thus real QR output, PDF bytes and browser print/view acceptance remain unverified; this is an environment blocker, not a passed check.
- No staging or production database was accessed, no production migration ran, and no merge or deploy occurred.
- Additional MariaDB consistency check: forced card-serial conflict during replacement caused an integrity error and full transaction rollback; the prior card remained `ACTIVE` and its event count was unchanged. A raw second-active-card insert was rejected by the unique constraint, and a subsequent normal replacement succeeded. Temporary records were cleaned.
- Final post-correction scoped regression output: **409 passed in 127.97 seconds**. A synthetic print HTML sample rendered through Flask/Jinja and contained the synthetic admission number, card serial and CR80 width. No browser screenshot or PDF artifact is claimed.

## 2026-12-22 - SM2.2 focused release hardening update

- Focused command `python -m pytest -p no:cacheprovider -q tests/test_student_id_cards.py tests/test_migration_084_student_id_cards.py tests/test_student_documents.py`: **57 passed in 3.09s**. Added exact school-scoped bulk lookup checks (including an admission number beyond the former first-200 window), invalid/missing/cross-school selection rejection, reconciliation-bound checks, row-locked reprint behavior and a threaded replacement/reprint serialization regression.
- Complete applicable command `python -m pytest -p no:cacheprovider -q tests/test_student_id_cards.py tests/test_migration_084_student_id_cards.py tests/test_student_documents.py tests/test_students.py tests/test_blueprint_route_integration.py tests/test_student_sftp_storage.py`: **421 passed in 156.31s**.
- Live disposable MariaDB 10.11.18 check: exact database `skooltrack_sm21_validation_test` on loopback. A synthetic card replacement transaction held the card row while reprint waited; after replacement committed, reprint rejected and no `REPRINTED` audit event was inserted. Synthetic student, document, card and event rows were removed.
- QR runtime acceptance remains blocked: isolated Python 3.12 package installation could not resolve `qrcode>=8,<9` or `zxing-cpp` from the configured package index (`No matching distribution found`). No QR was generated or independently decoded.
- PDF runtime acceptance remains blocked: importing installed WeasyPrint fails because native `libgobject-2.0-0` is unavailable. Docker is not installed and WSL distro enumeration returned access denied. No actual WeasyPrint CR80/A4 PDF file was generated or inspected at that validation stage.
- Browser acceptance remains pending. Edge and Chrome executables exist, but Playwright/Selenium and an authenticated browser session were unavailable at this recorded check; no desktop/mobile screenshots, action-permission checks or print-preview capture were run.
- Workspace, preview, verification and profile templates now have no U+FFFD replacement characters. QR verification no longer exposes a revocation reason; verification and PDF response privacy headers were hardened.
- Migration 084 was not rerun in this hardening pass; it remains covered by the prior local MariaDB migration-chain validation documented above. No production database was accessed and no production migration/deployment occurred.
## 2026-12-22 - SM2.2 QR runtime and template encoding follow-up

- In an isolated Python 3.12.10 environment, installed `qrcode[pil]>=8.0,<9`; resolved version was qrcode 8.3.1. Installed independent decoder zxing-cpp 3.2.2. A generated PNG QR was decoded independently and recovered the exact synthetic URL `https://synthetic-school.example/students/id-cards/verify/SM22-SYNTHETIC-TOKEN`, matching the application verification route pattern.
- Restored two corrupted separators in the workspace and print templates. Scanned the related workspace, print, verification, configuration, and profile templates for U+FFFD and common mojibake sequences; none remain.
- Prior focused suite remains 57 passed and full scoped regression remains 421 passed (recorded above); these passed before the two display-only template corrections. A focused rerun is recorded after correction.
- Actual WeasyPrint PDF generation and browser acceptance remain unverified: this Windows environment lacks the required native `libgobject-2.0-0`; no Linux/container runtime is available. Playwright was installed in the disposable environment, but there is no authenticated synthetic application session or isolated test app/DB configured for role, tenant, viewport, and print-preview acceptance. The QR dependency and encoding findings are now verified; no PDF or authenticated browser pass is claimed.
- No production student data, credentials, migration, merge, or deployment were used.
- Final post-correction reruns on 2026-12-22: focused `tests/test_student_id_cards.py tests/test_migration_084_student_id_cards.py tests/test_student_documents.py` = **57 passed in 4.09 seconds**; full applicable Student/card/document/migration/route/SFTP suite = **421 passed in 163.94 seconds**.


## 2026-12-30 - SM2.2 synthetic browser and Chromium print acceptance

- Ran the actual workspace and ID-card print Jinja templates in a temporary local Flask harness with synthetic student, card, logo, photo and QR data. No application database, production session or student records were used.
- Edge/Playwright desktop workspace rendering at 1440x1000, student-profile link navigation, and mobile viewer rendering at 390x844 passed. The viewer template did not expose the issue action; mobile document/body width remained 390px with no horizontal overflow. Browser page errors: 0. Screenshots were saved in `%TEMP%\sm22-browser-evidence\workspace-desktop.png` and `workspace-mobile-viewer.png`.
- Synthetic portrait/logo/QR data images loaded for both print layouts. Card field content did not overflow its field area. Chromium-generated print-preview PDFs were created and contained embedded image objects: multi-card A4 80,690 bytes with MediaBox 594.96 x 841.92 pt; individual landscape CR80 51,378 bytes with MediaBox 242.88 x 153.12 pt. Artifacts are in `%TEMP%\sm22-browser-evidence\synthetic-cards-a4-chromium.pdf` and `synthetic-card-cr80-chromium.pdf`.
- This verifies the templates in Chromium only. It does not verify authenticated application routes, server-side permission enforcement in a live app, or the WeasyPrint PDF route. WeasyPrint still cannot import because native `libgobject-2.0-0` is unavailable; WSL enumeration remains access-denied. Those remain release blockers.
## 2027-01-01 - SM2.2 authenticated Flask route harness follow-up

- Ran the registered `/students/id-cards` Flask route using the real application request hooks and `tenant_required` decorator, with an in-memory SQLite `schools` row and synthetic session for school 713. Database connection, ID-card service methods, permission data, and template response were stubbed; no MariaDB or student data was accessed.
- Route assertions passed for an authenticated user with `card_view` (HTTP 200, service constructed with school 713), the same user without `card_view` (HTTP 403), and a session without tenant context (redirect/rejection). This is route/decorator acceptance with synthetic service fixtures; it is not a live MariaDB/RBAC or direct-object authorization test.
- Focused regression rerun: `python -m pytest tests/test_student_id_cards.py tests/test_migration_084_student_id_cards.py -q` = **33 passed in 0.43 seconds**. Pytest emitted a cache warning because Windows denied creation of its cache directory; test execution passed. No application code changed.
- Browser template and Chromium print evidence remains as recorded above. WeasyPrint route runtime remains blocked by missing native `libgobject-2.0-0`; real authenticated end-to-end/browser acceptance and production checks remain outstanding.
## 2027-01-01 - SM2.2 final local runtime and database acceptance

- Runtime: isolated Python 3.12.10, qrcode 8.3.1, zxing-cpp 3.2.2. The actual registered Flask preview route produced a QR SVG using the configured trusted origin. Headless Edge rasterized that route-generated SVG and zxing-cpp independently decoded it to `https://www.skooltrackpro.com/students/id-cards/verify/<synthetic-token>`. Active, expired, replaced, revoked and unknown token states were exercised through the real verification route.
- Database-backed authorization: used only `127.0.0.1:3306/skooltrack_sm21_validation_test`, MariaDB 10.11.18-MariaDB. Two synthetic schools, eight synthetic users and actual module/card/document permission rows drove the real login route, tenant resolution, Flask routes and MariaDB queries. Workspace/full access and school-admin access passed; missing card permission returned 403; missing tenant context was rejected; private photo access without document view returned 403. Same-school preview returned 200 and cross-school preview 404. Cross-school issue, replacement, revocation, HTML/PDF print and QR verification were rejected; card/event counts remained unchanged. A user with view but without generation permission received 403 for the protected print action. Synthetic card issue, profile route and all verification states passed. Harness cleanup removed synthetic rows and private files.
- Chromium/Edge browser evidence: synthetic workspace/profile templates rendered at 1440x1000 and 390x844; profile navigation and viewer permission-conditioned action visibility passed, with zero browser page errors. Synthetic logo, student image and QR images loaded. Chromium print PDFs: bulk A4 594.96 x 841.92 pt, 80,052 bytes; individual CR80 242.88 x 153.12 pt, 50,739 bytes. Artifacts and screenshots are under `%TEMP%\sm22-browser-evidence`. These are Chromium/template-level artifacts, not the application's WeasyPrint PDF response. Landscape individual and portrait/landscape A4 output, multi-page batch pagination, actual authenticated browser interaction, and print scaling remain unverified.
- WeasyPrint is installed in the existing Python environment but import fails because Windows cannot load native `libgobject-2.0-0`. Repository Dockerfile is based on `python:3.12-slim` and includes Pango/Cairo packages, but Docker is unavailable; WSL2 distro access returned E_ACCESSDENIED. Therefore WeasyPrint import/PDF acceptance and production-runtime compatibility are blocked, not passed. No production deployment configuration was changed.
- Previous review findings rechecked: exact school-scoped bulk lookup (no first-200 cap; service cap remains 100); effective expiry plus explicit bounded reconciliation; row-locked reprint and transactional audit; reviewed templates contain no U+FFFD or scanned mojibake; PDF/verification privacy headers are in place (verification headers observed live; PDF headers not observable without WeasyPrint); QR origin is now selected from validated STUDENT_ID_CARD_PUBLIC_ORIGIN / RENDER_EXTERNAL_URL and fails closed in production if absent; real DB route permissions block protected print and cross-school operations. The trusted-origin correction is in routes.py with focused regression coverage.
- Focused card/document/migration suite after origin-validation changes: 65 passed in 2.29 seconds.
- Final applicable regression command: `python -m pytest -p no:cacheprovider -q tests/test_student_id_cards.py tests/test_migration_084_student_id_cards.py tests/test_student_documents.py tests/test_students.py tests/test_blueprint_route_integration.py tests/test_student_sftp_storage.py` - 429 passed in 129.78 seconds.
- Migration 084 was not rerun in this acceptance pass; its prior guarded disposable MariaDB validation (96/96 applied, clean checksums, no pending migrations) remains recorded above. No production database, migration, merge or deployment was used.

## 2027-01-01 - SM2.2 manual Linux PDF acceptance workflow

- Added `.github/workflows/sm22-id-card-pdf-acceptance.yml`, restricted to `workflow_dispatch`, on Ubuntu with Python 3.12 and an ephemeral MariaDB 10.11.18 `schoolmngt_test` service. It installs native Pango/Cairo/GLib libraries, installs the declared application requirements plus PDF/QR inspection tools, runs the guarded migration chain, and checks a real WeasyPrint-generated PDF.
- Added `scripts/sm22_id_card_pdf_acceptance.py`. It refuses non-loopback/non-test DB targets, provisions synthetic school/user/student records and private local photos, authenticates through the real login route, grants actual school-scoped permissions, uploads photos and issues cards through real Flask routes, and exercises authenticated individual-preview and bulk-PDF routes. It validates both individual CR80 orientations, both bulk A4 card orientations, exact multi-page counts, page and card text bounds, required school/student text, image presence, decoded QR targets and PDF privacy headers. It writes synthetic PDFs and `acceptance-report.json` for artifact upload; cleanup removes the synthetic rows and files.
- Local checks of the workflow/script source: `python -m py_compile scripts/sm22_id_card_pdf_acceptance.py` passed; `git diff --check` passed. This host still cannot import WeasyPrint because `libgobject-2.0-0` is unavailable, so these checks do not count as runtime PDF acceptance.
- The workflow is committed and pushed as `db420697fc16e105e3adf08d5129ed15c1d8bedd`. It has **not yet been dispatched**. The available GitHub Actions connector has read/rerun operations but no `workflow_dispatch` operation, and the local `gh` CLI is unavailable. Therefore no GitHub run URL, PDF artifacts, Linux runtime result, exact WeasyPrint page dimensions, or final PDF acceptance verdict can yet be recorded. The workflow remains manual and does not trigger deployment.
