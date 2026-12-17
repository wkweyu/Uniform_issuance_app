# Student Module Information Architecture

This map separates the repository's verified Student workflows from desired areas that need additional data, permissions or business rules. It is not a navigation rewrite.

## Current verified structure

```text
Students
├── Directory                         /students
├── Admissions
│   ├── New Admission                  /admit
│   ├── Bulk CSV                       /admit/bulk
│   └── Admission Register             /students/admission-book
├── Student Profile                    /student/<admno>
│   ├── Overview                       identity, guardian, siblings, status
|   |   +-- Activity                   bounded timeline from existing dated profile records
│   ├── Academic                       class placement/history
│   ├── Attendance                     admin-only saved status totals/history
│   ├── Finance                        fee statement and payments
│   ├── Uniforms                       issuance history + existing issue action
│   ├── Subjects                       current subject enrollments
│   └── Exams                          exam summaries + permission-aware report-card links
├── Parents & Guardians Register       /students/parents
├── Edit Student                      /student/<admno>/edit
└── Bulk subject enrollment           existing Students/Classes routes
```

Verified top-level profile actions are Print Profile, Fee Statement, and Edit Profile. Uniform issuance remains an action inside the Uniforms tab. Existing report-card links appear inside the Exams tab only when the signed-in user is authorized for that exam. Transfer, promotion, ID-card, and parent-message actions are not added unless the existing route, record context, and permission behavior support them.

Class progression remains owned by Classes. Attendance, Exams, Fees/Finance, Uniforms/Inventory and Transport retain their own authoritative routes and data. Student Profile should aggregate through those owners and provide contextual navigation only when permissions and service behavior are confirmed.

## Candidate Student 360 areas and actual support

The admin-only Student Data Quality report at `/students/data-quality` is a read-only Students workspace alongside the Directory. Its checks are limited to fields required by the existing admission/edit forms.

| Area | Repository support | Student workspace treatment |
|---|---|---|
| Identity and current placement | Student master and current allocation | Present in Overview. |
| Academic history, subjects and exams | Existing allocation, enrollment and exam services; report reads resolve allocations by exam year, including non-current historical rows. | Present in Academic/Subjects/Exams sections; authorized report-card actions are exposed inline in Exams. The endpoint rechecks permission when opened. |
| Fees and payments | Existing fee ledger and payment services | Present in Fee Statement and top-level contextual action; use Fees as balance authority. |
| Attendance | Separate module; profile reads saved status totals and up to 30 rows for admins only, with optional inclusive date range. It reuses `AttendanceService`; the admin gate matches the existing report. | Present in Student 360. Live report parity and safe role-account confirmation remain release checks; no attendance writes or inferred present days. |
| Parents and siblings | Existing parentID and register/grouping | Present in Overview and Parents Register. Current model does not evidence multiple guardian roles per student. |
| Uniforms | Existing Inventory issuance/receipt workflow | Uniform tab links to the existing selected-student issuance route. Billing/account posting must be reconciled before any change. |
| Transport | Existing route and assignment workflows | Show existing route context and link to current owner workflow; do not duplicate assignments. |
| Documents | Student document store not found | Do not expose a placeholder tab; first establish storage, permissions, validation and retention. |
| Welfare/discipline/library/boarding communications | No Student-specific authoritative workflows verified in this scan | No tab, empty panel or invented metric. Reassess only if a current owner module is identified. |
| Activity timeline | The profile already loads admission, class allocation, fee payment, uniform receipt, subject enrollment, and admin-gated Attendance/status histories. | A bounded Activity tab merges only dated records already available to the profile; no extra SQL or duplicate event store. Exam events remain excluded because the inspected exam-series table has no event date. |
| Lifecycle/movement/clearance | Active/blocked exists; exit workflows not verified | Keep current status language; do not infer transfer, withdrawal or alumni states. |

Preserve existing direct URLs and deep links. Any future navigation item must lead to a working owner-module workflow and enforce that module's server-side permissions.
