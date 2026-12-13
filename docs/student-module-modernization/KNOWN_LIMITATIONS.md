# Known Limitations

## Confirmed from initial inventory

- The Student Directory query currently limits unfiltered results to 500 and has no pagination. Fixing completeness/pagination requires backend changes and separate approval.
- The existing directory selection toolbar's “Print Selected” handler calls `window.print()` without filtering the printout to selected rows. This pre-existing behavior was preserved; correcting it would change UI behavior and needs separate review.
- The profile layout can only surface data already loaded by its current route. New attendance, medical, discipline, library, document, dormitory, or communication data is not included without separate authorization.
- A historical regression baseline contains statements that conflict with the current tree, including the presence of `tests/test_students.py`. Refresh evidence before relying on those statements.
- The supplied screenshots show a broken school logo. The shared template reads `school.school_logo`; the cause may be a bad configured static path rather than a missing product logo. Verify the source and fallback before changing it.
- The Git worktree was already dirty at the start of this step, with unrelated tracked changes and untracked files. Keep this modernization isolated and do not stage those changes.

## To be investigated during implementation

- Actual role-to-field visibility, especially guardian IDs, contact data, and finance details.
- Whether all print styles match current statutory/report requirements.
- Browser support/version requirements for Render-hosted use.
- Reliable safe-environment performance measurement method.
- Whether similarly named/legacy templates are still referenced.
