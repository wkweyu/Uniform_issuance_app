# Student Data Privacy Review

This is a product/UI exposure review, not a legal compliance certification. It must be completed against the actual application role behavior before changing what users can see.

## Sensitive data inventory

| Data | Sensitivity for UI review | Current visibility | Modernization rule |
|---|---|---|---|
| Student name and admission number | Medium | Inventory by page and role | Do not broaden existing audience |
| Guardian phone/email | High | Verify from current routes and roles | Preserve current visibility; no new exposure in lists/prints |
| Guardian national ID | High | Verify from current routes and roles | Do not add to new summary cards or exports |
| Student birth certificate number/date of birth | High | Verify current form/profile exposure | Do not broaden visibility |
| Fee balances and payment history | High | Profile currently renders summaries/history for logged-in users; verify full role policy | Preserve existing access only; do not add calculations |
| Medical/special-needs information | Very high | No source confirmed in current profile load | Do not add or expose in this UI scope |

## Review requirements

- Record actual roles and current access behavior; do not infer from role names.
- Check whether a redesigned table, responsive card, print view, tooltip, or client-side DOM exposes extra information.
- Do not use production student/guardian data in screenshots, test fixtures, or documentation.
- Do not put sensitive values in URLs, browser logs, or client-side debug output.
- Any field-visibility or permission change requires separate approval and is outside this plan.

## Sign-off

- Reviewer: TBD
- Role checks completed: PENDING
- Findings: PENDING
