# Test Results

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

Limitations: migration 082 has not been applied persistently to a shared or production database. Production concurrency/locking behavior and authenticated profile rendering against the new table remain unverified. Existing historical class moves cannot be recovered; no backfill is attempted. Individual promotion/repetition/correction workflows remain unverified.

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
