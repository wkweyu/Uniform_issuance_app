# Role-Based UI Checklist

UI changes must not expose additional actions or data. This checklist validates existing behavior only; it does not authorize permission changes.

| Role/access profile | What to verify | Result |
|---|---|---|
| School administrator | Existing admission/edit/status and other authorized actions remain available; whole-class and selected-student promotion stay admin-only | Automated selected-roster route denial for non-admin; authenticated browser check of the promotion UI remains pending |
| Logged-in non-admin staff | Existing view access and absence of admin-only actions remain unchanged | PENDING; confirm applicable role in app |
| Teacher | Student visibility follows current application rules; no new sensitive fields/actions | PENDING; role mapping to be verified |
| Accountant/finance staff | Fee summary/history/tab/action/print appear only with the existing Fees module grant | Automated Students-only route/render and statement-alias denial checks pass; verify safe live roles |
| Non-admin profile access | Attendance panel and data query remain unavailable, matching the existing admin-only Attendance report | Automated route/template check passes; confirm against safe role accounts |
| Non-admin Student Directory access | Data Quality action is hidden and `/students/data-quality` is denied before database access | Automated rendered-link hiding and route denial are covered; safe account/browser confirmation remains pending |
| Student-only profile access | Fees and uniform details/actions follow existing `fees` and `inventory_uniform` grants independently; denied sections are not queried; Edit Profile follows its existing admin route guard | Automated Students-only, Fees-only and Inventory-Uniform-only route/render checks pass; verify with safe live roles |
| Platform administrator | No cross-school student data is exposed by presentation changes | PENDING; safe test process required |

Do not assume role names map directly to permissions. Confirm current decorators/module permissions and test with safe accounts. If an access issue is found, stop that change and request separate authorization for permission work.
