# Current Student Module File Map

Captured from the working tree on 2026-12-14 and amended for the authorized functional modernization. Recheck paths and routes before each change; implementation authority is governed by the current change boundary in `README.md`.

## Templates

### In-scope UI

- `templates/student_data_quality.html` — admin-only, read-only list of records missing fields required by the current admission/edit forms.

- `templates/student_list.html` — directory.
- `templates/admission_book.html` — admission register.
- `templates/parents_register.html` — parents/guardians register, bounded 50-guardian screen pages, filter-preserving navigation and explicit full-filtered-result print view.
- `templates/student_profile.html` — student profile workspace.
- `templates/student.html` — manual admission form.
- `templates/edit_student.html` — edit form.
- `templates/bulk_admit.html` — CSV upload.
- `templates/bulk_import_preview.html` — CSV validation preview.

### Related; inspect before changing

- `templates/print_admission_form.html` — printable admission record.
- `templates/student_statement_summary.html` — student statement summary; route/use should be verified.
- `templates/student_subjects_select.html` — related subject enrollment UI.
- `templates/studentt_profile.html` — apparent duplicate; route/use unknown, preserve.
- `templates/base.html` — shared shell and school logo rendering. Any change here may affect the whole application; limit to an approved asset-reference fix and do not redesign global navigation.

## Backend map

- `blueprints/students/routes.py` — Student blueprint routes and template rendering; preserve existing URLs and access policy.
- `blueprints/students/services.py` — Student queries and operations; use owning services and tenant scope for each read/write.
- `blueprints/students/__init__.py` — blueprint export.
- `app.py` — blueprint registration and endpoint compatibility helpers.
- `core/permissions.py` — shared login/admin decorators; do not change.
- `core/tenancy.py` — school context; do not change.

## Verified Student blueprint routes

### Page and form routes

- `/admit` — `students.admit_student` (GET/POST; admin-required).
- `/admit/bulk` — `students.bulk_admit_students` (GET/POST; admin-required).
- `/admit/bulk/process` — `students.finalize_bulk_import` (POST; admin-required).
- `/students` — `students.students_list` (GET; login-required).
- `/students/data-quality` — `students.student_data_quality` (GET; admin-required; read-only and paginated).
- `/students/admission-book` — `students.admission_book` (GET; login-required).
- `/students/parents` — `students.parents_list` (GET; login-required).
- `/student/<admno>` — `students.student_profile` (GET; login-required).
- `/student/<admno>/edit` — `students.edit_student` (GET/POST; admin-required).
- `/student/<admno>/toggle_status` — `students.toggle_student_status` (POST; admin-required).
- `/student/<admno>/statement` — `students.student_fee_statement` (GET; login-required).
- `/print_admission_form/<admno>` — printable admission form (verify decorator and endpoint before use).

### API and related workflow routes

- `/api/check_admno`
- `/api/search_students`
- `/api/detect-siblings`
- `/api/search_parents`
- `/api/search_students_fees`
- `/admin/student_subjects_select`
- `/admin/student/subjects/select`
- `/admin/student/<student_id>/subjects`
- `/api/class/<class_id>/add-students`
- `/admin/get-students-by-class` — Classes-owned, admin-only current roster for selective progression.
- `/api/student/<allocation_id>/subjects`
- `/api/student/subjects/update`
- `/api/class/remove-student/<allocation_id>`

Do not rename or alter these routes in the modernization.

## Related owner-module workflows

- `blueprints/classes/routes.py`, `blueprints/classes/services.py` and `templates/promote_students.html` own academic-year placement, subject enrollment, bulk allocation and progression. `/admin/classes/promote` retains whole-class promotion as the default and supports selected learners plus explicit promotion/repetition; the service validates repetitions against configured class name/group. `/admin/get-students-by-class` supplies the admin-only roster. Preserve existing promotion/allocation URLs and the `/admin/get-classes-by-year` contract.
- `class_allocation` and `classallocation` are the modern and legacy placement records. The modern schema has one allocation row per student and academic year; same-year class/stream movement therefore cannot retain multiple placement events without an approved additive history design.

## Tests and existing evidence

- `tests/test_students.py` exists and contains StudentService tests.
- `tests/test_blueprint_route_integration.py` verifies route mappings, including alphanumeric admission numbers.
- Additional student-related coverage may exist in other test files; identify it before each implementation slice.
- `docs/STUDENT_MODULE_REGRESSION_BASELINE.md` is a historical document with discrepancies; see `BASELINE_INVENTORY.md`.

## Assets

- `static/images/skooltrackpro-logo.webp` is present in the working tree.
- `static/images/skooltrackpro-favicon.png` is present in the working tree.
- These assets are currently untracked according to the initial Git status. Their provenance/ownership must be preserved; this modernization must not stage or commit them incidentally.
- Confirm the school-specific logo behavior separately from the product brand logo. Do not replace tenant school branding without an approved fallback rule.
