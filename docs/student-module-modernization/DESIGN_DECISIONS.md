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
