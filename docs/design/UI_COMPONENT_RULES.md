# UI Component Rules

Use consistent components across the Student module. Inventory existing patterns in `docs/student-module-modernization/UI_COMPONENT_INVENTORY.md` before adding new CSS or partials.

## Page header

Use a compact title, optional short operational description, and existing page actions grouped consistently. Do not add marketing copy.

## Actions

- Primary: create, save, submit, or the main task already supported by the page.
- Secondary: print, view, cancel, or other existing supporting actions.
- Danger: existing destructive or status-changing action, with clear label and current confirmation behavior preserved.

Do not add Export, Transfer, Promote, ID Card, or Message actions unless the existing workflow already exists and is approved for this page.

## Cards and badges

- Cards should group related record information, not decorate empty space.
- Badges use consistent shape and color for existing statuses only.
- Do not imply new lifecycle or fee states.

## Tables and filters

- Use consistent headers, row spacing, labels, focus states, and empty states.
- Preserve every existing column and action.
- Keep search/filter behavior and query parameters unchanged.

## Forms and feedback

- Keep labels visible and associate them with controls.
- Preserve required markers, validation, CSRF fields, and existing submission behavior.
- Use consistent error/success presentation without changing message semantics.

Avoid giant cards, excessive shadows, and dashboard-style decoration without operational value.
