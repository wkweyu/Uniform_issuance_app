# Deployment Checklist

This checklist records release readiness for the functional Student Module modernization. It does not authorize production data or schema operations, Render configuration changes, merge or deployment.

## Before production

- [x] Confirm PR #62's diff is limited to Student/Classes/Fees/Exams/Attendance/Inventory integration, migration files 081/082, focused tests, and modernization evidence; unrelated dirty workspace files are excluded and preserved.
- [x] Review additive migration 081 and validate its DDL, journal checksum, and resulting column/index/engine/collation shape on the isolated local MariaDB 10.11.18 test database. No student data was written; production migration remains separately gated.
- [ ] If migration 081 is included in a later approved release, coordinate schema application before deploying code that reads `student_status_history`; production migration still requires separate explicit approval.
- [x] Validate additive migration 082 on the approved isolated local MariaDB test schema, including schema shape, school-scoped writer insert/read, rollback, and commit using synthetic identifiers. The temporary test table was dropped; no persistent schema or data change remains.
- [ ] Coordinate an approved migration rollout before deploying code that reads/writes `student_class_movement_history`; no history backfill is authorized.
- [ ] Confirm no destructive or incompatible schema operation, authentication weakening, permission weakening, credential change or unrelated business-logic change is included.
- [x] Focused local regression passes: **715 tests** on 2026-12-20; CI status is separately failing/unresolved (see `TEST_RESULTS.md`).
- [ ] Preservation checklists are complete for changed pages.
- [ ] Before/after screenshots are reviewed.
- [ ] Role, responsive, print, and performance checks are recorded.
- [ ] Data Quality results are verified against records whose admission/edit requirements are known; optional fields are not treated as mandatory.
- [ ] Confirm the live uniform-fee/account integration and verify that each issuance posts exactly once; confirm receipt-reference uniqueness and any trigger/API expectations before changing the format.
- [ ] Confirm no undiscovered client depends on the JSON issuance endpoint's former CSRF exemption; verify the supported browser client sends the CSRF token.
- [ ] Verify class allocation and promotion with representative populated MariaDB data, including current-row uniqueness and reallocation after removal.
- [ ] Preview deployment reviewed with a safe non-production database where available.
- [ ] Diagnose or formally disposition the failed GitHub Smoke Tests check; detailed job output is currently unavailable.
- [ ] Validate both migrations against representative staging MariaDB 10.11.18, inspect existing migration journal/checksums and resulting target schema, and review the full set of pending migrations.
- [ ] Confirm recent production backup and verified restoration; confirm Render-to-EcoWebHosting database reachability is stable.
- [ ] Production migration explicitly approved and run from the exact reviewed feature revision through the guarded runner. The current production shell checkout did not contain migrations 081/082.
- [ ] Production deployment explicitly approved by release owner.
- [ ] Application rollback commit/deploy is identified.

This work includes functional changes and local additive migrations, so it is not a UI-only release. Migrations 081 and 082 have local test-schema evidence but are not applied to production. Backup/restore, staging, migration journal, database connectivity, CI diagnosis, and critical live acceptance evidence remain outstanding. Do not treat this checklist as authorization to perform those actions.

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

## Stabilization review status - 2026-12-20

Historical release note: at the 2026-12-20 stabilization check PR #62 was still open at `c9b11c7`; GitHub later reported it merged at `7c749f0048e14f88e8a1c40299508826cadb7a3a`. The earlier Render shell report was `09b7891`, which lacked migrations 081/082; a guarded `python migrate_db.py` attempt stopped before connecting, so no migration ran in that attempt. Current Render revision, production migration state, backup/restore, representative staging migration, stable DB reachability, and live uniform/account reconciliation are still unverified here.

## Alternative release validation - 2026-12-20

- [ ] Production status preflight with explicit target and securely supplied credentials. **Stopped before DB access on 2026-12-20:** requested target fields did not match this execution environment and DB credentials were unavailable; journal and pending list unknown.
- [x] Confirm the reviewed PR revision and inspect `.github/workflows/smoke-tests.yml`.
- [ ] Execute the full workflow locally with MariaDB 10.11.18 and the approved isolated test schema. **Blocked:** Docker/MariaDB server absent; local port 3306 service identity unknown; no approved local DB credentials/identity. No DB was contacted.
- [ ] Validate migrations 081/082 against representative staging data and inspect journal/checksums and resulting structures.
- [ ] Confirm recent production backup and verified restore.
- [ ] Verify current Render-to-EcoWebHosting connectivity by read-only diagnostics from Render.
- [ ] Complete authenticated Student, admission/import, movement/promotion, attendance, finance, uniform, tenant/role, browser and print acceptance; reconcile uniform receipt, stock, fee ledger and account postings.
- [ ] Inspect GitHub `main` branch protection and Render auto-deploy/required-check settings. PR metadata says mergeable and combined status is empty, but actual rules are not exposed by available connectors.

CI disposition: GitHub Actions execution unavailable due to a confirmed billing restriction. A controlled local smoke run was proposed as an alternative release assurance mechanism but **was not executed**; do not report it as passed. The 715-test regression suite is separate evidence and does not cover the full smoke workflow. Production migration and deployment were not performed by this validation. GitHub later reported the PR merge; no current Render deploy revision is confirmed. Production readiness remains **NO-GO** until migration, backup, connectivity, and critical live acceptance evidence is complete.

## SM2.1 private storage release prerequisites

- [ ] Migration 083 is applied and journal/checksum status is clean in the reviewed environment.
- [ ] `boto3` is installed from the application dependency manifest.
- [ ] Production uses a private S3-compatible bucket with restricted application credentials, encryption, backup/retention policy and verified restore; no local ephemeral fallback is enabled.
- [ ] Upload/download and denied cross-school/role cases are accepted in an authenticated browser session.
- [ ] Photo replacement, document version history, verification and soft archive are verified; archived/replaced objects remain retained.
- [ ] Render startup and health are verified with the private storage configuration.

Do not mark the release ready solely from local unit tests. No production configuration or migration was changed by the SM2.1 implementation pass.
