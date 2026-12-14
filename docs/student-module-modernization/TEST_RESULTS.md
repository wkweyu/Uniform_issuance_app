# Test Results

This file records evidence only. Do not mark checks PASS without running them and recording the date, command or manual procedure, environment, and result.

## Baseline

- Date: 2026-12-14
- Test execution in this documentation step: Not run.
- Existing relevant test files confirmed: `tests/test_students.py`, `tests/test_blueprint_route_integration.py`.
- Historical results in `docs/STUDENT_MODULE_REGRESSION_BASELINE.md` are not treated as current results; that document conflicts with the current test tree.

## PR 1 foundation — 2026-12-14

Command:

```text
python -m pytest tests/test_students.py tests/test_blueprint_route_integration.py -q
```

Result: **220 passed** in 72.70 seconds.

Warning: pytest could not write its cache under the pre-existing `.pytest_cache` directory due to Windows access denied. The tests completed successfully; cache permissions were not changed.

Visual verification is still pending. The current foundation adds reusable styles but the page templates have not yet adopted them.

## Student Directory slice — 2026-12-14

Command:

```text
python -m pytest tests/test_students.py tests/test_blueprint_route_integration.py -q
```

Result: **220 passed** in 68.76 seconds.

Additional check: `student_list.html` compiled successfully through the Flask/Jinja environment. `git diff --check` passed for edited tracked templates/config when treating the repository's CRLF line endings as normal; the new CSS whitespace check passed.

Warning: pytest could not write its cache under the pre-existing `.pytest_cache` directory due to Windows access denied. No cache permission change was made.

Manual browser review, role checks, print review, and screenshots remain pending. Automated tests do not prove the visual layout.

## Admission and Parents registers — 2026-12-14

Command:

```text
python -m pytest tests/test_students.py tests/test_blueprint_route_integration.py -q
```

Result: **220 passed** in 50.76 seconds. The same pre-existing pytest cache permission warning occurred.

Additional check: the Flask/Jinja environment compiled `student_list.html`, `admission_book.html`, and `parents_register.html`. CSS whitespace and tracked-file diff checks passed.

Manual mobile, desktop, privacy, and print review remain pending.

## Per-PR evidence template

### PR/page group

| Check | Method/command | Result | Evidence/date |
|---|---|---|---|
| Relevant existing tests | TBD | PENDING | TBD |
| Routes and URLs unchanged | Compare route map | PENDING | TBD |
| Forms/filters/actions preserved | Preservation checklist | PENDING | TBD |
| Desktop viewports | Screenshot/manual review | PENDING | TBD |
| Tablet/mobile | Screenshot/manual review | PENDING | TBD |
| Keyboard/accessibility | Manual review | PENDING | TBD |
| Print | Manual review | PENDING | TBD |
| Role visibility | Safe role test accounts | PENDING | TBD |

Do not disable tests to obtain a green result. Record unrelated baseline failures separately and do not attribute them to the UI change without evidence.

## Student Profile workspace — 2026-12-14

Command: `python -m pytest tests/test_students.py tests/test_blueprint_route_integration.py -q`

Result: **220 passed** in 50.61 seconds. One pre-existing pytest cache permission warning occurred; no permission changes were made.

Jinja compilation: `student_list.html`, `admission_book.html`, `parents_register.html`, and `student_profile.html` compiled successfully through the Flask application environment.

Manual visual, keyboard, role/privacy, responsive, and print validation remain pending.

## Admission, edit, and bulk import screens — 2026-12-14

Command: `python -m pytest tests/test_students.py tests/test_blueprint_route_integration.py -q`

Result: **220 passed** in 52.07 seconds. One pre-existing pytest cache permission warning occurred; no permission changes were made. This run includes the final responsive CSV preview row markup.

Jinja compilation: all eight changed Student templates compiled successfully through the Flask application environment.

Manual form submission, invalid-input, keyboard, responsive, import preview, and role checks remain pending. The automated tests do not replace these operator checks.

## Student modernization follow-up verification — 2026-12-14

Command:

```text
python -m pytest tests/test_students.py tests/test_blueprint_route_integration.py -q
```

Result: **220 passed** in 51.55 seconds. Pytest reported one cache warning because the existing `.pytest_cache` directory is not writable; the test run completed successfully.

The operator has since confirmed that application login works again. This does not substitute for the page-by-page post-deployment checks below. Authenticated browser access was not available in this review, so visual, keyboard, print, role, and performance checks remain pending. The Student screens should be smoke-tested after login and the checklists updated with actual results.

## Profile tab correction — 2026-12-14

- `python -m pytest tests/test_students.py tests/test_blueprint_route_integration.py -q`: **220 passed** in 50.92 seconds; one pre-existing pytest cache permission warning.
- `node --check` on the extracted `student_profile.html` inline script: **passed**.
- `git diff --check -- templates/student_profile.html static/css/student-erp.css`: **passed**.
- Browser click, keyboard, and responsive checks: **PENDING**. No authenticated browser automation is available in this workspace, and the app’s browser interaction cannot be proven by the Python route tests.
