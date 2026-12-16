# Page Preservation Checklist

Complete one copy per page and per implementation PR. A check means the item was verified after the change, not merely planned.

## Student Directory

Before inventory: title; search; current/historical placement-year, class/stream, status, gender, Day/Boarding/Transport category, route, and admission-date filters; reset behavior; row selection; bulk toolbar/actions; admission link; import link; admission register; parents register; print; profile links; current table columns.

- [ ] All before items remain available after the change.
- [ ] Search and all filters preserve query parameter behavior in pagination and full filtered print.
- [ ] Historical placement-year results and archived class choices are checked with representative modern and legacy allocation data.
- [ ] Keyword search finds admission number, student name, guardian name/phone and effective class, consistently with the Admission Book.
- [ ] Bulk selection/actions work.
- [ ] Print remains available and output is checked.
- [ ] Empty/no-results states are readable.
- [ ] Desktop/mobile and keyboard checks complete.
- [x] Existing route declarations and decorators remain unchanged in the worktree-versus-`HEAD` source audit; browser authorization checks remain open.

## Admission Register

Before inventory: search/reset, print, admission number, learner name, gender, class/stream, category, guardian name/primary phone, status, student links, empty state. Follow-up authorization adds the dedicated complete record query, admission date, class/status/date filters, and all-record output without changing the schema.

- [ ] All before items remain available.
- [x] Admission dates use DD MMM YYYY; meaningful times and offsets are retained, and missing values show Not recorded (service/route rendering regression checks).
- [x] Search covers admission number, learner, guardian/primary phone, and class (school-scoped query assertion).
- [x] Class, status, and date range filters are passed to the service and remain selected in the form (route/service regression checks).
- [x] Unfiltered register query has no outer row limit (service query regression check).
- [x] Print-only heading includes a deterministic generated timestamp (route/render regression check).
- [x] Modern current allocations across years resolve to the latest calendar-year placement so one student is not duplicated in the register (query regression check).
- [x] Rendered template defines an A4 landscape table with repeated headers and a filter summary; print columns use one consistent colgroup (route/render regression check).
- [ ] Printed pagination, actual column fit, and page breaks are checked with a full register and with filtered results.
- [ ] Mobile view exposes all columns/values.
- [x] Existing route declarations and decorators remain unchanged in the worktree-versus-`HEAD` source audit; browser authorization checks remain open.

## Parents & Guardians Register

Before inventory: keyword/date filters, reset, print, all guardian fields, linked children and student links.

- [ ] All before items remain available.
- [ ] Filters and reset work.
- [ ] All information accessible on mobile.
- [ ] Sensitive data visibility has not expanded.
- [ ] Print layout checked.
- [x] Existing route declarations and decorators remain unchanged in the worktree-versus-`HEAD` source audit; browser authorization checks remain open.

## Student Profile

Before inventory: student identity/status; class and academic history; guardian; siblings; fee summary, term breakdown, payments and statement link; uniform history; subjects; exam summaries; edit; print; status action.

Additional integrated section: Attendance shows saved records from the existing Attendance module, status totals, inclusive optional date range, recent history and a link to Attendance. Access is restricted to the same admin flag as the existing Attendance report.

Additional integrated section: Activity combines dated records already loaded for the profile. It is capped, newest-first, read-only and does not issue additional database queries. Attendance and status-reason/history events follow their existing admin visibility. Exam results without a source event date are not assigned a fabricated timeline date.

- [ ] Every existing field, section, tab, and action remains available.
- [ ] No KPI or status was invented or recalculated.
- [ ] Existing links open the same endpoints.
- [ ] The admin-only Data Quality link opens a read-only paginated exception list; non-admins cannot access its route.
- [x] Data-quality checks match required markers in admission/edit forms; optional fields are not reported as required. Service tests cover the required category issue/filter and absence of checks for optional DOB, birth certificate, email, and guardian name.
- [x] Duplicate candidates are review-only same-school matches on non-placeholder birth-certificate numbers; group size is visible and no record is merged or edited by the report (service and route-render tests).
- [ ] Exceptions link to existing profile/edit routes; viewing or filtering does not modify records.
- [ ] The top-level Fee Statement action opens the existing student statement route.
- [x] Fee balances, payments, fee tab/action, activity entries and print summary are omitted, without querying Fees data, when the existing Fees module grant is absent; the statement alias checks that grant (route/render regression).
- [x] Uniform history, tab and issuance action are omitted, without querying inventory history, when the existing Inventory Uniform module grant is absent (route/render regression).
- [x] Edit Profile is shown only to the existing admin role required by the edit route; student read access remains available to other authorized viewers (route/render regression).
- [x] The Uniforms tab opens the existing issuance form for the selected student; the form resolves that student's class-group items, available stock, and current term context (route/render integration coverage).
- [x] Issuance validates the selected item prices against the student's same-school class-group catalog, calculates line totals server-side, and defers stock commits until the receipt transaction completes (service tests).
- [x] The existing JSON issuance endpoint keeps its URL/payload and validates the page's CSRF token (request integration test).
- [x] Uniforms lacking a same-school stock record are identified and their quantity controls disabled; zero-stock items are not issuable. The server revalidates stock and reports the specific item/setup issue.
- [x] The issuance form reads class-group prices and same-school stock in one query and submits the catalog item name directly from a data attribute; selected-student form and request payload are covered by route/render regression tests.
- [ ] Browser-check the live issuance form after the local issuance changes are deployed; confirm stock-positive rows can be selected and their configured price is billed.
- [ ] Activity contains only dated records from existing profile data, preserves source links, and applies admin-only visibility to attendance/status history.
- [ ] Confirm a uniform issue posts exactly one matching fee-ledger debit and accounts entry, including any deployed database-side integration.
- [ ] The existing Active/Blocked action remains admin-only, requires a reason, and records its transition without changing the status vocabulary.
- [ ] Status history is visible only to admins and is queried within the current school.
- [ ] Attendance counts and rows match the Attendance report for the same student and inclusive date range; unrecorded dates are not counted as present.
- [ ] Non-admin profile access does not expose the Attendance panel or trigger its data query.
- [ ] Confirm Fees and Inventory Uniform profile visibility using representative authenticated school roles in a safe browser environment.
- [ ] Missing values follow `DATA_DISPLAY_RULES.md`.
- [x] Existing Student and Inventory route declarations and authorization decorators remain unchanged in the source audit; the JSON issuance endpoint's CSRF exemption was removed as a security correction. Runtime role visibility still needs browser verification.
- [ ] Keyboard, mobile, and print behavior checked.

## Academic Enrolment and Progression (Classes-owned)

Before inventory: class/year allocation, available-student selection, bulk allocation, promotion confirmation, configured subjects, promotion log, profile class/history display, tenant checks and existing route permissions.

- [x] Existing promotion and allocation routes remain unchanged.
- [x] Bulk allocation rejects cross-school students and a current allocation in the destination year.
- [x] Moving an allocation to a new academic year closes the previous current row in the same transaction.
- [x] Reallocation reuses a single inactive row for that student/year instead of violating the existing unique key.
- [x] Promotion validates source/destination school and year, configured destination subjects, and duplicate destination-year allocation before commit.
- [x] Promotion and bulk-allocation write failures roll back the transaction in service regression coverage.
- [x] Student admission/edit and Fees class-correction sync resolve `academic_years.id` to `academic_years.year` before reading or writing legacy `classallocation.thisYear`; modern allocation and fee-ledger rows retain the ID.
- [ ] Verify class allocation and promotion with an authenticated admin in a safe browser environment.
- [ ] Verify behavior against MariaDB with representative populated allocation data and concurrency.
- [x] Same-year class edits through Student Profile, allocation reactivation, and fee-category correction record forward-only movement history with source and actor; fee correction also retains its existing reason.
- [x] Academic History and Activity display recorded same-year moves; no legacy movement is inferred or backfilled.
- [ ] Apply migration 082 to an approved safe database and verify movement writes/reads before deployment.

## Admission and Edit

Before inventory all form fields, required markers, help text, class/route options, validation, CSRF protection, submission outcomes, and redirects.

- [ ] All existing form fields remain with unchanged names.
- [ ] Required fields and validation behavior unchanged.
- [ ] Submitted values remain intact after validation errors where they do today.
- [ ] CSRF and permissions unchanged.
- [ ] Save/admission outcomes and redirects unchanged.
- [ ] Mobile and keyboard checks complete.

## Bulk Import and Preview

Before inventory upload, template download, file validation, row preview, row correction/removal, final submit, and error/success messages.

- [x] CSV template upload, preview, row correction/removal controls, final submit URL, and existing submitted field names remain.
- [x] Preview no longer supplies silent gender/category defaults; it visibly marks missing required values and canonicalizes supported gender/category spellings.
- [x] Server finalization repeats row validation, rejects invalid class/route references, and skips invalid rows before writing student records.
- [x] The preview flags duplicate admission numbers within the same upload case-insensitively; the final service independently rejects a repeated number once an earlier row has been committed.
- [x] Finalization retains the existing redirect and tuple result contract while flashing bounded row numbers/reasons alongside aggregate success/failure counts.
- [x] Original CSV line numbers survive preview row removal and are used in the final failure summary; older direct callers without this optional field fall back to submitted-row positions.
- [x] Guardian name remains optional while the required phone is retained; regression tests cover phone-only guardians and reuse of same-school phone matches.
- [x] Transport category requires an active route resolved for the current school before student writes; route requirement and normalization have focused test coverage.
- [ ] End-to-end mixed valid/invalid CSV correction and final submission, malformed legacy CSV variants, and final per-row error feedback checked in an authenticated browser.
- [ ] Mobile layout and keyboard/assistive-technology checks complete.

## Sign-off

- Page/PR: TBD
- Reviewer: TBD
- Evidence links/screenshots: TBD
- Result: PENDING
