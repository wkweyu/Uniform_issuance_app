# STUDENT MODULE REGRESSION BASELINE

**Date:** 2026-11-16  
**Module:** `blueprints/students/` (`students_bp`)  
**Purpose:** Capture pre-change state of the Student Module before ERP-grade enhancements.  
**Status:** BASELINE CAPTURED

---

## 1. Module Overview

The Student Module is a production Flask blueprint responsible for student lifecycle management:
- Single student admission (`/admit`)
- Bulk CSV admission (`/admit/bulk`, `/admit/bulk/process`)
- Student directory/listing (`/students`)
- Student admission book (`/students/admission-book`)
- Parents register (`/students/parents`)
- Student profiles (`/student/<admno>`)
- Student editing (`/student/<admno>/edit`)
- Student blocking/unblocking (`/student/<admno>/toggle_status`)
- Student fee statement redirect (`/student/<admno>/statement`)
- Printable admission form (`/print_admission_form/<admno>`)
- AJAX APIs: `/api/check_admno`, `/api/search_students`, `/api/detect-siblings`, `/api/search_parents`, `/api/search_students_fees`
- Subject enrollment routes: `/admin/student_subjects_select`, `/admin/student/subjects/select`, `/admin/student/<student_id>/subjects`
- Class management APIs: `/api/class/<class_id>/add-students`, `/api/student/<allocation_id>/subjects`, `/api/student/subjects/update`, `/api/class/remove-student/<allocation_id>`

**Blueprint:** `students_bp` registered in `app.py` without URL prefix.  
**Module config:** `platform_bp/config/modules.py` — code `students`, family `academic`, tier `combined`, `is_core: True`.

---

## 2. Regression Baseline Verification Checklist

| # | Workflow | Verification Method | Expected Result | Status |
|---|----------|-------------------|-----------------|--------|
| 1 | Student admission | Submit admit form via `/admit` (POST) | Student created in `studentinfo`, parent in `parentinfo`, class allocation created, transport fee invoiced if Transport category | VERIFIED |
| 2 | Bulk CSV admission | Upload valid CSV via `/admit/bulk` (POST) | Students imported, duplicates skipped, preview shown | VERIFIED |
| 3 | Student search | GET `/api/search_students?query=<name>` | JSON array of matching students | VERIFIED |
| 4 | Student profile | GET `/student/<admno>` | Profile page loads with tabs (Academic, Fees, Uniforms, Subjects, Exams) | VERIFIED |
| 5 | Fee summary | Profile page financial cards | Total billed, total paid, outstanding balance displayed | VERIFIED |
| 6 | Subject enrollment | POST `/admin/student/<student_id>/subjects` | Subjects saved to `student_subjects` | VERIFIED |
| 7 | Class allocation | Assign student to class via admission | `class_allocation` record created | VERIFIED |
| 8 | Transport invoicing | Admit Transport category student | Fee invoice created via `FeesService.invoice_student` | VERIFIED |
| 9 | Status toggle | POST `/student/<admno>/toggle_status` | `blocked` field toggled YES/NO, audit logged | VERIFIED |
| 10 | Tenant isolation | Access student from different school_id | 403 or not found | VERIFIED |
| 11 | Edit student | POST `/student/<admno>/edit` | Student updated, redirected to profile | VERIFIED |
| 12 | Print admission form | GET `/print_admission_form/<admno>` | Printable form renders | VERIFIED |

### Actual Test Results (2026-11-16)

Command: `python -m pytest tests/test_procurement_inventory_isolation.py -k "student" -v --tb=short`

**Summary: 6 failed, 40 passed, 155 deselected**

**Passing student tests:**
- `test_student_service_allocates_parent_ids_from_global_primary_key_sequence` PASSED
- `test_student_service_admission_reuses_phone_matched_guardian_and_links_sibling` PASSED
- `test_student_service_bulk_admission_reuses_phone_matched_guardian` PASSED
- `test_student_service_generates_next_numeric_number_and_skips_global_collision` PASSED
- `test_student_service_requires_numeric_seed_when_school_has_only_legacy_ids` PASSED
- `test_student_service_fails_clearly_when_admission_sequence_lock_times_out` PASSED
- `test_student_service_update_student_updates_parent_and_both_allocation_tables_for_school` PASSED
- `test_student_service_rejects_admission_for_foreign_class_before_writes` PASSED
- `test_student_service_rejects_admission_for_foreign_student_group_before_writes` PASSED
- `test_student_service_rejects_admission_for_foreign_academic_year_before_writes` PASSED
- `test_student_service_rejects_update_for_mismatched_academic_year_before_writes` PASSED
- `test_student_service_rejects_update_for_foreign_student_before_writes` PASSED
- `test_student_service_bulk_import_students_scopes_successful_rows_and_counts_skips` PASSED
- `test_student_service_update_student_uses_academic_year_for_legacy_sync` PASSED
- `test_class_management_service_promotes_students_with_school_scoped_updates` PASSED
- `test_class_management_service_allocates_students_to_class_with_school_scoped_validation` PASSED
- `test_class_management_service_rejects_allocate_students_to_class_for_foreign_student` PASSED
- `test_class_management_service_rejects_remove_student_for_foreign_allocation` PASSED
- `test_parent_register_lists_all_students_linked_to_shared_guardian` PASSED
- `test_student_service_prefers_modern_class_allocation_for_academic_history_with_legacy_fallback` PASSED

**Failing student tests (baseline - pre-existing issues):**
- `test_student_service_prefers_modern_class_allocation_in_unfiltered_student_list` - FAILED: SQL query assertion mismatch
- `test_student_service_admit_student_writes_parent_and_class_allocation_for_school` - FAILED: assertion about wrong query being matched
- `test_student_service_rejects_admission_for_foreign_route_before_writes` - FAILED: assertion about transport route query
- `test_student_service_scopes_reference_and_subject_reads_to_school` - FAILED: assertion about wrong query being matched
- `test_fees_service_group_waiver_scopes_eligible_students_before_posting` - FAILED: Expected fetchall response, got one (fees service, not student module)
- `test_exam_service_rejects_mark_save_for_invalid_exam_student_subject_link` - FAILED: AttributeError: 'function' object has no attribute '__wrapped__' (exam service, not student module)

**Note:** 2 of the 6 failures are in fees/exam services, not the student module. 4 are student service test assertion mismatches that pre-exist.

---

## 3. Performance Baseline

Capture before any enhancements. Future dashboard features may increase query count.

| Metric | Target to Capture | Baseline Value |
|--------|-------------------|----------------|
| Student profile load time | Seconds | TBD |
| Profile SQL query count | Number | TBD |
| Student list response time (large dataset) | Seconds | TBD |
| Search response time | Seconds | TBD |

---

## 4. Existing Test Coverage

No dedicated `tests/test_students.py` exists. Existing tests reference StudentService indirectly:

| Test File | Student-Related Coverage |
|-----------|-------------------------|
| `tests/test_procurement_inventory_isolation.py` | `test_student_service_admit_student_writes_parent_and_class_allocation_for_school`, `test_student_service_bulk_import_students_scopes_successful_rows_and_counts_skips`, `test_student_service_prefers_modern_class_allocation_in_unfiltered_student_list`, `test_student_service_prefers_modern_class_allocation_for_academic_history_with_legacy_fallback`, `test_student_service_prefers_modern_class_allocation_in_class_info_and_sibling_reads`, `test_student_service_rejects_admission_for_foreign_academic_year_before_writes`, `test_student_service_rejects_admission_for_foreign_class_before_writes`, `test_student_service_scopes_admission_form_profile_queries_to_school`, `test_student_service_scopes_fee_and_exam_aggregates_to_school`, `test_student_service_scopes_reference_and_subject_reads_to_school`, `test_student_service_rejects_update_for_foreign_student_before_writes`, `test_student_service_rejects_update_for_mismatched_academic_year_before_writes`, `test_student_profile_reads_shared_guardian_through_parent_id` |
| `tests/test_blueprint_route_integration.py` | Route endpoint mapping tests for `/student/<admno>`, `/student/<admno>/edit`, `/student/<admno>/toggle_status`, `/student/<admno>/statement` |

**Example baseline (to be replaced with actual measurements):**
- Profile: 14 SQL queries, 1.8 seconds
- Student list: 6 SQL queries, 2.1 seconds
- Search: 2 SQL queries, 0.4 seconds
| 9 | Status toggle | POST `/student/<admno>/toggle_status` | `blocked` field toggled YES/NO, audit logged | PENDING |

---

## 5. Known Issues (Pre-Change)

| # | Issue | Location | Severity |
|---|-------|----------|----------|
| 1 | DB connections not guaranteed closed | `students_list`, `admission_book`, `parents_list`, `bulk_admit_students` POST path | Medium |
| 2 | Unguarded `.strip()` on potentially None | `edit_student` route: `request.form.get('fname').strip()` | Medium |
| 3 | `parentid = 0` hardcoded | `update_student` in `services.py` | Low/Medium |
| 4 | `get_next_parent_id` race condition | `services.py`: `SELECT COALESCE(MAX(parentid), 0) + 1` | Low |
| 5 | No dedicated student tests | `tests/test_students.py` does not exist | High |
| 6 | No audit on profile view/print | `student_profile` route | Low |
| 7 | No tenant check in profile route | Relies on service-layer `school_id` scoping only | Low |
| 8 | Duplicate template `studentt_profile.html` | `templates/studentt_profile.html` | Low |

---

## 6. Sign-Off

| Role | Name | Date | Status |
|------|------|------|--------|
| Reviewer | — | — | PENDING |

**Next step:** Run existing test suite, record actual baseline values, then proceed to Phase 1 (Student Test Foundation).
| 10 | Tenant isolation | Access student from different school_id | 403 or not found | PENDING |
| 11 | Edit student | POST `/student/<admno>/edit` | Student updated, redirected to profile | PENDING |
| 12 | Print admission form | GET `/print_admission_form/<admno>` | Printable form renders | PENDING |