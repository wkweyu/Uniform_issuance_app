# Performance Checklist

The presentation-only boundary forbids database-query changes. A UI improvement must not add API calls, duplicate expensive calculations, or render unnecessary client-side work.

## Student Directory

- [ ] Compare before/after load behavior using the same safe dataset/environment.
- [ ] Confirm no additional requests or client-side polling were added.
- [ ] Confirm long names and rows do not trigger expensive layout/animation behavior.
- [ ] Preserve current result cap/query behavior; pagination is deferred.

## Student Profile

- [ ] Compare before/after load behavior for the same test student.
- [ ] Confirm no new database or network requests are introduced.
- [ ] Reuse already-rendered values; do not duplicate financial/exam calculations.
- [ ] Check long fee histories and subjects remain usable without excessive DOM decoration.

## Assets and CSS

- [ ] Reuse existing assets where possible.
- [ ] Avoid adding large images/fonts or unnecessary animation libraries.
- [ ] Ensure shared CSS does not cause repeated layout shifts.

Record actual timings and methods if reliably measurable. Otherwise record “not measured”; do not use sample figures as measured baselines.
