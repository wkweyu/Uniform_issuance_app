# Student Lifecycle Evidence Map

This map reflects workflows confirmed in the current repository. It does not create statuses or claim that an unimplemented workflow exists.

```text
Admission → Active / Blocked ↔ Class placement and promotion
                         └── Transfer / withdrawal / graduation: no current Student workflow verified
```

| Stage/workflow | Evidence | Current behavior | Modernization status |
|---|---|---|---|
| Admission | `/admit`, `/admit/bulk`, `StudentService.admit_student`, `bulk_import_students` | Direct admission and CSV preview/finalization; assigns initial class and can invoice transport. | Preserve existing direct admission and validation. |
| Active / blocked | `studentinfo.blocked`; admin-only `/student/<admno>/toggle_status`; `StudentService.toggle_status`; additive migration 081 | Current binary flag remains authoritative. Legacy `NULL` rows display as active and the next action blocks them. Local implementation requires a reason and atomically records previous/new state, officer, school and effective time; the profile history is admin-only. No legacy transition rows are fabricated. | Implemented locally; migration 081 and focused tests are present. Database migration and live role/transition verification are pending. |
| Class placement and history | `class_allocation`, legacy `classallocation`, `get_student_academic_history`, edit/admission services | Current placement and both modern/legacy historical allocations are presented. | Preserve both storage paths and avoid inferring missing history. |
| Promotion | `/admin/classes/promote`, `ClassManagementService.promote_students`, `class_promotion_log` | Batch class movement and a promotion record exist in Classes. | Reuse the Classes workflow; do not duplicate promotion in Students. |
| Transfer / withdrawal / leaving certificate | Repository scan of Student and related module routes/services | No complete student movement/exit workflow confirmed. | Gap; define business approvals, finance/academic effects and records before implementation. |
| Graduation / alumni archive | Same scan | No complete workflow confirmed. | Gap; do not treat blocked status as graduation or archive. |

No applicant pipeline, suspension/temporary-inactive status, transfer, withdrawal, graduation or archived state is inferred from `blocked`. A broader lifecycle model requires requirements and history semantics before any schema change.
