# RetailIQ final verification

RetailIQ v1.0 — Academic Edition (academic release after development version
v1.3). Use this checklist to verify the dashboard by hand, in a real browser.

## Status of verification (30 Nov 2026, after the final academic consistency fixes)

| Check | Status |
|---|---|
| Automated tests (206, warnings as errors) | **Passed** |
| All eight pages executed by a real Streamlit server (websocket) | **Passed**, no exceptions or errors |
| Original data, models and exports unchanged (checksums) | **Passed** |
| Notebook 01 runs from a fresh kernel; its nine exports are byte-identical to the official files (isolated temporary workspace) | **Passed** |
| Supplementary sensitivity figures on Model Evaluation equal `outputs/sensitivity/` | **Passed** (tests) |
| Visual appearance in a browser, both themes | **Not verified by the developer tools**: no browser was available during Phase 4 |
| Theme switching, chart colours after switching | **Not verified in a browser** (code-level fix only, see section 4) |
| Real file downloads in a browser | **Not verified**: download contents are checked by tests, the browser save is not |
| Responsive layout on narrow screens | **Not verified** |
| Caption contrast rule (CSS) | **Not verified visually** |

Please tick the items below while testing.

## 1. Start

1. From the project root: `.venv/bin/streamlit run dashboard/app.py`
2. Open http://127.0.0.1:8501 in a desktop browser at full width.
3. [ ] The sidebar lists eight pages in two sections, with no "View more".
4. [ ] The sidebar footer shows: *Marketing Intelligence Platform*, *Data
   source: UCI Online Retail*, *Historical data: 2010–2011*, *RetailIQ ·
   v1.0*, *Understand. Predict. Decide.* — and no university or student
   details.
5. [ ] The sidebar can still be resized by dragging its edge.

## 2. Page-by-page checklist and reference values

### Executive Overview (`/`)

- [ ] KPIs: gross purchase value £8.74M, 4,334 customers, 18,402 invoices,
  average order value £474.80.
- [ ] Model card: Multiple Linear Regression, "Best observed model by test
  MAE", MAE £623.41, RMSE £2,809.27, R² 0.592.
- [ ] Retention card shows the heuristic priority and "Not a churn
  prediction".
- [ ] December 2011 bar is hatched (partial month).

### Purchase Analytics (`/purchases`)

- [ ] Default: £8,737,227.64; 18,402 invoices; 4,334 customers; £474.80 per
  invoice; 5,141,787 units; negative value £471,750.71 (8,506 lines).
- [ ] Country = France: £183,801.94; 379 invoices; 87 customers; £484.97;
  negative value £2,416.40.
- [ ] *Reset filters* restores the default. Five CSV downloads work.

### Customer Intelligence (`/customers`)

- [ ] Segmentation: 4,334 customers, 4 segments, £8.74M, high-value share
  64.38%.
- [ ] Explorer, maximum recency 30 → 1,627 customers, £6,136,712.41.
- [ ] Explorer, segment High-Value Loyal → 699; medians 9 days, 10 invoices,
  £3,683.26.
- [ ] Customer 360, 16446: warning; Monetary (Gross Value) £168,472.50;
  180-day monetary £2.90.
- [ ] Customer 360, 12346: warning; "Not part of the test cohort".
- [ ] Customer 360, 12347: no warning; 7 invoices vs. 3 in the 180-day record.

### Predictive Intelligence (`/predictions`)

- [ ] Best observed: Linear regression; MAE £623.41.
- [ ] Historical explorer, outcome "No purchase" → 1,064 customers.
- [ ] Simulator defaults 45 / 2 / £479.50 → £187.86 (Random Forest £105.06).
- [ ] Simulator 30 / 3 / £800 → £419.28; 1 / 1 / £1 → £0.00 with a clipping
  note.

### Marketing Strategy (`/marketing`)

- [ ] Four templates: VIP Retention, Customer Growth, Next Purchase, Win-Back;
  indicators marked "Not measured".
- [ ] Planner default (VIP Retention): 699 customers, 16.13% of 4,334,
  £5,625,297.62, 8 flagged, one flag warning that says the match is not a
  confirmed cancellation.
- [ ] *Exclude review-flagged customers* → 691, 0 flagged, information note.
- [ ] Template Win-Back → 1,598 and no warning.
- [ ] Win-Back + High-Value Loyal → 2,297 and a warning "Audience outside the
  recommended segment … may not match this campaign's objective". The audience
  is still built.
- [ ] VIP, recency max 30 → 650; limit 50 → 50; sorted by gross value.
- [ ] Remove all segments → "Select at least one official segment".
- [ ] Both downloads: the audience CSV has no contact columns and the status
  "Proposed - not sent"; the brief lists the rules and the outside-segment
  count.

### Model Evaluation (`/evaluation`)

- [ ] Key Findings box at the top: four segments as a compromise, Linear
  Regression best observed by test MAE, H1–H3 supported, H4 not supported,
  supplementary cancellation sensitivity "main conclusions unchanged" with
  ARI 0.993 and 0.943.
- [ ] Clustering: assignments reproduced 100.00%; K = 4 diamond on all three
  charts; silhouette K = 2 0.433 vs. K = 4 0.336.
- [ ] Prediction: MAE £623.41, 30.9% below baseline; recency coefficient
  £0.57.
- [ ] Hypotheses: H4 interval −£74.79 to −£18.01, p 0.9959; "13 of 13"
  reproduction check.
- [ ] Sensitivity: ARI 0.779; trimmed linear MAE £457.23; 16 lines,
  £281,348.56.
- [ ] Supplementary Cancellation Sensitivity Analysis (bordered, badge "Not
  the official results"): Scenario A 16 lines, £281,348.56, ARI 0.993, linear
  MAE £615.80; Scenario B 2,120 lines, £356,895.48, ARI 0.943, linear MAE
  £612.27; best observed model Multiple Linear Regression in both; "H1–H3
  supported; H4 not supported".
- [ ] Its warning box says the matches are inferred, the targets are
  adjusted, a lower MAE is not evidence of a better model (saved model
  £619.03 / £616.14 on the adjusted targets) and the original results remain
  the official primary results.

### Data Quality Center (`/data-quality`)

- [ ] Key Findings: 391,153 of 541,909 (72.2%); 2,120 likely matches.
- [ ] First/last purchase date 01 Dec 2010 / 09 Dec 2011.
- [ ] Waterfall from 541,909 to 391,153; "17 of 17 checks passed".
- [ ] Threshold £5,000 → 3 lines, £252,192.60.
- [ ] Status "Likely match" → 2,120 of 8,506 lines; *Reset filters* → 8,506.

### About & Methodology (`/methodology`)

- [ ] Exact research title; academic details (student, supervisor,
  university, faculty, branch, specialization, academic year).
- [ ] Edition badge "RetailIQ v1.0 — Academic Edition".
- [ ] Workflow: six cards in two rows of three; each names the next stage; the
  last says "Final output". No arrow is separated from its card.
- [ ] Formulas render (RFM, log1p, standardisation, K-Means, MAE, RMSE, R²).

## 3. Both themes

1. Open **⋮ (top right) → Settings → Theme** and choose **Light**, then
   **Dark**.
2. On every page check:
   - [ ] captions, chart axis labels and legends are easy to read;
   - [ ] KPI values, dates and headings are not cut off with "…";
   - [ ] badges, warning boxes and bordered cards have visible edges;
   - [ ] formulas are readable;
   - [ ] all eight navigation items remain visible after switching.
3. **Chart colours after a switch.** Switch theme while a chart page is open.
   Series colours are now fixed, so they must look the same before and after
   the switch, and remain readable on both backgrounds. Axis and text colours
   change with the theme.

## 4. Real downloads

For each download button: click it, open the file and check the content.

| Page | Button | Expected file and content |
|---|---|---|
| Purchase Analytics | 5 CSV buttons | Rows equal the current selection; review status column |
| Customer Intelligence | Explorer, Customer 360 (3) | CustomerID present; `_FullPeriod` column names |
| Predictive Intelligence | Historical explorer | `_180d` column names, `ErrorModel` column |
| Marketing Strategy | Audience CSV, brief (.md) | Status "Proposed - not sent"; brief in Markdown |
| Data Quality Center | Issues, stages, excluded, exceptional lines, negative lines | 9, 6, 1,905, 16 (at £1,000) and 8,506 rows |

## 5. Smaller screens

Narrow the browser to about 800 px, then 400 px:

- [ ] columns stack and nothing overlaps;
- [ ] workflow cards stack in order (each still names the next stage);
- [ ] tables scroll horizontally instead of squeezing text.

## 6. Known limitations

- No browser-based testing was possible in the development environment;
  sections 3–5 above need a manual check.
- Fixed chart colours are a deliberate trade-off: they no longer use the
  theme-specific shades from `config.toml`, so charts look identical in both
  themes.
- Campaign audiences use RFM up to 10 Dec 2011 and contain no contact data.
- The supplementary cancellation sensitivity analysis (notebook 06) is a
  robustness check with two exclusion scenarios, one random state and one time
  split. Its matches are inferred, and the official results remain primary.
- The Data Quality threshold input changes only that page.
- Not a production system: no authentication, no live data, no deployment.
