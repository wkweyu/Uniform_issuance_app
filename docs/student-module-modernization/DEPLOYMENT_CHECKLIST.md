# Deployment Checklist

This is a presentation-only release checklist for the Render-hosted application. It does not authorize production data or schema operations.

## Before production

- [ ] Confirm changed files are within the approved presentation/documentation boundary.
- [ ] Confirm no migration, route, controller, service, model, permission, or schema changes are included.
- [ ] Relevant existing tests pass; evidence is in `TEST_RESULTS.md`.
- [ ] Preservation checklists are complete for changed pages.
- [ ] Before/after screenshots are reviewed.
- [ ] Role, responsive, print, and performance checks are recorded.
- [ ] Preview deployment reviewed with a safe non-production database where available.
- [ ] Production deployment explicitly approved by release owner.
- [ ] Application rollback commit/deploy is identified.

No database backup or migration action is part of this UI-only release. If a future change adds database work, it requires a separate plan and release gate.

## After production deployment

- [ ] Login works.
- [ ] Student directory loads and existing search/filters work.
- [ ] Student profile opens and all current sections/actions are present.
- [ ] Admission and edit pages render and existing submission behavior is intact (use approved safe process).
- [ ] Admission and Parents registers load and print.
- [ ] Bulk import page and preview render; do not perform production imports as a visual smoke test.
- [ ] No production data/schema changes occurred.
- [ ] Record deployment commit, time, smoke results, and any issue in the implementation log.
