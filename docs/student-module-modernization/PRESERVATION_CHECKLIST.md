# Page Preservation Checklist

Complete one copy per page and per implementation PR. A check means the item was verified after the change, not merely planned.

## Student Directory

Before inventory: title; search; current/historical placement-year, class/stream, status, gender, Day/Boarding/Transport category, route, and admission-date filters; reset behavior; row selection; bulk toolbar/actions; admission link; import link; admission register; parents register; print; profile links; current table columns.

- [ ] All before items remain available after the change.
- [x] Keyword search covers admission number, learner, guardian name/phone and effective class, matching the Admission Book's search dimensions (school-scoped service query regressions).
- [x] Class, status, gender, category, route, admission-date and placement-year filters persist in page navigation and full filtered print links; Reset returns to the unfiltered directory (route/render regression).
- [x] Directory filters now use the same explicit GET-submit interaction as the Admission Book and Parents Register, so users can choose several criteria before applying; route rendering verifies all six select filters remain in the form and the Apply button is present.
- [x] Invalid/reversed admission-date ranges are cleared before the directory query and reported while all other filters remain applied (route/render regression).
- [x] Historical placement-year results and archived class choices are checked with representative modern and legacy allocation data. An SQLite-backed regression executes the directory service against modern and legacy 2024 allocations, confirms archived class options, and excludes current-only/foreign-school records. It also caught and verifies the explicit school scope on the legacy class join.
- [ ] Bulk selection/actions work. The template now synchronizes the master checkbox and indeterminate state after individual selection and announces the selected count; automated route/render coverage verifies the control wiring. Actual browser selection and selected-row printing still need verification.
- [x] The Data Quality action is shown for administrators and hidden for non-admins; its paginated exception list is read-only, links to existing profile/edit routes, and denies non-admin direct access before database access (route/service/render regressions).
- [x] Data Quality status badges use the shared Active/Blocked formatter; legacy `1` renders Blocked and unknown non-empty values remain visible in a neutral badge (render regression).
- [x] The Data Quality results table scroll region has an accessible name, keyboard tab stop, and visible focus outline (route-render regression); real mobile browser review remains open.
- [x] Print Filtered List requests the complete set matching active filters, and the printed table retains its current student columns (route/service/template regressions).
- [ ] Physical browser print layout and pagination are checked.
- [x] The empty directory state explains that no records matched and offers a route to admit a student (render regression).
- [ ] Desktop/mobile and keyboard checks complete.
- [x] Existing route declarations and decorators remain unchanged in the worktree-versus-`HEAD` source audit; browser authorization checks remain open.

## Admission Register

Before inventory: search/reset, print, admission number, learner name, gender, class/stream, category, guardian name/primary phone, status, student links, empty state. Follow-up authorization adds the dedicated complete record query, admission date, class/status/date filters, and all-record output without changing the schema.

- [ ] All before items remain available.
- [x] Admission dates use DD MMM YYYY; meaningful times and offsets are retained, and missing values show Not recorded (service/route rendering regression checks).
- [x] Search covers admission number, learner, guardian/primary phone, and class (school-scoped query assertion).
- [x] Class, status, and date range filters are passed to the service and remain selected in the form (route/service regression checks).
- [x] A Clear link appears with active filters and targets the unfiltered Admission Book (route/render regression check).
- [x] Interactive register results are limited to 50 rows and retain the complete filtered count (service/route regression checks).
- [x] Print Register retrieves the complete filtered result regardless of the screen page and invokes the browser print dialog (service/route/template regression checks).
- [x] Page navigation retains keyword, class, status, and date filters and numbers rows sequentially across pages (route/template regression checks).
- [x] Print-only heading includes a deterministic generated timestamp (route/render regression check).
- [x] Modern current allocations across years resolve to the latest calendar-year placement so one student is not duplicated in the register (query regression check).
- [x] Rendered template defines an A4 landscape table with repeated headers and a filter summary; print columns use one consistent colgroup (route/render regression check).
- [ ] Printed pagination, actual column fit, and page breaks are checked with a full register and with filtered results.
- [x] Mobile view exposes all columns/values: at a true 390px CSS viewport, the focusable 1,120px table region reached its 756px maximum horizontal scroll position by keyboard; the document and body stayed 390px wide. Synthetic browser check; touch input remains unverified.
- [x] Existing route declarations and decorators remain unchanged in the worktree-versus-`HEAD` source audit; browser authorization checks remain open.

## Parents & Guardians Register

Before inventory: keyword/date filters, reset, print, all guardian fields, linked children and student links.

- [ ] All before items remain available.
- [x] Screen paging returns a maximum of 50 guardian records and preserves keyword/date filters.
- [x] Print Register requests all records matching those filters, independent of the current screen page.
- [x] Invalid/reversed date ranges are reported and cleared rather than sent through to SQL.
- [x] Keyword/date filters render with current values, retain filters in paging/print links, and expose a Reset link to the unfiltered Parents Register (route/render regression checks).
- [x] All information accessible on mobile through the focusable horizontal table region: at 390px CSS viewport, keyboard navigation reached the 686px maximum of the 1,050px table without document-level overflow. Synthetic browser check; touch input remains unverified.
- [x] Sensitive data visibility has not expanded: the revised query and template retain the existing guardian fields (name, phone, national ID, email, residence) and linked-child identity/class/status fields; the comparison against `HEAD` found pagination/row-number presentation changes only. Role-based browser verification remains open.
- [ ] Updated paginated screen and full-result print view checked in a browser/PDF.
- [x] Existing route declarations and decorators remain unchanged in the worktree-versus-`HEAD` source audit; browser authorization checks remain open.

## Student Profile

Before inventory: student identity/status; class and academic history; guardian; siblings; fee summary, term breakdown, payments and statement link; uniform history; subjects; exam summaries; edit; print; status action.

Additional integrated section: Attendance shows saved records from the existing Attendance module, status totals, inclusive optional date range, recent history and a link to Attendance. Access is restricted to the same admin flag as the existing Attendance report.

Additional integrated section: Activity combines dated records already loaded for the profile. It is capped, newest-first, read-only and does not issue additional database queries. Attendance and status-reason/history events follow their existing admin visibility. Exam results without a source event date are not assigned a fabricated timeline date.

- [x] Every existing field, section, tab, and action remains available: source comparison against `HEAD` found no removed profile fields, sections, tabs, or existing actions; profile route/render coverage confirms Overview, Academic, Attendance, Fees, Uniforms, Subjects and Exams panels, historical details, and their contextual actions. Activity and Admission Form print are additions.
- [x] No KPI or status was invented or recalculated: profile changes adjust missing-value labels and display the existing Active/Blocked status mapping; the source diff adds no profile KPI or financial calculation. Attendance totals remain sourced from `AttendanceService`.
- [x] Existing links open the same endpoints: profile source diff adds the Admission Form print shortcut but changes no pre-existing profile link targets; profile route/render and template endpoint regressions pass.
- [x] Profile tabs respond to click and standard keyboard navigation: isolated Edge evidence covers ArrowRight; a Node DOM harness executes the current template script for ArrowLeft/Right wrapping, Home/End, click activation, focus movement, panel/ARIA state, `profile_tab` URL preservation, and popstate restoration. Authenticated role and full browser review remain unverified.
- [x] Data-quality checks match required markers in admission/edit forms; optional fields are not reported as required. Service tests cover the required category issue/filter and absence of checks for optional DOB, birth certificate, email, and guardian name.
- [x] Duplicate candidates are review-only same-school matches on non-placeholder birth-certificate numbers; group size is visible and no record is merged or edited by the report (service and route-render tests).
- [x] The top-level Fee Statement action opens the existing student statement route (profile render/statement alias route regression).
- [x] Fee balances, payments, fee tab/action, activity entries and print summary are omitted, without querying Fees data, when the existing Fees module grant is absent; the statement alias checks that grant (route/render regression).
- [x] Uniform history, tab and issuance action are omitted, without querying inventory history, when the existing Inventory Uniform module grant is absent (route/render regression).
- [x] Edit Profile is shown only to the existing admin role required by the edit route; student read access remains available to other authorized viewers (route/render regression).
- [x] The Uniforms tab opens the existing issuance form for the selected student; the form resolves that student's class-group items, available stock, and current term context (route/render integration coverage).
- [x] Issuance validates the selected item prices against the student's same-school class-group catalog, calculates line totals server-side, and defers stock commits until the receipt transaction completes (service tests).
- [x] The existing JSON issuance endpoint keeps its URL/payload and validates the page's CSRF token (request integration test).
- [x] Uniforms lacking a same-school stock record are identified and their quantity controls disabled; zero-stock items are not issuable. The server revalidates stock and reports the specific item/setup issue.
  - [x] The issuance form submits the stable inventory item ID displayed with the class-group price/stock row; the service resolves it to a canonical item name within the active school before validating price, stock, movements and receipt (focused regression coverage).
- [ ] Browser-check the live issuance form after the local issuance changes are deployed; confirm stock-positive rows can be selected and their configured price is billed.
- [x] Activity is built from dated existing profile records, preserves source links, and applies admin-only visibility to attendance/status history (service and profile route/render regressions).
- [ ] Confirm a uniform issue posts exactly one matching fee-ledger debit and accounts entry, including any deployed database-side integration.
- [x] The existing Active/Blocked action remains admin-only, requires a reason, and records its transition without changing the status vocabulary (service and route authorization/validation regressions).
- [x] Status history is visible only to admins and is queried within the current school (profile route/render and service query-scope regressions).
- [x] Profile, Directory, Admission Book and linked-child status labels/filters match the existing binary status service semantics for canonical and legacy boolean values; unknown non-empty values remain visible for review (service/render/query regressions).
- [x] Admission date, birth date and official-sheet generated timestamp use the shared date formatter; meaningful time and offsets are preserved, and blank/dash values render as “Not recorded” (formatter and profile-render regressions).
- [x] Blank gender, category, class-group, sibling placement, transport-route, receipt-reference and payment-mode values use context-aware labels; missing payment mode no longer appears as Cash (profile-render regression).
- [x] Profile attendance query matches a selected student contribution in the report on a shared SQLite fixture; inclusive boundary dates are included, foreign-school duplicate IDs and out-of-range rows are excluded, and unsaved dates are not counted (service parity regression). Authenticated live-data/browser review remains open.
- [x] Non-admin profile access does not expose the Attendance panel or trigger its data query (profile route/render regression asserts the Attendance service is not called).
- [ ] Confirm Fees and Inventory Uniform profile visibility using representative authenticated school roles in a safe browser environment.
- [x] Profile missing-value/status/financial display rules reviewed: listed placement, route, attendance, term, and movement fields use context labels; National ID 0 remains visible; unknown binary status values remain visible; fees use the Fees service contract of zero balance when no ledger row exists. Printed gender/category now follow the same unknown/missing-value rules as the screen. Covered by profile render and Fees service regressions.
- [x] Official Student Profile print sheet uses the existing active-school branding context, remains a separate print-only sheet, and omits its financial summary without the Fees grant (route/render regression). Browser/PDF layout remains unchecked.
- [x] Existing Student and Inventory route declarations and authorization decorators remain unchanged in the source audit; the JSON issuance endpoint's CSRF exemption was removed as a security correction. Runtime role visibility still needs browser verification.
- [ ] Keyboard, mobile, and print behavior checked.

## Academic Enrolment and Progression (Classes-owned)

Before inventory: class/year allocation, available-student selection, bulk allocation, promotion confirmation, configured subjects, promotion log, profile class/history display, tenant checks and existing route permissions.

- [x] Existing promotion and allocation routes remain unchanged.
- [x] Bulk allocation rejects cross-school students and a current allocation in the destination year.
- [x] Moving an allocation to a new academic year closes the previous current row in the same transaction.
- [x] Reallocation reuses a single inactive row for that student/year instead of violating the existing unique key.
- [x] Promotion validates source/destination school and year, configured destination subjects, and duplicate destination-year allocation before commit.
- [x] Promotion supports the existing whole-class operation and selected individual/group operation through the Classes owner service; selected Admission Numbers are revalidated against locked current source allocations before commit.
- [x] Repetition is an explicit progression choice, validates the same configured class name and group in the next academic year, and is labeled in the existing promotion log notes; no grade sequence is hardcoded.
- [x] The selected roster lookup is admin-only and scopes both the active class and learner records to the request school; stale or foreign selections fail before any allocation write.
- [x] Promotion and bulk-allocation write failures roll back the transaction in service regression coverage.
- [x] Student admission/edit and Fees class-correction sync resolve `academic_years.id` to `academic_years.year` before reading or writing legacy `classallocation.thisYear`; modern allocation and fee-ledger rows retain the ID.
- [ ] Verify class allocation and promotion with an authenticated admin in a safe browser environment.
- [ ] Verify behavior against MariaDB with representative populated allocation data and concurrency.
- [x] Same-year class edits through Student Profile, allocation reactivation, and fee-category correction record forward-only movement history with source and actor; fee correction also retains its existing reason.
- [x] Academic History and Activity display recorded same-year moves; no legacy movement is inferred or backfilled.
- [x] Validate migration 082 schema and movement writer insert/read, rollback, and commit on the approved isolated local MariaDB test schema with synthetic identifiers; the temporary table was dropped after validation.
- [ ] Apply migration 082 through an approved release process before deploying code that reads or writes the movement history table.

## Admission and Edit

Before inventory all form fields, required markers, help text, class/route options, validation, CSRF protection, submission outcomes, and redirects.

- [x] All existing Admission, Edit and Bulk Import form field names remain unchanged relative to the original inventory commit; Bulk Preview adds only the optional hidden `source_row_number[]` metadata field.
- [x] Required fields and validation behavior unchanged; form control names/required markers match baseline commit 541f333 and the Admission/Edit route diff does not alter server validation.
- [x] Submitted manual Admission and Edit values and selections remain populated after duplicate-admission or edit-service validation errors (real route/template regressions).
- [x] CSRF fields and route authorization decorators unchanged versus baseline commit 541f333 (source audit).
- [x] Manual Admission still redirects successful saves to the printable form; Edit still redirects successful saves to the Student Profile (route regressions).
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

## Presentation-only follow-up — 2026-12-20

### Admission Book and Parents Register responsive layout

- [x] All original table columns, labels, values, linked student actions, and print-only rules remain in the templates.
- [x] Each body row retains its `data-label` for the shared mobile card layout.
- [x] Removed mobile fixed table widths and overrides that forced horizontal scrolling; desktop and print remain tabular.
- [x] Parents/guardian name, email, and linked children use full-width rows on mobile for readability.
- [x] No route, query, filter, pagination, permission, submitted field, or business logic changed.
- [x] Focused Student and blueprint route regression: **344 passed** on 2026-12-20.
- [ ] Verify rendered layout at 390×844 and 768×1024; confirm no page or nested horizontal overflow.
- [ ] Recheck A4 browser print output after mobile CSS changes.

### Student Profile compact workspace

- [x] Existing identity values, guardian/sibling data, transport context, academic history, finance, uniform, subjects, exams, attendance, status action, and print/edit links remain.
- [x] Compact profile identity and permission-aware auto-fit tabs use the shared Student visual foundation.
- [x] Existing permission-gated Uniforms tab and selected-student issuance handoff remain unchanged.
- [x] Regression source assertion and route/render suite pass.
- [ ] Review the rendered profile at all four target sizes and confirm the tab bar has no clipped or implicit overflow.
- [ ] Capture sanitized current before/after profile screenshots; no Profile screenshots currently exist in the recorded comparison set.
- [ ] Browser-check print and keyboard/assistive-technology behavior after the compact layout change.


## Student Directory visual correction ? 2026-12-20

- [x] Existing Student Directory route and filter parameter names preserved.
- [x] Admission, class, status, route, date, gender, category, and placement filters retained.
- [x] Profile/edit links, selection checkbox and selected-page print action retained.
- [x] Admission Book, Parents & Guardians, Bulk Import, Print Filtered List and admin-only Data Quality links retained in the accessible action disclosure.
- [x] Server-side pagination and filter-preserving URLs retained; controls rendered above and below the table.
- [x] Table columns receive content-specific widths; Profile action text has no-wrap styling.
- [ ] Actual browser verification at 1366x768, 1920x1080, 768x1024, and 390x844.
- [ ] Browser checks of filters, pagination, selection, profile/edit links, print, keyboard focus, and page-level overflow.
- [ ] Before/after screenshots using matching synthetic data. Edge and Chrome headless startup failed due shared Windows browser-pipe access denial; error captures were discarded.

Status: **Code preservation checks pass; visual acceptance remains open.**
