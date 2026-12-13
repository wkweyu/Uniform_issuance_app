# Baseline Inventory

**Captured:** 2026-12-14 (repository/source inventory only)  
**Visual screenshots:** Not captured in this documentation step.  
**Test results:** Not run in this documentation step.

## Pages in scope

| Page | Template | Route | Current behavior to preserve |
|---|---|---|---|
| Student Directory | `templates/student_list.html` | `/students` | Search; class, status, route, admission-date filters; row selection and bulk toolbar; print; links to admission, registers, import, and profiles |
| Admission Register | `templates/admission_book.html` | `/students/admission-book` | Search, print, student profile links, admission data table |
| Parents & Guardians Register | `templates/parents_register.html` | `/students/parents` | Keyword/date filtering, print, guardian/student relationship information |
| Student Profile | `templates/student_profile.html` | `/student/<admno>` | Academic history, fee summary and payments, uniforms, subjects, exam summaries, guardian, siblings, status action and print/edit links |
| Manual Admission | `templates/student.html` | `/admit` | Existing student, placement, guardian, category, and transport inputs and validation |
| Edit Student | `templates/edit_student.html` | `/student/<admno>/edit` | Existing student and guardian edits, class placement, validation and save flow |
| Bulk Admission | `templates/bulk_admit.html` | `/admit/bulk` | CSV upload and preview workflow |
| Bulk Import Preview | `templates/bulk_import_preview.html` | Rendered from `/admit/bulk`; final POST `/admit/bulk/process` | Row validation, preview, corrections/removals, final import |

## Related templates

- `templates/student_statement_summary.html` — inspect usage before styling; do not assume it is part of the profile tab.
- `templates/student_subjects_select.html` — related subject workflow; not part of the initial visual page list unless needed for consistency.
- `templates/studentt_profile.html` — duplicate-looking legacy template; usage is unknown and must be checked before any change. Do not delete it.
- `templates/print_admission_form.html` — printable admission form reached through `/print_admission_form/<admno>`.

## Observed presentation issues

Based on supplied screenshots and source inspection:

- The shared header shows a broken school logo in the supplied pages. `templates/base.html` uses `school.school_logo` as a static path when present; verify the configured path and intended fallback before changing it.
- Global navigation is visually dense and wraps. Its structure is outside this Student-only redesign scope.
- The Student Directory has a fixed-height nested scrolling table and visually crowded columns.
- The Parents Register table can exceed the visible viewport width.
- Student Profile has uneven whitespace and mixed information density.
- Some values appear as `N/A`, dash, `0`, or raw timestamps. Each must be checked against source data before changing its display.
- Page styles and print rules are locally defined and inconsistent.

## Existing directory data behavior

`StudentService.get_students_list` currently applies `LIMIT 500` only when no search or filters are supplied. It does not implement pagination. Do not remove or alter this behavior in a presentation-only change. Record pagination as deferred because solving it requires backend approval.

## Existing data loaded for profile

The profile route currently loads student details, class information/history, uniform history, subjects, sibling details, fee summary, payment history, termly fee statement, and exam summaries. No new data sources should be implied by the UI redesign.

## Source of truth and historical notes

`docs/STUDENT_MODULE_REGRESSION_BASELINE.md` predates this inventory and contains historical claims that conflict with the current tree, including a claim that `tests/test_students.py` does not exist. The current file exists. Treat current source and freshly recorded test evidence as authoritative; do not copy historical verification claims as current results.

## Outstanding baseline work

- Capture before screenshots at the viewports specified in `SCREENSHOT_GUIDE.md` using sanitized/test data.
- Record current relevant test results in `TEST_RESULTS.md` before UI changes.
- Record actual response/query performance only if a safe reproducible method is available; otherwise mark it unavailable rather than inventing measurements.
- Confirm role-specific visibility against existing application permissions and safe test accounts.
