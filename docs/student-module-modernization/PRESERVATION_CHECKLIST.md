# Page Preservation Checklist

Complete one copy per page and per implementation PR. A check means the item was verified after the change, not merely planned.

## Student Directory

Before inventory: title; search; class/stream, status, route, and admission-date filters; reset behavior; row selection; bulk toolbar/actions; admission link; import link; admission register; parents register; print; profile links; current table columns.

- [ ] All before items remain available after the change.
- [ ] Search and filters preserve existing query parameter behavior.
- [ ] Bulk selection/actions work.
- [ ] Print remains available and output is checked.
- [ ] Empty/no-results states are readable.
- [ ] Desktop/mobile and keyboard checks complete.
- [ ] Routes and permissions unchanged.

## Admission Register

Before inventory: search/reset, print, admission number, learner name, gender, class/stream, category, guardian name/primary phone, status, student links, empty state. Follow-up authorization adds the dedicated complete record query, admission date, class/status/date filters, and all-record output without changing the schema.

- [ ] All before items remain available.
- [ ] Admission date is shown as DD MMM YYYY or honestly marked Not recorded.
- [ ] Search matches admission number, learner, guardian/primary phone, and class.
- [ ] Class, status, and date range filters work and preserve selected values.
- [ ] Unfiltered register count includes records beyond the former 500-row cap.
- [ ] Print output is a landscape table with repeating headers and filter context.
- [ ] Print pagination is checked with a full register and with filtered results.
- [ ] Mobile view exposes all columns/values.
- [ ] Routes and permissions unchanged.

## Parents & Guardians Register

Before inventory: keyword/date filters, reset, print, all guardian fields, linked children and student links.

- [ ] All before items remain available.
- [ ] Filters and reset work.
- [ ] All information accessible on mobile.
- [ ] Sensitive data visibility has not expanded.
- [ ] Print layout checked.
- [ ] Routes and permissions unchanged.

## Student Profile

Before inventory: student identity/status; class and academic history; guardian; siblings; fee summary, term breakdown, payments and statement link; uniform history; subjects; exam summaries; edit; print; status action.

- [ ] Every existing field, section, tab, and action remains available.
- [ ] No KPI or status was invented or recalculated.
- [ ] Existing links open the same endpoints.
- [ ] Missing values follow `DATA_DISPLAY_RULES.md`.
- [ ] Role visibility unchanged.
- [ ] Keyboard, mobile, and print behavior checked.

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

- [ ] Every current import step remains.
- [ ] Final import endpoint and payload behavior unchanged.
- [ ] File and row validation unchanged.
- [ ] Preview and final-submit actions work.
- [ ] Mobile and keyboard checks complete.

## Sign-off

- Page/PR: TBD
- Reviewer: TBD
- Evidence links/screenshots: TBD
- Result: PENDING
