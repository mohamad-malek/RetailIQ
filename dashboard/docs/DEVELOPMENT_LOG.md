# RetailIQ development log

Records what was built and why, so the implementation can later be explained in
an educational guide. Newest phase first.

---

## GitHub and Streamlit Community Cloud preparation (2026-11-30)

**Release:** unchanged, RetailIQ v1.0 — Academic Edition. No dashboard code,
notebook, dataset, model or export was changed. Nothing was committed, pushed
or deployed.

- **`dashboard/requirements.txt` (new).** Holds the runtime dependencies only:
  the complete dependency closure of the seven packages the dashboard imports,
  40 packages pinned to the same versions as the root file. The root
  `requirements.txt` (132 pins, matching the venv exactly) also contains
  Jupyter tooling, and one of those packages, `debugpy==1.8.22`, was installed
  from a wheel that needs glibc 2.34. Community Cloud documents Debian 11,
  which has glibc 2.31. Every package in the runtime set was installed from a
  wheel needing glibc 2.28 or lower. Community Cloud reads the dependency file
  next to the entrypoint before the root file. Check: with only these 40
  packages importable, all eight pages rendered without an exception or error.
- **`.streamlit/config.toml`.** Removed `server.address = "127.0.0.1"`.
  Community Cloud reads this file and applies `[server]` options that it does
  not override itself. A loopback-only bind could therefore keep its proxy
  from reaching the app. Local runs keep the same restriction through
  `--server.address 127.0.0.1`, documented in the README. The themes are
  unchanged.
- **`.gitignore` (new).** Excludes:
  - virtual environments, caches and notebook checkpoints;
  - secrets, temporary files and recordings;
  - personal assistant settings (`.claude/`, `CLAUDE.md`);
  - the academic deliverables `reports/` and `presentation/`, which neither
    the dashboard nor the notebooks read.
- **README.** Installation now covers both dependency files and Windows, and
  the launch command gains `--server.address 127.0.0.1`. New section
  "Deploying to Streamlit Community Cloud". The dataset attribution now says
  which files are original and which are derived, as CC BY 4.0 requires.
- **Checks:**
  - 206/206 tests pass;
  - both models load without a version warning, and every saved estimator
    records scikit-learn 1.9.1, the pinned version;
  - the largest file is `data/processed/cleaned_purchases.csv` at 35.8 MiB,
    under GitHub's 50 MiB warning and 100 MiB limit;
  - no secrets were found;
  - the only absolute local paths are three printed outputs in notebooks 01
    and 06, which are left unchanged.

---

## Final academic consistency fixes (2026-11-30)

**Release:** unchanged, RetailIQ v1.0 — Academic Edition. Two inconsistencies
found in the final review of the research report were corrected. No new
feature, page, dependency or retrained model. Entries for earlier phases below
are kept as written at the time (for example, Phase 3 and 4 still describe the
cancellation sensitivity analysis as not yet performed, which was true then).

### 1. Notebook 01 reproducibility

- **Issue.** In `notebooks/01_data_uderstanding.ipynb`, cell 1 (imports and
  project paths) and cell 3 (loading `Online Retail.xlsx`) were stored as
  Markdown cells although they contain Python code. A fresh kernel therefore
  failed at cell 5 with `NameError: name 'df' is not defined`. This was
  reproduced in a temporary copy before the fix.
- **Fix.** Both cells were converted to code cells. Their source, cell ids,
  position and execution order are unchanged; all other cells, the stored
  outputs and the notebook metadata are byte-for-byte identical. The two
  converted cells have no stored output yet. A scan of all six notebooks
  found no other misclassified cell (every Markdown cell was checked for
  parseable Python statements, every code cell for valid syntax).
- **Verification.** The corrected notebook was executed from a fresh kernel
  (Python 3.12.3, project venv packages) in an isolated temporary workspace
  holding only a copy of the notebook and the raw Excel file, so no official
  file could be overwritten. It ran without errors. All nine files it writes
  (`cleaned_purchases.csv`, `returns_cancellations.csv`,
  `excluded_transactions.csv`, `missing_values.csv`,
  `data_quality_report.csv`, `cleaning_summary.csv`,
  `unusual_stock_codes.csv`, `final_cleaning_summary.csv`,
  `unusual_return_codes.csv`) are byte-identical to the official exports, and
  the outputs of cells 5–22 equal the stored outputs.

### 2. Cancellation sensitivity status

The supplementary analysis (`notebooks/06_cancellation_sensitivity_analysis.ipynb`,
results in `outputs/sensitivity/`) was completed earlier the same day. The
statements that it had not been performed were updated:

| Place | Before | After |
|---|---|---|
| Model Evaluation, Key Findings | "not yet performed" | Result read from the exports: main conclusions unchanged, ARI 0.993 / 0.943; official results remain primary |
| Model Evaluation, Sensitivity & Limitations | "Remaining research validation item … not quantified" | New bordered section *Supplementary Cancellation Sensitivity Analysis* |
| About & Methodology, limitations | (no mention) | One sentence pointing to notebook 06 |
| README, FINAL_VERIFICATION | "not yet performed" | Summary of the supplementary results |

**Design decisions**

- **Read, not hard-coded.** `data_service.load_sensitivity_table()` reads four
  notebook 06 exports from `outputs/sensitivity/` (`SENSITIVITY_PATH`), with
  the same schema checks as the official exports.
  `evaluation_service.cancellation_robustness()` turns them into one row per
  scenario; `conclusions_hold()` decides the key-finding wording, so the text
  would change if the exports did.
- **Supplementary, never primary.** The section carries a "Not the official
  results" badge; the headline metrics, tables and tests on the page are still
  the official exports. If the supplementary files are missing or malformed,
  the rest of the page still works and a note explains why the summary is
  absent (no error box).
- **Interpretation stated on the page.** Matches are inferred, not confirmed;
  the scenario targets are adjusted; a lower MAE is not evidence of a better
  model. The last point is supported by a number from the export: the saved
  official linear model, unchanged, already scores £619.03 (A) and £616.14 (B)
  against the adjusted targets.
- The dashboard still never refits or retrains a model; it only reads the
  notebook 06 results.

### 3. Verification

- 206 tests (198 before, 8 new in `test_cancellation_robustness.py`) pass with
  warnings as errors. The new tests check the figures against the CSV files
  read with the `csv` module, rejected inputs, the page text and the page
  without the supplementary files.
- All eight pages executed by a real Streamlit server (websocket), with no
  exceptions or error messages.
- Original data, notebooks 02–06, models and exports unchanged (checksums);
  notebook 01 differs only in the two converted cells.

---

## Phase 4 — Final quality audit and UI/UX polish (2026-11-30)

**Release:** RetailIQ v1.0 — Academic Edition, the academic release following
development version v1.3. It is not a production release.

### Scope

- Refinement only: no redesign, no new analysis, no retraining, no new
  dependencies. All 65 protected files are unchanged.
- Input: the owner's review of a screen recording of all eight pages.
- Without a browser in the development environment, visual changes were made
  from that review and from reading Streamlit's code, then checked
  structurally by tests (section 8).

### 1. Visual improvements

| Observation | Change |
|---|---|
| Faint secondary text in Light Mode | Captions drawn at 80% of the current text colour (one CSS rule in `styles.css`; adapts to both themes) |
| Chart axes and legends hard to read | Tick and axis-title font 13 px, base font 14 px, legend 13 px, slightly stronger grid; tiny inside-bar labels hidden instead of shrunk (`uniformtext`) |
| Clipped KPI values and labels | KPI font 1.85 → 1.6 rem; "Observation Period" split into first and last date; Customer Explorer KPIs in two rows; six labels shortened (e.g. "Estimated 90-Day Gross Value", "Monetary (Gross Value)", "Likely Matches ≥ Threshold"); a test now limits values to 17 and labels to 28 characters |
| Findings not prominent | `key_findings()` box at the top of Model Evaluation and Data Quality Center |
| Navigation items after theme switch | `st.navigation(..., expanded=True)`: all eight pages always listed, never "View more" |
| Transient chart colours after theme switch | Fixed chart colours (section 2) |
| Sidebar | Product identity only (section 6) |

Not changed: branding, logo, theme definitions, page layouts, the resizable
sidebar (no width is forced), wide layout and maximum width.

### 2. Theme-switch investigation

The Streamlit 1.67.0 frontend (`PlotlyChart`) swaps the placeholder colours
`#000001`–`#000010` for the theme palette when a chart first appears. On a
theme change, an effect applies the same swap to the **already swapped**
figure. The placeholders no longer exist, so the series keep the previous
theme's colours until the page is reloaded; axis and text colours do change
because the template is rebuilt.

`st.context.theme` cannot work around this: its documentation says the value
may be wrong during a theme change, and it does not trigger a rerun.

**Decision:** use fixed mid-tone colours (indigo `#6366F1`, emerald `#059669`,
amber `#C2700A`, rose `#E5395A`, sky `#0B8BD0`). Each has at least 3:1
contrast against both page and card backgrounds of both themes (WCAG level for
graphics); a test computes this from `config.toml`. Trade-off: charts no longer
use the slightly different light and dark shades. The Phase 1 test that checked
the placeholder order was replaced by the contrast test and a test that no
view or component uses placeholders.

The reported missing navigation items could not be reproduced without a
browser. Streamlit collapses menus with more than twelve pages, so eight
should already show; `expanded=True` removes any dependence on that rule.

### 3. About & Methodology

- **Workflow:** a fixed 3 × 2 grid of cards (`card_grid`). Each card has a
  "Step n of 6" badge and names the next stage ("Next: Segmentation"); the last
  says "Final output". Arrows are inside the cards, so a card and its
  connection can no longer end up on different rows, and stacked columns on
  small screens still read in order.
- **Academic details** from the owner: student, supervisor, university,
  faculty, branch, specialization, academic year, beside the research title,
  with the edition badge.
- **Hierarchy:** K-Means and temporal prediction in two bordered panels; each
  metric formula in its own card with a one-line meaning; a symbol legend
  (y, ŷ, ȳ); hypothesis testing in a panel stating H1–H3 supported and H4 not
  supported.
- The LaTeX strings were re-checked; rendering itself is unverified (no
  browser).

### 4. Marketing Strategy

- **Out-of-segment warning.** When the selection includes a segment other than
  the template's recommended one, a warning names the template, its intended
  segment and objective, each extra segment with its official objective, and
  the number of customers concerned. The audience is still built; custom
  audiences remain allowed.
- The brief now records "Customers outside the intended segment".
- The flag warning now says that a likely match is inferred, not a confirmed
  cancellation.
- Counts, exclusion, sorting, limits and exports were re-verified by the
  existing and new tests.

### 5. Scientific integrity audit

All eight pages were searched for risky terms; the results are below.

| Rule | Finding and action |
|---|---|
| Gross ≠ net revenue/profit | Overview "historical purchase value" → "historical gross purchase value" (two places); simulator help text added |
| Historical, not current | Overview model card names the "historical 2011 test cohort" |
| Two RFM definitions | No issue found |
| Heuristic priorities | Table columns "Priority (heuristic)", filter labels "Retention priority (heuristic)", badges "Heuristic priority: …", Customer 360 field, overview caption "Not a churn prediction" |
| Campaigns are proposals | Customer 360 "Suggested action (proposed)" |
| Four clusters a compromise | Added to Model Evaluation key findings and the methodology K-Means panel |
| Linear Regression best observed | Overview "Lowest test MAE among the evaluated models" → "Best observed model by test MAE"; methodology likewise, with "not independent validation" |
| H4 not supported | Key findings and methodology now say so explicitly |
| Likely matches uncertain | Methodology limitation said "purchases later cancelled" → "purchases with a likely matching cancellation; inferred, not confirmed" (found by the new wording test) |
| Cancellation sensitivity not done | Key finding "not yet performed" |

A regression test now fails if any page shows "later cancelled", "later
reversed", "Large cancelled purchases", "Lowest test MAE" or "were cancelled".

### 6. Branding and sidebar

The sidebar previously showed "MIS-DA-08 · Research project, Lebanese
University · Fall 2026–2027". It now shows only:

- **Marketing Intelligence Platform**
- Data source: UCI Online Retail
- Historical data: 2010–2011
- RetailIQ · v1.0
- *Understand. Predict. Decide.*

Academic identity is kept on the About & Methodology page and in the
documentation. A test checks that the sidebar contains no academic markers and
that the supervisor and university appear on no other page.

### 7. Performance and robustness

Warm-cache timings with AppTest (Phase 4):

| Action | Time |
|---|---|
| Open each page | 0.02–0.58 s (Purchase Analytics slowest) |
| Purchase Analytics country filter | 0.34 s |
| Customer 360 selection | 0.17 s |
| Simulator input | 0.22 s |
| Planner exclusion toggle | 0.07 s |
| Evaluation model selector | 0.34 s |
| Data Quality threshold | 0.17 s |

- Profiling Model Evaluation showed Random Forest feature importance (62 ms per
  rerun, computed over 300 trees). It is now cached for the loaded artifact.
  Most of the remaining time is Plotly figure construction.
- No other optimisation was justified; all loaders and model files were
  already cached by file modification time.
- The Data Quality threshold input now keeps its value across pages
  (`persist_state`), like the other inputs.
- Reset behaviour, empty results, missing and malformed files, navigation,
  exports and simulator validation are covered by existing tests and still
  pass.

### 8. Files

| New | Purpose |
|---|---|
| `README.md` (project root) | Project description, setup, findings, limitations, attribution |
| `dashboard/docs/ARCHITECTURE_GUIDE.md` | Files, modules, data flow, models, caching, state, navigation, theme |
| `dashboard/docs/FINAL_VERIFICATION.md` | Manual checklist, reference values, theme and download checks |
| `dashboard/tests/test_app_phase4.py` | Phase 4 regression tests |

| Modified | Change |
|---|---|
| `app.py` | Sidebar footer, version constant v1.0 |
| `components/navigation.py` | `expanded=True` |
| `components/theme.py` | Fixed colours, `PALETTE`, explanation |
| `components/charts.py` | Font sizes, `TICK_SIZE`, grid, `uniformtext` |
| `components/layout.py` | `key_findings()` |
| `assets/styles.css` | Caption contrast |
| `.streamlit/config.toml` | `metricValueFontSize` 1.6rem |
| `services/campaign_service.py` | Brief line for outside-segment customers |
| `views/campaign_planner.py` | Out-of-segment warning, clearer flag warning, heuristic labels |
| `views/methodology.py` | Workflow grid, academic details, edition, panels, wording |
| `views/model_evaluation.py`, `data_quality.py` | Key findings |
| `views/evaluation_prediction.py` | Cached importances |
| `views/overview.py`, `customer_360.py`, `customer_explorer.py`, `customer_segments.py`, `marketing_templates.py` | Terminology |
| `views/quality_dataset.py`, `quality_review.py`, `evaluation_sensitivity.py`, `prediction_simulator.py` | Shorter KPI labels or values |
| `tests/test_foundation.py` | Placeholder test replaced by contrast and no-placeholder tests; tick size constant |
| `tests/test_app_phase2.py`, `test_app_phase3.py` | Updated labels and warning wording |
| `CLAUDE.md` | Reference notes |

### 9. Automated testing results

    .venv/bin/python -W error::UserWarning -m unittest discover -s dashboard/tests -t dashboard

**198 tests pass.** That is 185 from Phases 1–3, with one theme test replaced
by two, plus 12 new Phase 4 tests:

- sidebar identity;
- fully expanded navigation;
- academic details only on the methodology page;
- KPI length guard;
- forbidden wording on all pages;
- workflow order;
- academic identity and edition;
- campaign warnings (none for the template segment alone, a warning for an
  extra segment, and the uncertainty wording);
- key findings on two pages.

Existing assertions changed only where labels or wording were deliberately
changed.

A real Streamlit server executed all eight pages over its websocket with no
exception and no error.

### 10. Known limitations

- **No browser testing.** The Chrome extension was not connected and no
  browser can run inside the sandbox, which does not mount the host's Chrome
  installation. Not verified:
  - appearance, contrast and the caption CSS;
  - theme switching;
  - chart colours after a switch;
  - LaTeX rendering;
  - responsive layouts;
  - sidebar resizing;
  - real browser downloads.
- The navigation issue from the recording was not reproduced; the fix is
  preventive.
- Fixed chart colours replace theme-specific shades.
- The other limitations listed for Phases 1–3 remain, in particular the
  missing cancellation-specific sensitivity analysis.

### 11. Manual verification

See `dashboard/docs/FINAL_VERIFICATION.md`.

---

## Phase 3 — Marketing Strategy, Research and Validation (2026-11-29)

### Scope

- Built the four remaining pages: Marketing Strategy, Model Evaluation, Data
  Quality Center, About & Methodology. All eight pages are now real pages.
- No notebook, dataset, export, model or dependency was changed. Nothing was
  re-cleaned, re-clustered or retrained. Two published results (the hypothesis
  tests and the bootstrap) are *recomputed* from exported data only to check
  that they reproduce; the official values shown are the exports.
- Wording that overstated the cancellation evidence was corrected on the
  earlier pages (section 9).

### 1. Implemented features

**Marketing Strategy** (`/marketing`), three tabs:

- *Segment Strategies*: official segment table (population, shares, gross
  value, medians, heuristic priority, objective, suggested action), share
  chart, priority disclaimer.
- *Campaign Templates*: four template cards (objective, target segment,
  channels, actions, success indicators, reason the segment fits) and a table
  of indicator definitions, each marked "Not measured".
- *Campaign Planner*: template, campaign name, segment selection, priority and
  RFM ranges, sort, optional size limit, optional exclusion of review-flagged
  customers, reset, audience figures with two stated denominators, selection
  funnel, flagged-customer warning, audience table, audience CSV and Markdown
  campaign brief.

**Model Evaluation** (`/evaluation`), four tabs:

- *Clustering*: preprocessing steps, skewness before/after log1p, saved scaler
  parameters, inertia/silhouette/Davies-Bouldin charts for K = 2–8, cluster
  sizes per candidate K, initialisation and subsampling ARI, "Why four
  clusters", final solution with back-transformed centres and an assignment
  reproduction check, PCA note.
- *Prediction Models*: windows and design, temporal vs. new-customer
  validation, metrics with MAE reduction and RMSE ÷ MAE, why MAE is primary,
  why the baseline is £0, actual vs. predicted, residual distribution, errors
  by outcome group, linear coefficients, Random Forest importance, the positive
  recency coefficient explained against H1.
- *Hypothesis Tests*: table and cards for H1–H4 (statement, H0, method,
  direction, observed result, p, adjusted p, α, decision, interpretation),
  bootstrap distribution, reproduction check, guide to reading p-values.
- *Sensitivity & Limitations*: clustering sensitivity (ARI), prediction
  sensitivity (top 1% of outcomes removed) and its limitation, separate panel
  of cancellation-review observations, remaining research item, limitations.

**Data Quality Center** (`/data-quality`), three tabs:

- *Dataset & Quality Issues*: raw size, field definitions with raw missing
  counts, initial issue chart and table, overlap warning, initial-vs-sequential
  explanation, export.
- *Cleaning Pipeline*: waterfall from 541,909 raw records to 391,153 eligible
  purchase lines, stage table, final counts, 17 reconciliation checks,
  non-merchandise breakdown, exports.
- *Returns & Cancellation Review*: negative-line facts, monthly negative value,
  status by side, matching rules, "why a likely match is not a
  reconciliation", adjustable exceptional-line threshold with export, negative
  line explorer with filters, reset and export.

**About & Methodology** (`/methodology`), four tabs: research title, author,
background, problem, objectives, scope, workflow diagram, CRISP-DM mapping;
dataset and citation, preparation, RFM formulas, both RFM definitions, log1p
and standardisation; K-Means, PCA, temporal prediction, metric formulas,
hypothesis testing; pages, architecture, installed versions, limitations,
interpretation table.

### 2. New and modified files

All under `dashboard/` unless noted.

| New | Purpose |
|---|---|
| `services/campaign_service.py` | Templates, indicator definitions, audience building, review flags, exports, brief |
| `services/evaluation_service.py` | Hypothesis reproduction, Holm, bootstrap, diagnostics, clustering facts, cancellation observations |
| `services/quality_service.py` | Field definitions, cleaning stages, reconciliation, overlaps, negative-line filters, threshold context |
| `components/model_charts.py` | Actual-vs-predicted and residual charts (moved from `prediction_performance.py`) |
| `views/marketing_templates.py`, `campaign_planner.py` | Marketing tabs |
| `views/evaluation_clustering.py`, `evaluation_prediction.py`, `evaluation_hypotheses.py`, `evaluation_sensitivity.py` | Evaluation tabs |
| `views/quality_dataset.py`, `quality_cleaning.py`, `quality_review.py` | Data quality tabs |
| `tests/test_campaign_service.py`, `test_evaluation_service.py`, `test_quality_service.py`, `test_app_phase3.py` | Tests |

| Modified | Change |
|---|---|
| `views/marketing_strategy.py`, `model_evaluation.py`, `data_quality.py`, `methodology.py` | Were empty; now the four pages |
| `components/navigation.py` | Real pages registered; `pending_page()` removed (no longer used) |
| `services/data_service.py` | Schemas for 11 more exports; loaders for the K-Means artifact, final cleaning summary, missing values, excluded transactions |
| `components/downloads.py` | `text_download()` for the campaign brief |
| `components/metrics.py` | `format_p_value()` |
| `views/prediction_performance.py` | Imports the moved charts; limitation text points to Model Evaluation |
| `views/overview.py`, `purchase_analytics.py`, `customer_segments.py`, `customer_360.py`, `components/charts.py`, `services/insights_service.py` | Cancellation wording (section 9) |
| `tests/test_app.py` | One phrase assertion follows the corrected overview wording |
| `app.py` | Version label v1.3 |
| `CLAUDE.md` (project root) | Reference notes |

### 3. Marketing Strategy decisions

**Membership vs. eligibility.** *Segment membership* is the official
assignment in `segmented_customers.csv` and is never changed. *Audience
eligibility* is what the planner settings produce. `build_audience()` applies
the steps in a fixed order and keeps every stage so the funnel can show them:

1. official members of the selected segment(s);
2. priority and RFM ranges;
3. optional exclusion of review-flagged customers;
4. sort (CustomerID as tie-break);
5. optional size limit (the first N in sort order).

**Templates.** One per segment. The objective and the first action come from
the analysis (`segment_summary.csv`). Channels, further actions and indicators
are general planning guidance written for the dashboard, and the page says so.
The "why this segment" text is built at run time from the official figures.

**Indicators** are defined (formula in words) but have no values. Every
template includes "Incremental difference vs. control", because without a
held-out control group an observed change cannot be attributed to a campaign.

**Review flag.** A customer is flagged when at least one of their purchase
lines of £1,000 or more has a *likely* cancellation match (the same rule as
the Customer 360 warning). The default VIP audience contains 8 flagged
customers; excluding them leaves 691. The exclusion is off by default, so the
default audience equals the official segment.

**Denominators.** Audience share is reported against all 4,334 purchasing
customers *and* against the members of the selected segments. Value share is
against all historical gross purchase value.

**Not included, by design.** No contact details (the data has none), no
response probability, ROI, profit, churn or lifetime value, no sending. The
audience file carries `Status = "Proposed - not sent"`.

**Brief.** Markdown, generated only on download. It contains the template, the
audience definition in words, audience figures with denominators, channels,
actions, indicator definitions, the reason for the segment and the
limitations.

**Template change.** The segment selector's key contains the template key, so
choosing a new template starts with that template's own segment selected.
Template and campaign name are not affected by *Reset filters*.

### 4. Model Evaluation: statistical explanations

**Clustering.**

- Preprocessing: full-period RFM → `log1p` → `StandardScaler` → K-Means
  (`n_init=20`, `random_state=42`). Skewness falls from 1.24 / 11.95 / 19.58 to
  −0.33 / 1.21 / 0.40 (computed from `segmented_customers.csv`).
- The silhouette and Davies-Bouldin index are both best at **K = 2**
  (0.433 and 0.890) against **K = 4** (0.336 and 1.018). K = 3 also has a
  slightly higher silhouette (0.338).
- K = 4 stability: initialisation ARI 0.954, subsampling ARI 0.941 (minimum
  0.912). Lower than K = 2 and 3, higher than K = 5.
- The page states that K = 4 was a business-oriented compromise and **not**
  statistically optimal. (Notebook 04 calls the stability "strong"; the page
  says "acceptable", as the brief required.)
- The saved model reproduces 100% of the exported assignments.
- Centres are shown after undoing the scaler and `log1p`; they are close to a
  geometric mean and differ from medians.
- PCA (explained variance read from the artifact) is presented as a display
  method only.

**Prediction.**

- MAE is primary: it is in pounds and is not dominated by a few huge errors.
  RMSE is 4.5 × MAE for linear regression, a sign of heavy-tailed errors.
- Linear regression's MAE is 30.9% below the Median Baseline's.
- The baseline is £0 because 50.3% of training outcomes are £0. Its R² is
  negative because a constant £0 is worse than the test mean.
- Errors by outcome: 1,064 test customers bought nothing (they can only be
  over-predicted); those who bought were under-predicted on average by every
  model. The linear model predicts £0 (after clipping) for 26.6% and 11.9% of
  these two groups.
- Random Forest impurity importance: Monetary 91.9%, Recency 4.2%, Frequency
  4.0%. Labelled as non-causal and biased towards continuous features.

**The positive recency coefficient** (+£0.5662 per day, intercept −£241.60).

- H1's Spearman ρ is −0.317 in the test cohort; the dashboard computes −0.301
  in the training cohort.
- They are different quantities: a marginal rank association vs. a linear
  coefficient conditional on frequency and monetary value.
- In training, recency correlates with frequency (Spearman −0.543) and
  monetary value (−0.429). This shows that a sign difference is *possible*.
- The page explicitly says that no project analysis isolates the reason and
  that the coefficient is not causal. No new model was fitted to investigate
  it.

**Hypothesis tests** (`rfm_hypothesis_results.csv`,
`model_hypothesis_results.csv`; α = 0.05 from notebook 05).

| | Method | Observed | p | Holm p | Decision |
|---|---|---|---|---|---|
| H1 Recency | One-sided Spearman (less) | ρ = −0.3167 | 3.59e-66 | 3.59e-66 | Reject H0 |
| H2 Frequency | One-sided Spearman (greater) | ρ = 0.4702 | 1.95e-153 | 3.89e-153 | Reject H0 |
| H3 Monetary | One-sided Spearman (greater) | ρ = 0.5280 | 6.51e-200 | 1.95e-199 | Reject H0 |
| H4 RF better | Paired bootstrap, 10,000 | −£43.82 [−£74.79, −£18.01] | 0.9959 | — | Fail to reject H0 |

- H4: "Hypothesis not supported". The difference is Linear error − RF error,
  so a negative value means Random Forest had the higher error. The whole
  interval is below zero; the page calls this consistent with linear
  regression having the lower error *on this cohort*, and states that this
  reverse comparison was not pre-specified or tested.
- Reproduction: SciPy one-sided Spearman, a hand-written Holm step-down
  (tested against statsmodels) and NumPy `default_rng(42)` reproduce all 13
  published figures exactly. The bootstrap takes about 0.2 s and is cached.
- The page explains that a p-value is not the probability that a hypothesis is
  true, that failing to reject is not proof of H0, and that association is
  not causation.

**Sensitivity.**

- Clustering: without the 44 highest spenders (top 1%), a refitted solution
  agrees with the original for the remaining 4,290 at ARI 0.779. Removing 1% of
  extreme customers changed more than removing 20% at random (0.941).
- Prediction: without the 28 largest realised outcomes, linear MAE falls from
  £623.41 to £457.23 and R² from 0.592 to 0.203; the model order is
  unchanged. Limitation shown: the filter uses realised outcomes, so it could
  not be applied in practice and removes the hardest cases by construction.

**Cancellation-review observations** (in a separate, labelled panel):

| | Lines ≥ £1,000 | Value |
|---|---|---|
| All likely-matched | 16 | £281,348.56 (10 customers; 8 High-Value Loyal) |
| Training feature window | 7 | £99,366.00 |
| Training outcome window | 1 | £1,326.00 |
| Testing feature window | 1 | £1,326.00 |
| Testing outcome window | 7 | £12,186.96 |

The cohort rows add up to the Phase 2 disclosure (£100,692.00 and £13,512.96).
Implications for RFM, segment value and prediction training are listed but not
quantified. The page names a cancellation-specific sensitivity analysis
(recompute RFM without likely-cancelled lines, re-segment, refit, compare) as a
remaining research item.

### 5. Data Quality Center decisions

- **Initial issues vs. removals.** The issue chart is labelled as raw-file
  counts that overlap. Two derived facts show this: 135,080 raw records lacked
  a CustomerID but 135,037 were removed, because 43 had already gone as
  duplicates; 2,517 raw records had a non-positive price but only 40 were left
  to remove.
- **Waterfall.** Built from floating bars, not `go.Waterfall`, so removals
  (rose), set-aside files (amber) and totals (indigo, green) can differ in
  colour. Returns (8,506) and non-merchandise lines (1,905) are shown as "set
  aside", not deleted.
- **Reconciliation.** 17 checks: each step's arithmetic, chaining, raw and
  preprocessed totals, purchases + returns + excluded = 401,564, each file's
  row count, customers, invoices, products, countries, gross and negative
  value. All pass. A unit test confirms that a missing row is detected.
- **Field definitions** follow the UCI dataset page; the "Role" column
  describes this project's use.
- **Negative lines.** All 8,506 have a "C" invoice and a negative quantity.
  The data cannot distinguish a return from a cancelled order.
- **Threshold.** The page has its own threshold input (default £1,000). It only
  changes that table; every other page uses `EXCEPTIONAL_LINE_VALUE`. Context:
  99.92% of purchase lines are below £1,000; median £11.90; 99.9th percentile
  £847.01. At £5,000: 3 lines, £252,192.60.
- **Why not reconciliation:** no linking field, partial and split returns
  unmatched, pre-window purchases unseen.

### 6. About & Methodology decisions

- Research title as given. Author "Mohamad Malek" from the notebook headers.
  The page says that institutional and supervisor details are not recorded in
  the project files. Nothing else was invented.
- Dataset citation checked on the UCI dataset page: Chen, D. (2015), *Online
  Retail*, UCI Machine Learning Repository, DOI 10.24432/C5BW33, CC BY 4.0.
- The CRISP-DM table is labelled as the dashboard's mapping of the notebooks.
- The workflow is drawn with native bordered containers and arrow icons, so it
  follows the theme without custom colours.
- Package versions are read at run time with `importlib.metadata`.

### 7. Reuse

- Model Evaluation calls `predictive_intelligence.load_prediction_data()` and
  `prediction_performance.render_windows()` instead of duplicating them.
- The Customer 360 review rule (`review_candidates`) drives the planner flag
  and the evaluation observations.
- `matching_method()` explains the matching rules on Purchase Analytics,
  Customer 360, the Campaign Planner and the Data Quality Center.
- Filters reuse `range_inputs`, `widget_key` and `reset_button`; exports reuse
  `csv_download`.

### 8. Details useful for the educational guide

- Holm step-down: sort p-values, multiply the i-th smallest by (m − i + 1),
  then take a running maximum, capped at 1.
- One-sided bootstrap p-value as in notebook 05: (1 + number of centred
  bootstrap means ≥ observed) ÷ (iterations + 1).
- ARI: 1 = identical grouping; about 0 = chance agreement.
- `£ per 1 SD` = coefficient × training standard deviation, only to compare
  the three features on one scale.
- Theme colours: Streamlit replaces `#000001`–`#000005` anywhere in a Plotly
  specification (verified in `PlotlyChart` JavaScript, 1.67.0), so waterfall
  bars, markers and lines all follow the theme.

### 9. Wording corrections on earlier pages

| Before | After |
|---|---|
| Insight "Large lines later cancelled" | "Large lines with a likely cancellation match" |
| Chart series "Likely later cancelled" | "Likely cancellation match" |
| Columns "Likely later cancelled" | "With likely cancellation match" |
| Overview: "Large cancelled purchases that were later reversed" | "Large purchases with a likely matching cancellation … inferred, not confirmed" |
| Prediction limitations: "planned for the next phase" | "are on the Model Evaluation page" |

### 10. Automated testing results

    .venv/bin/python -m unittest discover -s dashboard/tests -t dashboard

**185 tests pass** with `UserWarning` treated as an error: the 114 from Phases
1–2 and 71 new. One Phase 1 assertion was updated to the corrected overview
wording; no other existing test changed.

| File | Covers |
|---|---|
| `test_campaign_service.py` | Templates, eligibility against a `csv`-module selection, sort and limit, funnel, unchanged assignments, flags, exclusion, denominators, empty audience, exports, brief |
| `test_evaluation_service.py` | Holm vs. statsmodels, Spearman and bootstrap reproduction, decisions, metrics, outcome groups, coefficients, sensitivity, clustering facts, cancellation observations |
| `test_quality_service.py` | Stage chaining and totals, reconciliation pass and failure, overlaps, fields, exclusions, negative facts, status counts, thresholds, filters |
| `test_app_phase3.py` | All four pages with AppTest: figures, wording, planner interactions, template switch, reset, navigation persistence, empty states, range errors, downloads, chart data, missing and invalid files, no placeholders |

A real server was also asked over its websocket to execute all eight pages:
no exception or error on any page.

### 11. Known limitations

- **No visual check.** The browser extension was not connected. Layout,
  light/dark appearance, the workflow arrows' wrapping on narrow screens,
  chart hover, LaTeX rendering and real downloads are unverified.
- The bootstrap distribution is recomputed (exactly reproducing the export),
  not read from a file, because the notebook did not export it.
- Template channels, actions and indicators are not derived from the data.
- Campaign audiences use RFM as of 10 Dec 2011.
- The cancellation effect on segments and models is not quantified (research
  item above).
- The page threshold on the Data Quality Center does not change other pages.
- AppTest still selects pages through a private attribute (see Phase 1).
- The project is not under version control.

### 12. Manual verification

Run `.venv/bin/streamlit run dashboard/app.py` from the project root.

**Marketing Strategy**

1. Planner default (VIP): 699 customers, 16.13%, £5,625,297.62, 8 flagged,
   one warning; median £3,683.26.
2. Exclude review-flagged → 691, 0 flagged, information note.
3. Template Win-Back → 1,598; add High-Value Loyal → 2,297 and an "outside the
   template" note.
4. VIP, recency max 30 → 650; limit 50 → 50; both downloads; brief lists the
   rules. Reset → 699.
5. Remove all segments → "Select at least one official segment".

**Model Evaluation**

1. Clustering: assignments reproduced 100.00%; K = 4 diamond on each chart.
2. Prediction: linear MAE £623.41, RMSE £2,809.27, R² 0.592, 30.9% below
   baseline; recency coefficient £0.57.
3. Hypotheses: H4 interval −£74.79 to −£18.01, p 0.9959; expander "13 of 13".
4. Sensitivity: ARI 0.779; trimmed linear MAE £457.23; 16 lines, £281,348.56.

**Data Quality Center**

1. 541,909 raw records; waterfall ends at 391,153; "17 of 17 checks passed".
2. Threshold £5,000 → 3 lines, £252,192.60.
3. Status "Likely match" → 2,120 of 8,506 lines.

**About & Methodology:** exact title, DOI, formulas render, 6 CRISP-DM rows.

**Both themes:** check badges, the waterfall colours, the workflow strip,
LaTeX and all charts.

---

## Phase 2 — Customer and Predictive Intelligence (2026-11-29)

### Scope

- Built Customer Intelligence and Predictive Intelligence.
- No notebook, dataset, export, model or dependency was changed. No retraining
  and no re-clustering.
- Marketing Strategy, Model Evaluation, Data Quality Center and About remain
  placeholders.

### 1. Implemented features

**Customer Intelligence** (`/customers`), three tabs:

- *Segmentation*: population KPIs, population vs. value shares, official
  segment profile, PCA map, RFM box plots, priorities and proposed actions.
- *Customer Explorer*: segment, priority, ID and RFM filters, sorting, reset,
  stated denominators, CSV export.
- *Customer 360*: full-period values, monthly spending, frequent products,
  purchase and negative history, cancellation review notices, the stored test
  record, three CSV downloads.

**Predictive Intelligence** (`/predictions`), three tabs:

- *Model Performance*: cohort windows, exported MAE/RMSE/R², error comparison,
  actual vs. predicted, error distribution, reading limitations.
- *Historical Test Explorer*: filters, sorting, per-selection figures, export.
- *Prediction Simulator*: real inference, examples from training rows, input
  validation and warnings, clipping disclosure.

### 2. New and modified files

All under `dashboard/` unless noted.

| New | Purpose |
|---|---|
| `services/customer_service.py` | Explorer filtering, profile, review notices |
| `services/prediction_service.py` | Artifact loading, inference, inputs, history |
| `services/filtering.py` | Range and text filters shared by services |
| `components/filters.py` | Widget reset pattern and range inputs |
| `components/downloads.py` | Deferred CSV download row |
| `components/review.py` | Shared explanation of the cancellation review |
| `views/customer_segments.py`, `customer_explorer.py`, `customer_360.py` | Customer tabs |
| `views/prediction_performance.py`, `prediction_history.py`, `prediction_simulator.py` | Prediction tabs |
| `tests/test_customer_service.py`, `test_prediction_service.py`, `test_app_phase2.py` | Tests |

| Modified | Change |
|---|---|
| `views/customer_intelligence.py`, `predictive_intelligence.py` | Were empty; now load data and arrange tabs |
| `views/purchase_analytics.py` | Uses the shared reset, download and explanation components |
| `views/overview.py` | Uses the shared share chart and priority order |
| `services/data_service.py` | More schemas, training loader, PCA variance loader |
| `components/charts.py` | Shared share chart; flagged portion on monthly bars |
| `components/theme.py` | Model colours and segment badge colours |
| `components/metrics.py` | `format_days` |
| `components/navigation.py` | Two placeholders replaced by real pages |
| `app.py` | Version label v1.2 |
| `tests/test_foundation.py` | Theme test now checks all five palette colours |
| `CLAUDE.md` (project root) | Reference notes |

### 3. Architectural decisions

- **One module per tab.** The page module loads data once into a dataclass and
  passes it to the tab modules.
- **Pure services.** Filtering, profiles and input checks have no UI calls.
  `prediction_service.py` uses Streamlit only to cache the loaded artifact.
- **Official values are displayed, not recomputed.** Segments, marketing fields,
  PCA coordinates, model metrics and historical predictions come from exports.
  Customer 360 aggregates transactions; a test confirms that this equals the
  official RFM for every customer.
- **The K-Means artifact is not used for assignment.** It is read only for the
  PCA explained variance on the axis labels (optional; failure is ignored).
- **A missing model does not hide customer pages.** Only the 180-day record
  becomes unavailable.

### 4. Two RFM definitions

| | Segmentation | Prediction |
|---|---|---|
| Window | Full period, recency at 10 Dec 2011 | 180 days before a cutoff |
| Source | `segmented_customers.csv` | `test_predictions.csv`, `prediction_train.csv` |
| Example, customer 12347 | 7 invoices, £4,310.00 | 3 invoices, £1,603.68 |

Safeguards:

1. Separate labelled sections, and export column names that state the basis
   (`..._FullPeriod...` or `..._180d`).
2. `predict()` rejects rows that cannot describe 180 days, so passing the
   segmentation table raises an error. This is a backstop, not a proof: a
   full-period row with recency of 180 or less would look valid. The code never
   passes segmentation data to the models.
3. Customers outside the test cohort get an explanation, never a substitute.
4. The simulator starts from training medians, not from any customer.

### 5. Model artifact

`purchase_prediction_models.joblib` holds `models`, `features`, `target`,
`lookback_days`, `forecast_days`, both cutoffs and
`clip_negative_predictions`. There is no preprocessing step: the three raw
values go straight into the models.

Loading:

1. Only the fixed project path is read (`joblib.load` can execute code).
2. The bundle is validated: keys, feature names **and order**, 180/90 days,
   model names, fitted column names.
3. The models must reproduce `test_predictions.csv` within £0.01. A different
   scikit-learn version or a replaced file is caught here.
4. The result is cached with `st.cache_resource` until a source file changes.

| Cohort | History (inclusive, exclusive) | Outcome (inclusive, exclusive) | Customers |
|---|---|---|---|
| Training | 2010-12-14, 2011-06-12 | 2011-06-12, 2011-09-10 | 2,630 |
| Testing | 2011-03-14, 2011-09-10 | 2011-09-10, 2011-12-09 | 2,783 |

Tests rebuild both cohorts from the transactions and match the exports.

### 6. Simulator logic

**Rejected (impossible):** recency outside 1–180 or not whole; frequency below 1
or not whole; monetary not above zero.

**Warned (possible but doubtful):**

- a value outside the training range;
- average invoice value outside the training 1st–99th percentile;
- more invoices than possible days (several per day would be needed — real
  training rows do this, so it is not rejected);
- distance to the nearest training customer (log scale, standardised) above the
  99th percentile of that distance within training.

**Examples** are real training rows closest to the median of five groups, so
each combination actually occurred.

**Error context** shows the model's past median, 90th percentile and largest
absolute error. It is deliberately not presented as a confidence interval.

Clipping example: inputs (1, 1, £1.00) give a raw linear output of −£151.20,
shown as £0.00.

### 7. Customer review notices

| Level | Condition |
|---|---|
| Warning | A likely-cancelled purchase line of £1,000 or more |
| Info | A large line with only ambiguous candidates |
| Note | Smaller likely or ambiguous matches |
| None | No candidates |

Ten customers are at warning level (8 High-Value Loyal, 2 Established Repeat).
Customer 16446: £168,469.60 of £168,472.50. Customer 12346: all £77,183.60.
Assignments and totals are not modified.

Likely-cancelled value by segment (shown beside, not subtracted from, official
totals): High-Value Loyal £228,356.69; Established Repeat £117,557.10; Inactive
Low-Value £7,277.20; Recent Low-Value £3,704.49.

### 8. Scientific and methodological safeguards

- Segment names describe group tendencies, not individuals.
- Priorities and actions are labelled heuristic or proposed.
- No churn probability, lifetime value, ROI, profit or confidence interval.
- Cancellation flags and future outcomes are never model inputs. Cancellation
  data appears on the prediction page only to disclose how many large reversed
  lines fall inside each cohort's dates (8 lines, £100,692.00 in training
  dates; 8 lines, £13,512.96 in testing dates).
- The page states that the test ranking is not independent validation.
- The Median Baseline always predicts £0 because 50.3% of training outcomes
  are zero; this is explained on screen.

### 9. Details useful for the educational guide

- `test_predictions.csv` errors are reported as predicted − actual: negative
  means under-predicted.
- The scatter plot's logarithmic option plots `log10(1 + value)` so that zero
  outcomes can be shown; tick labels are in pounds.
- The error histogram shows the central 98% and states how many fall outside.
- Range filters use empty number inputs to mean "no limit".
- Simulator inputs and the selected customer persist across page navigation.

### 10. Automated testing results

114 tests pass with `UserWarning` treated as an error: the 53 from Phase 1 and
61 new. Phase 2 coverage includes filtering against a `csv`-module calculation,
profile aggregation, exports, assignments against the saved K-Means artifact,
review levels, artifact loading and rejection, feature order, input validation,
clipping, reproduction of predictions and metrics, cohort windows, separation of
the two RFM definitions, and both pages with AppTest.

The running server was also asked over its websocket to execute the four built
pages; none raised an exception.

### 11. Known limitations

- **No visual check.** No browser was available: layout, contrast, theme
  switching, responsiveness, chart hover and real downloads are unverified.
- Clustering: K=2 scored higher on silhouette than the chosen K=4. Validation,
  stability and sensitivity belong to Model Evaluation (Phase 3).
- Prediction: one temporal split, model choice made on the test cohort,
  overlapping customers, heavy-tailed errors, no estimate for customers without
  a purchase in the history window, and data ending in 2011.
- Cancellation matching is inference (see Phase 1, section 5).
- Customer 360 redraws all three tabs on each interaction; this is quick at the
  current data size.
- In the saved linear model the recency coefficient is positive (about +£0.57
  per day, with frequency and monetary held fixed), so a longer gap raises the
  simulator's estimate slightly. This differs in sign from the simple negative
  rank correlation tested in H1. It is a property of the fitted model, not a
  causal effect; interpret it in Model Evaluation.
- The project is not under version control.

### 12. Manual verification

Run `.venv/bin/streamlit run dashboard/app.py` from the project root.

**Customer Intelligence**

1. Segmentation: 4,334 customers, 4 segments, £8.74M, 64.38% high-value share.
2. Explorer: recency max 30 → 1,627 customers, £6,136,712.41 (70.24% of value).
   Reset → 4,334.
3. Explorer: segment High-Value Loyal → 699 customers, medians 9 days,
   10 invoices, £3,683.26.
4. Customer 360, 16446: warning; £168,472.50; 2 invoices; test record £2.90.
5. Customer 360, 12346: warning; "Not part of the test cohort".
6. Customer 360, 12347: no warning; 7 invoices against 3 in the test record.

**Predictive Intelligence**

1. Performance: Linear regression, MAE £623.41, RMSE £2,809.27, R² 0.592.
2. Historical explorer: outcome "No purchase" → 1,064 customers.
3. Simulator defaults 45 / 2 / £479.50 → £187.86 (Random Forest £105.06).
4. Inputs 30 / 3 / £800 → £419.28 (Random Forest £197.44).
5. Inputs 1 / 1 / £1 → £0.00 with a clipping note and range warnings.

**Both themes:** check the PCA map, box plots, badges, warnings and charts.

---

## Phase 1 — Commercial analytics (2026-11-29)

### Scope

- Improved the shared foundation and the Executive Overview.
- Built Purchase Analytics, including a cancellation review.
- No notebook, dataset, export, model or dependency was changed. No retraining.
- The other six modules remain placeholders.

### 1. Architecture

The app is split into three layers so that calculations can be tested without a
browser.

| Layer | Folder | Responsibility | May call Streamlit? |
|---|---|---|---|
| Views | `views/` | Arrange one page | Yes |
| Components | `components/` | Reusable UI: headers, cards, charts, tables | Yes |
| Services | `services/` | Load, filter, aggregate, match, describe | Only `data_service.py`, for caching |

| File | Role |
|---|---|
| `services/data_service.py` | Cached loading, schema validation, `DataError` |
| `services/purchase_service.py` | Filters, KPIs, monthly, market and product aggregation |
| `services/cancellation_service.py` | Cancellation review (reusable by later modules) |
| `services/insights_service.py` | Deterministic text insights |
| `services/export_service.py` | CSV bytes and file names |
| `components/layout.py` | Page header, panel, card grid, error and empty states |
| `components/charts.py` | Shared styling, monthly bars, ranked bars |
| `components/tables.py` | Column formats |
| `components/theme.py` | Theme-adaptive colours |

`services/insights_service.py` imports the number formatter from
`components/metrics.py`, so that money looks the same in text and cards.

### 2. Metric definitions

| Metric | Definition |
|---|---|
| Gross purchase value | Sum of `TotalPrice` over eligible purchase lines |
| Purchase invoices | Distinct `InvoiceNo` among purchase lines |
| Purchasing customers | Distinct `CustomerID` among purchase lines |
| Value per invoice | Gross value ÷ invoices; undefined (shown "—") with no invoices |
| Units purchased | Sum of `Quantity` on purchase lines |
| Absolute negative value | −Sum of `TotalPrice` over lines with `Quantity < 0` |

With no filters these reproduce `business_kpis.csv`, `monthly_sales.csv`,
`monthly_returns.csv`, `country_sales.csv` and `product_sales.csv`. Tests check
this.

Purchase Analytics computes from the transaction files because it must respond
to filters. The Executive Overview keeps reading the official exports.

### 3. Filtering

- One `apply_filters` function serves both purchases and negative lines.
- The date range includes the whole of both end days.
- An empty country or product list means "all".
- Each negative line is filtered by **its own** date, country and product, not
  by those of the purchase it may reverse.
- With a product filter, an "invoice value" covers only the selected lines, so
  the label changes to *Selected-Line Value per Invoice*.
- Filters survive page navigation (`persist_state="session"`).
- Reset increments a counter that is part of each widget key. New keys create
  fresh widgets at their defaults, which avoids Streamlit's conflict between a
  widget's default and a value set through Session State.
- Product search uses `filter_mode="contains"` over "StockCode · description".
- 213 StockCodes have more than one description. The first one in the purchase
  data is used, as in the EDA export.

### 4. Time series

- Every month in the selected range appears; months without data show zero.
- A month is **partial** when the date selection or the observation window
  (1 Dec 2010 – 9 Dec 2011) does not cover all its days. Bars are hatched.
- Partial status describes calendar coverage only. A full month can still
  contain days without trading.
- Distinct customers and invoices per month are not additive.

### 5. Cancellation review

**Problem.** The data does not say which purchase a cancellation reverses. Two
very large orders were reversed minutes later but remain in gross totals:
£168,469.60 (customer 16446) and £77,183.60 (customer 12346).

**Candidate rule.** Same customer, StockCode, unit price (4 decimals) and
quantity, with the purchase not later than the negative line.

**Classification.**

- *Likely match*: the negative line has exactly one candidate purchase **and**
  that purchase is a candidate for exactly one negative line.
- *Ambiguous*: candidates exist but the pairing is not unique.
- *No match*: no candidate.

**Why mutual uniqueness, not "closest earlier purchase".** A greedy rule must
guess when several purchases are possible. Mutual uniqueness needs no guess and
cannot use a line twice.

*Example.* A customer buys 5 units on Monday and 5 identical units on Tuesday,
then cancels 5 on Wednesday. Either purchase could be the one reversed, so all
three lines are *Ambiguous*.

**Results on the full data.**

| Status | Negative lines | Absolute value |
|---|---|---|
| Likely match | 2,120 | £356,895.48 |
| Ambiguous | 634 | £29,603.03 |
| No match | 5,752 | £85,252.20 |
| Total (equals the official figure) | 8,506 | £471,750.71 |

Likely-matched purchase lines are 4.08% of gross value. 16 of them are at least
£1,000, totalling £281,348.56.

**Exceptional threshold.** £1,000 per line. About 99.9% of purchase lines are
below £850. Change `EXCEPTIONAL_LINE_VALUE` to adjust it.

**Totals are never altered.** Flags are shown next to the official figures. In
the product chart the amber segment is part of the bar, not removed from it.

**Matching runs once on the full data**, so filters cannot change a status. A
flagged purchase can therefore have a cancellation outside the selected dates.

**Limitations.** Inference, not confirmation. Partial or split returns, price
changes and pre-window purchases are not matched. No maximum time lag (the lag
is reported). It looks into the future relative to a purchase, so it **must not
be used as a historical prediction feature**.

**Reuse.** `data_service.load_reviewed_transactions()` returns purchases and
negative lines with a `CancellationReview` column, plus a `pairs` table keyed by
purchase row with `CustomerID`. Customer 360 and Marketing Strategy can filter
`pairs` by customer or segment.

### 6. Insights

Each sentence restates a value in the filtered tables: leading market, leading
product, peak month, concentration, largest line and large lines later
cancelled. No causes, forecasts or campaign effects are stated. The only
threshold in the wording is "a single market accounts for most of the value",
used when the leading share is at least 50%.

### 7. Design and theming

- **Chart helper fix.** Axis settings were applied after `st.plotly_chart`, so
  they never reached the browser. `style_figure` now runs first.
- **Theme-adaptive colours.** Streamlit's browser code replaces the placeholder
  colours `#000001`–`#000010` with the active theme's `chartCategoricalColors`.
  Using them gives indigo, emerald, amber and rose in the correct light or dark
  shade. This is Streamlit internal behaviour verified for 1.67.0; re-check
  before upgrading.
- **Native settings over CSS.** Heading sizes, metric size and vertical padding
  moved to `config.toml`. Cards use bordered containers and `st.badge`. The CSS
  file now only sets page width and side margins.
- **Markdown safety.** Data values shown in Markdown are escaped, so characters
  such as `$` or `*` are not interpreted.
- **Monthly axis.** Categories, not a date axis, so a one-month selection does
  not produce a distorted bar.

### 8. Errors

`DataError` covers missing files, unreadable or empty files, missing columns,
wrong types and blank required values. Pages show the message and stop instead
of raising. Selections with no rows show an explanation.

### 9. Exports

Generated only when clicked (a callable passed to `st.download_button`), because
the full purchase file is large. Records include the review status. Decimals are
rounded to four places; some unit prices are below one penny.

### 10. Testing

`unittest` from the standard library, so nothing new was installed.

    .venv/bin/python -m unittest discover -s dashboard/tests -t dashboard

| File | Covers |
|---|---|
| `test_cancellation_service.py` | Rules on constructed cases; real data compared with a separate brute-force version |
| `test_purchase_service.py` | Filters, monthly series, equality with exports, results checked with the `csv` module, exports |
| `test_foundation.py` | Schema errors, chart settings, theme colour order |
| `test_app.py` | Both pages with AppTest, filters, reset, empty results, downloads, navigation |

AppTest cannot switch to callable pages through `switch_page`, so the tests set
the page hash directly. This uses a private attribute and may need updating
with a new Streamlit version.

**Not tested:** visual appearance, light/dark switching, responsive layout and
real browser downloads. No browser was available during this phase.

### 11. Environment note

`.venv` targets Python 3.12. The VS Code Flatpak terminal provides Python 3.14,
so run the commands above in a normal system terminal.

### 12. Open items

- Visual check in a browser, in both themes.
- `base = "dark"` in `config.toml` predates this phase; confirm the theme menu
  still offers Light.
- The model trained on a dataset containing customer 12346's cancelled order.
  This belongs to Model Evaluation and was not changed.
- The project is not under version control.
