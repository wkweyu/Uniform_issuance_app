# Student Module Data Display Rules

These rules govern presentation only. They do not authorize data cleanup, changed calculations, or schema changes.

## Missing values

- Do not show technical placeholders such as `NULL` or a raw empty value.
- Use context-aware labels such as “Not recorded,” “Not assigned,” “No guardian information,” or “No transport route” only when the source is actually missing.
- A numeric `0` is a real value unless the field’s documented semantics prove otherwise. Never convert it automatically to “Not recorded.”
- Do not infer a status from a blank value or from unrelated fields, except for the verified legacy binary `studentinfo.blocked` contract described below.
- For `studentinfo.blocked`, reuse the current lifecycle service semantics across the profile, Directory, Admission Book, Data Quality report, and linked-child presentation: `YES`/`1`/`TRUE` means Blocked; `NO`/`0`/`FALSE` and legacy empty values mean Active. Unknown non-empty values remain visible as stored and are excluded from both Active and Blocked filters for review. This exception applies only to this binary field; it does not define other lifecycle, finance, attendance, or discipline statuses.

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

## Attendance

- Use only saved attendance rows from the Attendance module as the source for status totals and history.
- Do not infer that a date without a saved row was present, absent, or otherwise recorded.
- Apply date-range bounds inclusively and label the selected range clearly.
- Preserve the source status and remarks; do not recalculate attendance percentages in the profile.

## Student and guardian information

- Do not fabricate age, gender, class, guardian, route, or status values.
- Avoid exposing more sensitive information than the current role/permission behavior.
- Use sanitized records for screenshot evidence.
- A repeated, non-placeholder birth-certificate number is only a possible duplicate candidate. Show its group size and up to five admission-number links so an authorized administrator can compare records; never auto-merge, overwrite, or claim identity fraud from this match alone.

## Unknown semantics

If the meaning of a value is unclear, preserve its current display or flag it for product/data review. Do not guess.
