# Student Module Repository Inventory

**Repository snapshot:** branch `fix/student-profile-tabs`, HEAD `541f3336782f20dcb043474a388ed04e2522727a` before this implementation slice.

**Worktree:** contained unrelated pre-existing modifications and untracked files; all were preserved.

**Test baseline:** 220 focused tests passed before the lifecycle correction; see `TEST_RESULTS.md`.

**Visual baseline:** operator-supplied screenshots are evidence of the deployed UI they viewed. They are not screenshots of this local checkout; local authenticated browser capture remains unavailable.

## Student pages and routes present in the repository

| Page | Template | Route/workflow | Verified behavior in source |
|---|---|---|---|
| Student Directory | `templates/student_list.html` | `/students` | Search and class/status/gender/category/route/admission-date/placement-year filters; 50-row pages with total count; filter-preserving page links; a full filtered print view; and current-page profile/selection actions. Placement-year search includes historical modern and legacy class allocations and year-specific archived class choices. Gender accepts existing M/F values (including legacy Male/Female); category uses existing Day/Boarding/Transport values. |
| Admission Register | `templates/admission_book.html` | `/students/admission-book` | Search, class/status/admission date range filters, admission date and number columns, profile links, print-only heading/filter summary with generation time, and an A4 landscape table with repeated headers. ISO date/timestamp strings are formatted consistently, meaningful times/offsets are retained, and the one-source colgroup controls print widths. Service uses a dedicated all-record school-scoped query and resolves multiple legacy-current modern allocations to the latest calendar-year placement so a student appears once. Actual browser pagination remains unverified. |
| Parents & Guardians Register | `templates/parents_register.html` | `/students/parents` | Search and registration-date filtering; linked children show admission number, current class when available and active/blocked status, with direct profile links; responsive and print table rules. |
| Student Profile | `templates/student_profile.html` | `/student/<admno>` | Accessible tabs for Overview, Academic, Fee Statement, Uniforms, Subjects and Exams; admin-only Attendance tab matching the existing Attendance report gate. Existing guardian/sibling, allocation, fee/payment, uniform receipt, subject and exam data remain. Attendance displays saved status counts and up to 30 latest records, with optional date range. Uniform tab links to `/issue_uniform?admno=...`. |
| Manual Admission | `templates/student.html` | `/admit` | Direct registration, student/guardian fields, placement and optional transport assignment; transport may invoke Fees invoice service. Numeric generation uses the active school's highest numeric ID, while collision checks remain global under the legacy `studentinfo.AdmNo` primary key; explicit alphanumeric IDs are retained. |
| Edit Student | `templates/edit_student.html` | `/student/<admno>/edit` | Existing student/guardian/class edits. |
| Bulk Admission | `templates/bulk_admit.html` | `/admit/bulk` | CSV upload, preview and final import path. |
| Bulk Import Preview | `templates/bulk_import_preview.html` | Rendered from `/admit/bulk`; final POST `/admit/bulk/process` | Row validation/correction and import actions. |
| Admission Form Print | `templates/print_admission_form.html` | `/print_admission_form/<admno>` | Existing printable admission form, including admission date. |

## Related authoritative modules

- Classes: `blueprints/classes/routes.py`, `services.py`; modern and legacy allocations, subjects and promotion log. Bulk allocation is `/api/class/<class_id>/add-students`; whole-class promotion is `/admin/classes/promote`. Both remain Classes-owned. The `class_allocation` schema has a unique `(student_id, academic_year_id)` key, which constrains same-year transfer history.
- Attendance: `blueprints/attendance/routes.py`, `services.py`; saved student attendance and logs plus school summary report. Admin Student Profiles read saved student records and totals through the same service; non-admin profile requests do not run the query; no attendance writes are performed from the profile.
- Exams: `blueprints/exams/`; marks, assessments, scales, reports and analytics.
- Fees/Finance: `blueprints/fees/`, `blueprints/finance/`; fee ledger, payment, account and sponsorship behavior.
- Uniforms/Inventory: `blueprints/inventory/routes.py`, `services.py`; student issuance page, stock movement and `uniform_receipts`. The initial inventory found the student debit path missing; current local code delegates the debit and ledger charge to `FeesService`, with production reconciliation still pending.
- Transport: `blueprints/transport/`; route assignment and reporting. Student admission/edit/profile consume route information.
- Student master/guardians: `studentinfo`, `parentinfo`; `parentID` links a student to one current guardian reference and can group siblings.

## Source-versus-deployment distinction

The current local branch is `fix/student-profile-tabs` at `9e20eca`; the cached `origin/main` points to `c0d8114`. A previously supplied Render dashboard screenshot showed deployed commit `0af040e`, but this is historical evidence only and does not establish the live revision now. The Admission Book and Uniform fixes described in this inventory are local worktree changes and have not been verified on Render.

## Verified gaps and unresolved checks

- The directory now uses 50-row pages and filtered totals. Its explicit full-filtered print mode is unbounded by design and needs large-register performance/print verification.
- Student status is active/blocked only; no transfer, withdrawal, graduation or clearance workflow was verified.
- The admin-only profile attendance panel is automated-test covered, including non-admin query gating; live report parity, authenticated browser interaction, and safe role-account verification still need operator confirmation.
- No Student-specific document storage/upload/download workflow was found in the inspected code.
- The Parents model does not establish multiple guardian roles per student.
- The current worktree uniform issuance service posts the legacy uniform debit and modern Fees ledger charge through `FeesService` in the existing issuance transaction. Automated posting and rollback coverage exists; live production account mapping, triggers, and exactly-once reconciliation remain unverified.
- Print CSS exists for both registers, but actual local browser print output, role visibility and mobile layouts were not verified.
- The profile and both registers load multiple data sources/result rows. No safe live query/latency measurement was available; the class-scale service caches results by class, so repeated SQL was not verified.

See `STUDENT_MODULE_GAP_ANALYSIS.md` for the categorized evidence matrix and acceptance criteria.
