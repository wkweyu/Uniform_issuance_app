# Deployment Checklist

This checklist covers the functional Student Module modernization. It does not authorize production data or schema operations, Render configuration changes, merge or deployment.

## Before production

- [ ] Confirm changed files are within the evidence-backed scope in `README.md`; preserve pre-existing unrelated work.
- [x] Review additive migration 081 and validate its DDL, journal checksum, and resulting column/index/engine/collation shape on the isolated local MariaDB 10.11.18 test database. No student data was written; production migration remains separately gated.
- [ ] If migration 081 is included in a later approved release, coordinate schema application before deploying code that reads `student_status_history`; production migration still requires separate explicit approval.
- [x] Validate additive migration 082 on the approved isolated local MariaDB test schema, including schema shape, school-scoped writer insert/read, rollback, and commit using synthetic identifiers. The temporary test table was dropped; no persistent schema or data change remains.
- [ ] Coordinate an approved migration rollout before deploying code that reads/writes `student_class_movement_history`; no history backfill is authorized.
- [ ] Confirm no destructive or incompatible schema operation, authentication weakening, permission weakening, credential change or unrelated business-logic change is included.
- [ ] Relevant existing tests pass; evidence is in `TEST_RESULTS.md`.
- [ ] Preservation checklists are complete for changed pages.
- [ ] Before/after screenshots are reviewed.
- [ ] Role, responsive, print, and performance checks are recorded.
- [ ] Data Quality results are verified against records whose admission/edit requirements are known; optional fields are not treated as mandatory.
- [ ] Confirm the live uniform-fee/account integration and verify that each issuance posts exactly once; confirm receipt-reference uniqueness and any trigger/API expectations before changing the format.
- [ ] Confirm no undiscovered client depends on the JSON issuance endpoint's former CSRF exemption; verify the supported browser client sends the CSRF token.
- [ ] Verify class allocation and promotion with representative populated MariaDB data, including current-row uniqueness and reallocation after removal.
- [ ] Preview deployment reviewed with a safe non-production database where available.
- [ ] Production deployment explicitly approved by release owner.
- [ ] Application rollback commit/deploy is identified.

This work includes functional changes and local additive migrations, so it is not a UI-only release. Migrations 081 and 082 are not applied by this work; any production schema/data operation requires a separately approved plan, backup, owner and release gate. Do not treat this checklist as that approval.

## After production deployment

- [ ] Login works.
- [ ] Student directory loads and existing search/filters work.
- [ ] Student profile opens and all current sections/actions are present.
- [ ] Admission and edit pages render and existing submission behavior is intact (use approved safe process).
- [ ] Admission and Parents registers load and print.
- [ ] Parents Register page navigation retains applied filters; Print Register includes every filtered guardian rather than only the current 50-row screen page.
- [ ] Bulk import page and preview render; do not perform production imports as a visual smoke test.
- [ ] No unplanned production data/schema changes occurred; record any separately approved operation and its evidence.
- [ ] Record deployment commit, time, smoke results, and any issue in the implementation log.
