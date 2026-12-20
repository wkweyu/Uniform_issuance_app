# Student Lifecycle Evidence Map

This map reflects workflows confirmed in the current repository. It does not create statuses or claim that an unimplemented workflow exists.

```text
Admission → Active / Blocked ↔ Class placement and promotion
                         └── Transfer / withdrawal / graduation: no current Student workflow verified
```

| Stage/workflow | Evidence | Current behavior | Modernization status |
|---|---|---|---|
| Admission | `/admit`, `/admit/bulk`, `StudentService.admit_student`, `bulk_import_students` | Direct admission and CSV preview/finalization; assigns initial class and can invoice transport. | Preserve existing direct admission and validation. |
| Active / blocked | `studentinfo.blocked`; admin-only `/student/<admno>/toggle_status`; `StudentService.toggle_status`; additive migration 081 | Current binary flag remains authoritative. The service recognizes `YES`/`1`/`TRUE` as Blocked and `NO`/`0`/`FALSE`/legacy empty values as Active. Profile, Directory, Admission Book and linked-child labels/filters now share this mapping; unknown non-empty values remain visible for review. Local transitions require a reason and atomically record previous/new state, officer, school and effective time; profile history is admin-only. No legacy transition rows are fabricated. | Implemented locally; migration 081 and focused tests are present. Database migration and live role/transition verification are pending. |
| Class placement and history | `class_allocation`, legacy `classallocation`, `get_student_academic_history`, edit/admission services | Current placement and both modern/legacy historical allocations are presented. | Preserve both storage paths and avoid inferring missing history. |
| Promotion / repetition | `/admin/classes/promote`, `/admin/get-students-by-class`, `ClassManagementService.promote_students`, `class_promotion_log` | Whole-class promotion remains the default; admins can select current learners and explicitly choose promotion or repetition. Repetition requires the same configured class name and class-group code in the next academic year. The existing transaction and promotion log are reused; repetition is labeled in the log notes. | Implemented locally in the existing Classes workflow with no schema change. Promotion reversal is not verified. Browser acceptance and production concurrency checks remain pending. |
| Transfer / withdrawal / leaving certificate | Repository scan of Student and related module routes/services; legacy SQL snapshot contains `studentinfo.transfered` (`VARCHAR(128)`) | No complete student movement/exit workflow confirmed. The legacy field is not read or written by current Student routes/services, and its value semantics are unknown. | Gap; do not interpret existing values as a lifecycle status. Define business approvals, finance/academic effects and records before implementation. |
| Graduation / alumni archive | Same scan | No complete workflow confirmed. | Gap; do not treat blocked status as graduation or archive. |

No applicant pipeline, suspension/temporary-inactive status, transfer, withdrawal, graduation or archived state is inferred from `blocked`. A broader lifecycle model requires requirements and history semantics before any schema change.
