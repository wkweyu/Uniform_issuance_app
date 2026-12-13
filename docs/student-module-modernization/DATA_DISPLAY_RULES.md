# Student Module Data Display Rules

These rules govern presentation only. They do not authorize data cleanup, changed calculations, or schema changes.

## Missing values

- Do not show technical placeholders such as `NULL` or a raw empty value.
- Use context-aware labels such as “Not recorded,” “Not assigned,” “No guardian information,” or “No transport route” only when the source is actually missing.
- A numeric `0` is a real value unless the field’s documented semantics prove otherwise. Never convert it automatically to “Not recorded.”
- Do not infer a status from a blank value or from unrelated fields.

## Dates

- Preferred display format: `DD MMM YYYY`, for example `12 Jan 2026`.
- Do not display raw timestamps such as `2026-01-12 00:00:00` in user-facing labels.
- Preserve the stored date/time and timezone semantics; this rule changes formatting only.
- If a timestamp includes meaningful time, retain it in an appropriate consistent format rather than dropping information.

## Names

- Preserve stored capitalization and spelling.
- Do not normalize or update database names as part of a visual redesign.
- Wrap or truncate only with an accessible way to inspect the complete name.

## Financial data

- Display existing balances, invoices, payments, waivers, and statements as supplied by the existing application logic.
- Do not calculate new totals or balances in templates or browser JavaScript.
- Do not introduce new financial statuses such as “Fees Due” or “Balance Cleared” without approved business rules and existing authoritative data.
- Keep currency labels and precision consistent with current financial screens.

## Student and guardian information

- Do not fabricate age, gender, class, guardian, route, or status values.
- Avoid exposing more sensitive information than the current role/permission behavior.
- Use sanitized records for screenshot evidence.

## Unknown semantics

If the meaning of a value is unclear, preserve its current display or flag it for product/data review. Do not guess.
