# Performance Checklist

Presentation-only changes should preserve existing queries. A separately verified integration may add bounded, school-scoped reads from the existing owner service; document the query delta and avoid new APIs, duplicate calculations, or unnecessary client-side work.

## Student Directory

- [ ] Compare before/after load behavior using the same safe dataset/environment.
- [ ] Confirm no additional requests or client-side polling were added.
- [ ] Confirm long names and rows do not trigger expensive layout/animation behavior.
- [ ] Verify 50-row filtered pages and the explicit full-filtered print result; measure the print query and output for large registers.

## Student Profile

- [ ] Compare before/after load behavior for the same test student.
- [ ] Review the two school-scoped Attendance reads added to admin profile renders; inspect query plans and compare query count/load behavior against the existing profile baseline.
- [ ] Confirm no new network requests or client-side polling are introduced.
- [ ] Reuse already-rendered values; do not duplicate financial/exam calculations.
- [ ] Check long fee histories and subjects remain usable without excessive DOM decoration.

## Student Data Quality

- [ ] The page returns at most 50 rows and keeps filters when paging.
- [ ] Compare the count and row query behavior on a safe representative dataset; inspect allocation lookup plans before release.
- [ ] Record timings if measured; current query-plan and latency measurements are pending.

## Assets and CSS

- [ ] Reuse existing assets where possible.
- [ ] Avoid adding large images/fonts or unnecessary animation libraries.
- [ ] Ensure shared CSS does not cause repeated layout shifts.

Record actual timings and methods if reliably measurable. Otherwise record “not measured”; do not use sample figures as measured baselines.
