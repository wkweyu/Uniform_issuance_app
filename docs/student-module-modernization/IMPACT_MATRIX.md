# UI Change Impact Matrix

Update this matrix per implementation PR. Planned items are not completed until reviewed and evidenced.

| Area | Before | Planned after | Backend impact | Risk | Status |
|---|---|---|---|---|---|
| Shared shell/logo | Supplied screenshots show broken school-logo image; base template uses `school.school_logo` | Verify path/fallback and make only an approved asset-reference change | None | Low, but shared template affects all modules | Logo investigation pending; not changed |
| Student style foundation | Student templates use page-local styling and shared Tailwind utilities | Add a Student-blueprint-only stylesheet and reusable classes; page adoption is subsequent work | None | Low | Foundation added; visual adoption pending |
| Student Directory | Fixed-height nested table scroll; crowded controls/columns | Compact toolbar; desktop table and labeled tablet/mobile record cards; preserve actions/filters | None; pagination deferred | Low | Implemented locally; manual visual/functional review pending |
| Admission Register | Existing printable table and search | Shared header/filter/table design and labeled record cards at narrow widths | None | Low | Implemented locally; manual review pending |
| Parents Register | Wide table can exceed viewport | Shared header/filter/table design and labeled record cards at narrow widths | None | Low | Implemented locally; privacy/visual review pending |
| Student Profile | Uneven whitespace, oversized identity panel, and unlabelled tab semantics | Compact shared cards, responsive finance tables, accessible keyboard-operable tabs, and consistent missing-value display | None; no new data | Medium | Implemented locally; manual visual/functional/print review pending |
| Admission/Edit | Long, visually dense forms | Compact shared page/card/control styles while preserving field order and validation | None | Low | Implemented locally; manual form/validation review pending |
| Bulk import | Existing upload and preview flow | Shared upload/preview styling; transform editable preview rows to labeled cards on narrow screens | None | Medium: preserve multi-step flow | Implemented locally; manual import/preview review pending |
| Routes/endpoints | Existing | Unchanged | None | None | Boundary |
| Controllers/services/models/schema | Existing | Unchanged | None | None | Boundary |
| Permissions/authentication | Existing | Unchanged | None | None | Boundary |

Record changed file paths, reviewer, evidence, and residual risk in the PR description and `IMPLEMENTATION_LOG.md`.
