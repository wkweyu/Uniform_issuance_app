# Performance Checklist

Presentation-only changes should preserve existing queries. A separately verified integration may add bounded, school-scoped reads from the existing owner service; document the query delta and avoid new APIs, duplicate calculations, or unnecessary client-side work.

## Student Directory

- [ ] Compare before/after load behavior using the same safe dataset/environment.
- [ ] Confirm no additional requests or client-side polling were added.
- [ ] Confirm long names and rows do not trigger expensive layout/animation behavior.
- [ ] Verify 50-row filtered pages and the explicit full-filtered print result; measure the print query and output for large registers.

## Admission Book

- [x] Screen requests return at most 50 school-scoped rows; the count and page query reuse the same admission, class, status, and keyword filters.
- [x] The explicit full-filtered print view returns every matching admission record independently of the current screen page.
- [ ] Compare count/page query plans and response time on representative MariaDB data; the correlated allocation selection and count join have not been measured.
- [ ] Verify large filtered print jobs, browser memory, pagination, and repeated table headers in a real browser.

## Student Profile

- [ ] Compare before/after load behavior for the same test student.
- [ ] Review the two school-scoped Attendance reads added to admin profile renders; inspect query plans and compare query count/load behavior against the existing profile baseline.
- [ ] Confirm no new network requests or client-side polling are introduced.
- [ ] Reuse already-rendered values; do not duplicate financial/exam calculations.
- [x] Profile exam summaries are aggregated once by `StudentService.get_exam_summaries`; the route reuses each summary's SQL mean mark. `ExamManagementService` caches class grading-scale IDs and grading details by key, so iterating the summaries does not issue one grading query per exam (source trace; live query count/timing remains unmeasured).
- [ ] Check long fee histories and subjects remain usable without excessive DOM decoration.

## Student Data Quality

- [x] The route requests 50 rows, the service bounds page size and clamps the requested page, and rendered Previous/Next links retain keyword and issue filters (service and route/render regressions).
- [ ] Compare the count and row query behavior on a safe representative dataset; inspect allocation lookup plans before release.
- [ ] Record timings if measured; current query-plan and latency measurements are pending.

## Parents Register

- [x] Normal screen retrieval is capped at 50 guardian groups; filter and page SQL are school-scoped, and child details are fetched only for page IDs.
- [x] The service uses five queries per normal screen page (two existing schema probes, a count, page IDs, and page details); explicit full-result printing uses four queries and has no row limit.
- [ ] Compare query plans and response time on a safe MariaDB dataset with representative guardian/child counts; no latency improvement is claimed from the row bound alone.
- [ ] Verify large filtered print jobs and browser memory use; full-register printing intentionally remains complete.

## Class Promotion

- [x] The roster is requested only when an administrator chooses selected-student mode; the list query is school/class scoped and has no polling or per-student query loop.
- [ ] Measure roster query latency and browser rendering with a safe large class; timings are not measured.

## Assets and CSS

- [ ] Reuse existing assets where possible.
- [ ] Avoid adding large images/fonts or unnecessary animation libraries.
- [ ] Ensure shared CSS does not cause repeated layout shifts.

Record actual timings and methods if reliably measurable. Otherwise record “not measured”; do not use sample figures as measured baselines.
