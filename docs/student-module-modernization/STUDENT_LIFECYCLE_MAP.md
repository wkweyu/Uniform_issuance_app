# Student Lifecycle Map

This is a discovery reference. Statuses below reflect only source paths confirmed during the initial inventory; they are not a complete business-process audit.

```text
Admission → Active student → Class promotion/placement → [Transfer?] → [Withdrawal?] → [Alumni/archive?]
```

| Stage/workflow | Initial repository evidence | Status for this project |
|---|---|---|
| Admission | `/admit`, `/admit/bulk`, student service admission methods | Existing; preserve |
| Active/blocked record | `studentinfo.blocked` and `/student/<admno>/toggle_status` | Existing status behavior; do not invent extra states |
| Class placement/history | Student class allocation and academic history | Existing; preserve |
| Promotion | Promotion logic exists in `blueprints/classes/services.py` and Classes routes | Existing outside Student UI; do not duplicate or move |
| Transfer | No Student blueprint transfer route confirmed in this inventory | Unknown pending broader app inspection; future proposal |
| Withdrawal/leaving certificate | No Student blueprint workflow confirmed in this inventory | Unknown pending broader app inspection; future proposal |
| Alumni/archive | No Student blueprint workflow confirmed in this inventory | Unknown pending broader app inspection; future proposal |

No lifecycle status or action is added by the initial Student UI modernization.
