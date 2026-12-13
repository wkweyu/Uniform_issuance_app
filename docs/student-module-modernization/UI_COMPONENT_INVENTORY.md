# UI Component Inventory

Complete this inventory before adding shared styles or partials. The initial source scan found multiple page-local styles; this table records the current state as needing detailed component-level verification.

| Component | Existing evidence | Planned action | Status |
|---|---|---|---|
| Page header | Each student template defines its own title/action layout | Inventory and standardize Student-scoped header pattern | Pending detailed inventory |
| Buttons | Utility classes vary across student templates | Standardize primary/secondary/danger treatments without changing action behavior | Pending |
| Cards | Profile and forms use different rounded/shadow/border patterns | Reuse compact card style where appropriate | Pending |
| Tables | Directory, admission, and parents templates define different local styles | Standardize header/row/spacing; preserve columns and print behavior | Pending |
| Badges | Status and category treatments vary | Standardize only existing supported statuses | Pending |
| Forms | Admission/edit/import have different spacing and section layouts | Normalize spacing and focus/validation presentation; preserve fields | Pending |
| Filters/search | Page-specific arrangements and labels | Inventory exact behavior, then align presentation | Pending |
| Alerts/validation | Shared flash messages plus page-level messages | Preserve semantics and improve consistency | Pending |
| Empty states | Page-specific text and formatting | Standardize wording/style without inventing data | Pending |
| Loading indicators | No complete inventory yet | Verify before adding; do not add unnecessary JS | Pending |
| Modals | Usage not fully inventoried | Reuse existing patterns only | Pending |

Do not create a duplicate component if a suitable existing component or utility pattern can be reused. Record impacted non-Student pages before changing shared code.
