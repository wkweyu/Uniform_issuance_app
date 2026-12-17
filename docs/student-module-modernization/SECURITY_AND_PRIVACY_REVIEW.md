# Student Data Privacy Review

This is a product/UI exposure review, not a legal compliance certification. It must be completed against the actual application role behavior before changing what users can see.

## Sensitive data inventory

| Data | Sensitivity for UI review | Current visibility | Modernization rule |
|---|---|---|---|
| Student name and admission number | Medium | Inventory by page and role | Do not broaden existing audience |
| Student record editing | High; changes identity and placement data | Student Profile shows Edit Profile only to the existing `is_admin` role required by the edit route; automated admin/non-admin render assertions pass. | Preserve the route's existing `admin_required` control and keep the visible action aligned; do not broaden edit access. |
| Guardian phone/email | High | Verify from current routes and roles | Preserve current visibility; no new exposure in lists/prints |
| Guardian national ID | High | Verify from current routes and roles | Do not add to new summary cards or exports |
| Student birth certificate number/date of birth | High | Verify current form/profile exposure | Do not broaden visibility |
| Fee balances and payment history | High | Profile now renders summaries/history only when the user has the existing `fees` module grant; tab/action, timeline, print summary and legacy statement alias follow that grant. Automated Students-only route/render coverage passes. | Continue using the authoritative Fees services; do not recalculate balances or grant additional access. Confirm with safe live role accounts before release. |
| Uniform issuance history | Medium/high | Profile uniform history and the issuance action now require the existing `inventory_uniform` module grant; unauthorized users do not trigger the history query or receive the panel/action. Automated Students-only route/render coverage passes. | Keep issuance, receipt and stock controls in Inventory; confirm safe live role behavior before release. |
| Attendance history and remarks | Medium | Attendance dashboard/taking routes are login-required; Attendance report is admin-only. Student profile integration is gated by the existing `is_admin` flag to match the report. | Keep school/student scoping; expose no Attendance rows or query to non-admin profile users; verify with safe role accounts |
| Student Data Quality report | Medium; includes student names, guardian contact, and class placement | Admin-only route; rows are school-scoped and paginated; no export or writes | Preserve `admin_required`, hide the directory action from non-admins, and do not include optional/sensitive identifiers |
| Uniform issuance submission | High; authenticated JSON write deducts inventory and may trigger an external/deployed financial posting | Existing `/submit_issuance` route was login-required but CSRF-exempt. It now uses the normal Flask-WTF check; the issuance page sends its token in `X-CSRFToken`. The URL and JSON payload remain unchanged. | Keep the route login-required, reject missing/invalid CSRF tokens, and verify any non-browser client before release |
| Promotion roster selection | High; reveals names/admission numbers and selects academic allocation writes | New roster lookup is admin-only and checks the active school and active class. Promotion rechecks every submitted Admission Number against locked current source allocations and the school before allocation, subject or promotion-log writes. Route/service tests cover the admin gate, alphanumeric IDs, stale selections and atomic rollback. | Keep the endpoint admin-only; retain server-side class/year/tenant validation regardless of the selected checkboxes; verify with an authenticated admin browser session before release |
| Medical/special-needs information | Very high | No source confirmed in current profile load | Do not add or expose in this UI scope |

## Review requirements

- Record actual roles and current access behavior; do not infer from role names.
- Check whether a redesigned table, responsive card, print view, tooltip, or client-side DOM exposes extra information.
- Do not use production student/guardian data in screenshots, test fixtures, or documentation.
- Do not put sensitive values in URLs, browser logs, or client-side debug output.
- Do not grant new access as part of the UI modernization. Reuse existing module grants and suppress both queries and rendered output for unauthorized profile sections.

## Sign-off

- Reviewer: TBD
- Role checks completed: PENDING
- Findings: PENDING


## Automated tenant-scope evidence - 2026-12-16

`tests/test_students.py::test_student_profile_data_reads_are_school_scoped` covers the StudentService queries used for student identity, class context/history, uniform history, subjects, siblings, fee summary and payments, exam summaries and transport context. `tests/test_exam_fee_isolation.py::test_student_profile_fee_statement_summary_is_school_scoped` covers the termly fee roll-up. The tests assert both a school predicate and the selected school parameter. The related 57-test Student/fee isolation run passed.

This is source-query evidence using recording cursors. It does not complete the pending sign-off for safe live role accounts or actual cross-school requests; those checks remain pending.

## Student Profile module visibility correction - 2026-12-17

The profile previously loaded Fees summaries/payment history and uniform issuance history for any authenticated Student Profile viewer. It now checks the current user's existing school-level `fees` and `inventory_uniform` module grants before those reads. Unauthorized fee/uniform panels, quick actions, profile-tab content, activity events, and fee print summary are omitted. The `/student/<admno>/statement` alias checks Fees access before forwarding to the Fees endpoint. This reuses the existing request-scoped permissions lookup; it adds no permission grants, database schema, or new workflow.

The profile route test verifies the super-admin path, a Students-only user, a Fees-only user and an Inventory-Uniform-only user. It checks skipped sensitive reads, absent unauthorized HTML, each authorized tab/action, and statement-alias forwarding only with Fees access. The latest relevant Student/Fees/Exam/route/migration/Inventory regression passed **653 tests** after Parents Register pagination and print-scope coverage was added. Safe authenticated browser review with actual school roles remains pending.

## Uniform issuance CSRF correction - 2026-12-16

The existing issuance JSON endpoint was explicitly exempt from CSRF protection. The only repository client found was `templates/issue_form.html`; it now includes the generated token and sends it in the standard `X-CSRFToken` header. The exemption was removed without changing login requirements, endpoint URL, or JSON field names. A route integration test enables CSRF, verifies missing-token rejection, and verifies that a valid page token reaches the existing request validation. This does not verify unknown external clients or the deployed fee/account integration.
