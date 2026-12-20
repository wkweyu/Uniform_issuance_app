# UI Component Inventory

Complete this inventory before adding shared styles or partials. The initial source scan found multiple page-local styles; this table records the current state as needing detailed component-level verification.

| Component | Existing evidence | Planned action | Status |
|---|---|---|---|
| Page header | Directory, Admission Book, Parents Register, bulk admission, bulk preview, and Edit use `.student-page`, `.student-page-header`, and `.student-page-title`; Profile has its own breadcrumb/action header. | Shared compact title, gutter, and toolbar foundation is applied; Profile header remains a distinct layout and requires rendered review. | **PARTIAL** — source use confirmed; cross-page computed-style and 1366×768 review unavailable in this environment. |
| Buttons | Student templates use `.student-btn` primary, secondary, danger, and compact variants. | Shared sizing, color, focus, and role variants are active through `base.html` on Students blueprint requests. | **PARTIAL** — source/template wiring confirmed; all page states not browser-reviewed. |
| Cards | `.student-card` is used for profile panels, register filters/tables, and admission/edit/import sections. Some page-local utility spacing remains. | Shared border, surface, radius, and shadow tokens provide a common base while preserving page-specific grouping. | **PARTIAL** — active use confirmed; not every card has migrated to header/body subcomponents. |
| Tables | Directory, Admission Book, and Parents Register use `.student-table`; each retains local desktop and print rules. | Shared compact table foundation and mobile labeled-row layout; admission and parent mobile overrides that forced horizontal scrolling were removed in the 2026-12-20 follow-up. | **PARTIAL** — route/render regressions pass; browser layout and print review after the follow-up are unavailable. |
| Badges | `.student-badge` variants are used for Active/Blocked and Attendance states; linked children show status text. | Shared success/warning/danger/neutral appearance is active. Only existing statuses are shown. | **PARTIAL** — source and tests verified; contrast/computed-color review not completed. |
| Forms | Admission, Edit, Bulk Admission and Import Preview use `.student-form`; student controls have shared minimum height, borders, and focus rings. | Shared input/focus foundation is applied; complex field grouping remains page-specific. | **PARTIAL** — route/render regressions pass; all four responsive form layouts not browser-reviewed. |
| Filters/search | Directory, Admission Book, and Parents Register use `.student-control` and explicit GET filter forms. | Common control sizing and explicit submit behavior are present; filter sets remain page-specific. | **PARTIAL** — source and route tests confirm behavior; cross-page visual review is incomplete. |
| Alerts/validation | Shared flash messages and page-level validation states remain in use. | Existing message semantics are preserved; a single reusable Student alert component has not been established. | **PARTIAL** — not fully standardized. |
| Empty states | Each page supplies context-specific empty-state text; `.student-empty-state` provides a shared base in some views. | Context and existing actions are preserved. | **PARTIAL** — visual consistency across all Student pages is not verified. |
| Loading indicators | No complete inventory of page loading states was found. | No new loading behavior introduced. | **NOT VERIFIED** — inspect only if current screens show a loading state. |
| Modals | Usage is not fully inventoried. | No new modal or modal framework introduced. | **NOT VERIFIED**. |

## Activation and regression note — 2026-12-20

`base.html` links `static/css/student-erp.css` when `request.blueprint == 'students'` and adds the `student-module` body class. The checked Directory, Profile, Admission Book and Parents Register templates are rendered by Student blueprint routes and use the shared classes. This proves source wiring, not the deployed stylesheet response or computed browser styles. Local browser automation is unavailable in the current environment. The Admission and Parents mobile table layout now relies on the shared stacked-record rules instead of page-local 1120px/1050px minimum-width overrides; the presentation regression test covers this contract.

Do not create a duplicate component if a suitable existing component or utility pattern can be reused. Record impacted non-Student pages before changing shared code.
