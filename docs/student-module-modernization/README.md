# Student Module Modernization

## Objective

Modernize the Student module into a consistent, information-dense ERP workspace while preserving current application behavior.

## Guiding principle

This is an ERP modernization, not a feature rewrite. Prefer reorganizing, surfacing, and improving existing information before introducing functionality. Existing workflows should become easier to discover and faster to use rather than being replaced.

## Change authorization boundary

The original modernization is limited to presentation-layer improvements. The user later explicitly approved one scoped exception for admission-register correctness: a dedicated school-scoped read query and its existing-page filter parameters, to meet the admission date/number requirement and remove the shared directory cap. No other backend or schema work is authorized by that exception.

Allowed:

- HTML/Jinja template changes.
- CSS changes.
- Frontend JavaScript required for presentation behavior only.
- Static assets used by the Student module or its shared shell.
- Documentation.

Requires separate approval:

- Python route, controller, or service changes.
- Database queries or model changes.
- Database migrations or schema changes.
- Permission or authentication changes.
- New API endpoints or business workflows.
- Changes to validation or data-submission behavior.

If a UI issue cannot be resolved within this boundary, document it as a limitation or future proposal. Do not widen scope silently.

## Compatibility contract

For the initial modernization, and except for the explicitly approved admission-register read/query correction above:

- Routes, endpoints, and URLs: unchanged.
- Controllers, models, and database schema: unchanged. The admission register service query is the approved exception.
- Permissions, authentication, validation, and submission behavior: unchanged.
- Existing fields, actions, reports, filters, and workflows: preserved.
- No frontend framework is introduced; Jinja remains in use.

## Scope

Included: Student Directory, Admission Register, Parents Register, Student Profile, manual admission, student editing, and bulk import screens.

Excluded: new student lifecycle workflows, data/schema changes, changes to unrelated navigation, and unsupported profile data such as new medical, attendance, discipline, library, document, or communication functionality. The approved register change adds no data model or stored fields.

## Implementation phases

1. Documentation baseline, current file map, and component inventory.
2. Student-scoped design system and shared shell/logo reference review.
3. Student Directory.
4. Admission and Parents registers.
5. Student Profile workspace.
6. Admission, Edit, and Bulk Import presentation.
7. Accessibility, responsive, performance, print, release, and documentation review.

Each phase is a separate reviewable change. Complete its preservation checklist and evidence before starting the next phase.

## Release and ownership

- Responsible developer/reviewer: TBD.
- Release version: TBD.
- Deployment target: Render production service; use a safe preview environment where available.

See the files in this directory for baseline inventory, impact, design decisions, data display, privacy, testing, and release evidence.
