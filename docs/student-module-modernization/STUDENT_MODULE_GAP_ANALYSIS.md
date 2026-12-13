# Student Module ERP Gap Analysis

This is an initial discovery matrix, not a commitment to implement missing features. “Unknown” means the current inventory did not verify the capability across the whole application.

| Capability | Initial evidence | Assessment | Modernization action |
|---|---|---|---|
| Student admission | Manual and bulk Student routes/templates | Existing | Improve presentation only |
| Student directory/search | `/students`, current filters | Existing | Improve presentation; pagination deferred |
| Student profile | `/student/<admno>` with existing sections | Existing | Reorganize current data only |
| Guardian register | `/students/parents` and linked student records | Existing | Improve presentation and preserve privacy |
| Class placement/history | Student service and profile history | Existing | Preserve |
| Promotion | Classes service/routes | Existing outside Student module | Link only if current navigation/workflow already does so; no duplication |
| Transport | Route/category fields and transport integration exist | Partial; verify all workflows | Preserve existing UI behavior |
| Attendance | Separate attendance module exists in repository | Existing elsewhere; Student-profile integration unknown | Do not add profile data in this scope |
| Fees/finance | Existing profile fee summaries/payments and finance modules | Existing | Display current supplied values only |
| Exams/subjects | Existing profile data and exam/subject modules | Existing | Preserve |
| Student documents | No profile document source confirmed | Unknown | Future discovery |
| Medical/welfare | No profile medical data source confirmed | Unknown | Future discovery |
| Discipline/behavior | No profile source confirmed | Unknown | Future discovery |
| Parent communication | No Student profile communication workflow confirmed | Unknown | Future discovery |
| Boarding/hostel | Student category exists; hostel workflow not confirmed | Unknown | Future discovery |
| Transfer/withdrawal/alumni | No Student blueprint route confirmed | Unknown | Future discovery |

Verify each “unknown” with repository-wide route/model inspection before changing its status. No gap listed here authorizes a new workflow during the UI pass.
