# Design Decisions

Decisions below guide the Student UI modernization. Revisit a decision only by recording the reason and impact here.

## Decision 001 — ERP workspace, not marketing page

**Reason:** Staff use these screens to manage many records and complete daily operational tasks.

**Decision:** Prioritize readable information, actions, data accuracy, and efficient scanning. Avoid hero sections, promotional copy, oversized decorative cards, and unnecessary whitespace.

## Decision 002 — Compact typography and density

**Decision:** Use the shared density guidance in `../design/ERP_UI_DENSITY_GUIDELINES.md`. Keep text legible and tune per viewport rather than forcing a fixed number of visible rows.

## Decision 003 — Reuse existing data and workflows

**Decision:** Present only data already supplied to the page and link only to existing workflows. Unsupported KPIs, routes, tabs, and status labels are deferred.

## Decision 004 — Profile priority

**Decision:** The profile should prioritize identity and placement, then existing finance and academic information, then administrative details. This is a layout hierarchy only; it does not change data loading or calculations.

## Decision 005 — Shared styles are scoped

**Decision:** Prefer Student-scoped CSS and reusable patterns. Avoid global shell/navigation changes beyond a narrowly verified school-logo asset reference.

## Decision 006 — Missing values are not inferred

**Decision:** Follow `DATA_DISPLAY_RULES.md`. A display label can change only after confirming the source value is absent. Never convert a genuine zero into a missing indicator.

## Decision 007 — Desktop, mobile, and print are first-class

**Decision:** Keep all information reachable without horizontal scrolling on mobile, and preserve existing print workflows and content.

## Decision 008 — No silent behavior changes

**Decision:** Routes, filters, form field names, validation, permissions, submitted data, and business rules remain unchanged. Any requested exception requires separate approval.

## Decision 009 — Keep same-year class movement history forward-only

**Evidence:** `class_allocation` has one row per student and academic year. Profile edits, allocation reactivation, and fee-category invoice correction can replace that row's `class_id`; cross-year promotion already retains linked allocations and a promotion log.

**Decision:** Preserve only actual same-year class changes in an additive, school-scoped movement ledger. Record the source and authenticated actor where available; retain the fee correction reason when that existing workflow supplies one. Do not duplicate cross-year promotions, fabricate historical movements, or change allocation/promotion rules. Display movement records alongside annual allocation history and the existing Activity tab.

**Release gate:** Apply migration 082 before deploying code that reads or writes this table. Verify movement and fee-account transaction behavior in a safe database before production use.

## Decision 010 - Preserve global admission-number uniqueness under the legacy key

**Evidence:** `database_init.sql` declares `studentinfo.AdmNo` as the table-wide primary key. Migration 005 adds `school_id` and a school index without changing that primary key. Legacy student references and foreign keys in the repository also target `AdmNo` alone. `StudentService` computes the next numeric value from the active school's records, checks each candidate globally, and serializes admission through a shared named lock. Manual admission and CSV finalization use the same global collision check.

**Decision:** Keep admission numbers globally unique while this schema and its legacy references remain in place. Do not change the collision checks to school-only uniqueness as a UI or service cleanup. Explicit alphanumeric identifiers remain supported. A future per-school identifier policy requires a separately planned schema/foreign-key migration and audit of all dependent modules and external integrations; production DDL has not been verified in this assessment.

**Verification:** `test_student_service_rejects_admission_number_already_used_by_another_school` verifies that a found global collision rolls back without inserting and that the shared admission lock is released. The generator regression verifies school-local sequence selection plus global collision skipping.

## Decision 011 - Apply Student Directory filters explicitly

**Evidence:** The Directory automatically submitted when any of six select filters changed, while the Admission Book and Parents Register kept their search and filters in an explicit GET form. Changing a Directory select therefore sent the current criteria before the operator had finished choosing the remaining filters.

**Decision:** Keep search and filter fields together in one GET form and apply them through the existing Filter Results button or Enter submission. Preserve active filters in page navigation and full-result print links; Reset continues to clear them. This changes only when the search is submitted, not the filter values or query semantics.

**Verification:** The rendered Directory route test checks that class, status, route, gender, category and placement-year selects have no auto-submit handler, and that the submit button remains present.
