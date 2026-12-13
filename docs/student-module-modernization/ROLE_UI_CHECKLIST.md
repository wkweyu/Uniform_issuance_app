# Role-Based UI Checklist

UI changes must not expose additional actions or data. This checklist validates existing behavior only; it does not authorize permission changes.

| Role/access profile | What to verify | Result |
|---|---|---|
| School administrator | Existing admission/edit/status and other authorized actions remain available | PENDING |
| Logged-in non-admin staff | Existing view access and absence of admin-only actions remain unchanged | PENDING; confirm applicable role in app |
| Teacher | Student visibility follows current application rules; no new sensitive fields/actions | PENDING; role mapping to be verified |
| Accountant/finance staff | Existing finance visibility and actions remain unchanged; no new fee exposure | PENDING; role mapping to be verified |
| Platform administrator | No cross-school student data is exposed by presentation changes | PENDING; safe test process required |

Do not assume role names map directly to permissions. Confirm current decorators/module permissions and test with safe accounts. If an access issue is found, stop that change and request separate authorization for permission work.
