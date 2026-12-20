# Screenshot Guide

## Required viewport sizes

- Desktop: 1366×768 and 1920×1080.
- Tablet: 768×1024.
- Mobile: 390×844.

## Comparison rules

- Capture the same page, state, viewport, and equivalent sanitized data before and after.
- Hide browser personal information and avoid production student/guardian records.
- Capture the initial viewport and any lower section needed to demonstrate preserved content.
- Use consistent zoom and browser chrome where feasible.
- Store captures under `screenshots/before/` and `screenshots/after/`, grouped by PR/page.
- Record the browser/version and date in the PR notes.

## Required pages

Directory, Admission Register, Parents Register, Student Profile tabs/sections, Admission, Edit, Bulk Upload, and Bulk Preview.

Screenshots demonstrate layout only; functional checks are recorded separately in `TEST_RESULTS.md` and `PRESERVATION_CHECKLIST.md`.

## Captured evidence - 2026-12-17

- Captured the Admission Book and Parents Register before/after from the local Jinja templates with generated, non-personal records. The files are under `screenshots/before/`, `screenshots/after/`, and `screenshots/print/`.
- Output dimensions: 1366x768, 1920x1080, 768x1024, and 390x844. Browser: Microsoft Edge 159.0.4402.55.
- The Admission Book print preview used 500 synthetic students and produced 21 pages before and after. The Parents Register used 1,271 synthetic guardian rows and produced 116 pages before and 80 pages after.
- The capture is a local template-rendering comparison, not an authenticated app session or production-data review. The test browser's CSS viewport did not exactly match its named output dimensions on every capture, so the files establish visual direction only. Verify real viewport breakpoints, horizontal table interaction, filtering, repeated headers, data wrapping, and print page fit in an authenticated safe preview before marking those acceptance items complete.
- The before/after pages use equivalent generated records. Do not use production student or guardian data in committed screenshots.
- The Parents Register after captures were refreshed after correcting the keyword/date grid. At the 1366px output, the search field and date controls now occupy the intended grid widths. The desktop screenshot is visual evidence of that fix; mobile and tablet breakpoints remain unverified until checked at exact CSS viewport sizes.
- Those Parents Register captures predate the new 50-guardian screen pagination and separate full-filtered-result print view. Refresh the screen and print captures before/after in a browser; current screenshot files do not verify the new controls or print handoff.
- The Admission Book now also pages the screen at 50 rows and uses an explicit full-filtered print view. Existing Admission captures/PDFs predate that handoff; refresh the screen and print evidence before/after and verify that printing from page 2 still includes the complete filtered register.

## Mobile register overflow follow-up - 2026-12-17

- The original captures had 390px output dimensions but a 500px CSS viewport, so they did not verify the 390px breakpoint. A later isolated synthetic-data Edge capture used an exact 390x844 CSS viewport. Both register documents measured 390px wide with no document-level horizontal overflow; the tables remained inside their own horizontal scroll regions. The refreshed captures are `screenshots/after/admission-register/390x844.png` and `screenshots/after/parents-register/390x844.png`.
- At the exact viewport, keyboard arrow scrolling initially failed in the Admission Book because generic mobile rules converted its table to block rows. The Admission template now explicitly restores table layout in its mobile media rule. On 2026-12-17, an isolated Edge 159.0.4402.55 run loaded current shared and page CSS with synthetic table rows at a 390px CSS viewport. Both documents stayed 390px wide; after 100 ArrowRight key presses, Admission reached its 756px maximum scroll offset (1,120px table / 364px region) and Parents reached its 686px maximum (1,050px table / 364px region). Four focused template/route regression checks also passed.
- Touch scrolling has not been manually verified. The exact-viewport interaction check used synthetic data and extracted current template CSS; it does not verify authenticated behavior, actual device touch behavior, or production records. Mobile acceptance remains open until those checks are completed.

## Pagination capture follow-up - 2026-12-17

- Rendered the current `parents_register.html` through the local Flask app with synthetic guardian/student data and a page-two result (50 rows out of 1,271). No production records were used.
- Headless capture was attempted with Edge 159.0.4402.55 and Chrome using isolated temporary profiles. Both browser processes failed during startup with Windows `Access is denied` errors on Crashpad/Mojo IPC channels; no refreshed screenshot or PDF was produced.
- The existing `screenshots/after/parents-register/` images and print PDF predate pagination. They must not be treated as evidence for the new page controls or full-filtered print handoff. Browser acceptance remains pending.

## Current register print CSS check - 2026-12-17

- Generated fresh synthetic PDFs using the current shared Student ERP stylesheet and the current Admission Book and Parents Register inline styles, with 500 admission rows and 1,271 guardian rows. The captured artifacts are under `screenshots/print/current-css-check/`.
- Edge 159.0.4402.55 produced A4 landscape pages (PDF media box 841.92 × 594.96 points): 21 pages for Admission and 56 pages for Parents. The table header-group and row-break rules come from the current page CSS.
- This is an isolated CSS/table rendering check; the HTML fixture uses synthetic rows and template CSS, not authenticated Flask route output. The PDF viewer first-page capture failed to launch because Edge reported a Windows Mojo IPC access-denied error. Human review of actual rendered print pages, filtered route results, repeated headers and column readability remains open.

## Mobile overflow verification attempt - 2026-12-17

- Rendered both current register templates through a temporary local Flask route populated only with synthetic learner and guardian records. No application or production database data was used by the capture route.
- Attempted a 390px headless Chrome screenshot. Chrome exited before rendering because Windows denied Crashpad/Mojo IPC startup (`Access is denied`); no new screenshot was produced. The temporary route helper and capture directory were removed afterward.
- Mobile visual acceptance remains open. Use a browser/runtime that can launch in this environment, or capture from an authenticated safe preview after the mobile CSS change is available there. Verify document-level overflow and table-region touch/keyboard scrolling at an exact 390px CSS viewport.
- A local print-render fallback was also checked; WeasyPrint cannot initialize because the required native Pango/GObject library is unavailable. Existing print PDFs predate the pagination/print-handoff changes and remain insufficient evidence for current print acceptance. The later exact-viewport Edge check above supersedes the earlier statement that no mobile screenshots could be produced; print verification remains pending.
