# Supplementary cancellation sensitivity analysis

**Project:** MIS-DA-08: *E-Commerce Marketing Decision Support Through
RFM-Based Customer Segmentation and Future Purchase-Value Prediction*

**Notebook:** `notebooks/06_cancellation_sensitivity_analysis.ipynb`, executed
on 30 Nov 2026 with the project's Python 3.12 environment.

**Status:** supplementary research result for review. It does not replace the
official analysis (notebooks 01–05), which is unchanged.

---

## 1. Question

The official analysis measures customer value as **gross purchase value**.
Some purchase lines were later reversed, but the data does not say which
cancellation reverses which purchase. Do these likely-cancelled purchases
materially change the segmentation and the prediction results?

## 2. Method

### 2.1 Likely cancellation matches

The analysis reuses the dashboard's cancellation-review rules without change
(`dashboard/services/cancellation_service.py`).

- **Candidate pair.** A purchase line and a negative line form a candidate
  pair when all of these match:
  - CustomerID;
  - StockCode;
  - unit price, to four decimals;
  - quantity (the purchase quantity equals the absolute negative quantity).

  The purchase must also be no later than the negative line.
- **Likely match.** A candidate pair counts only when it is mutually unique:
  - the negative line has exactly one candidate purchase;
  - that purchase is a candidate for exactly one negative line.
- **Ambiguous and unmatched lines are never removed.**

Likely matches are **inferred, not confirmed** cancellations. Partial returns,
split returns and price changes are not matched.

### 2.2 Scenarios

| Scenario | Excluded purchase lines |
|---|---|
| Original | None |
| A | Likely-matched lines with a gross line value of at least £1,000 |
| B | All likely-matched lines |

The £1,000 threshold is the dashboard's **operational heuristic** for unusually
large lines (99.92% of purchase lines are below it). It is not a statistically
established threshold.

Adjusted values are *gross purchase value excluding likely-cancelled lines*.
They are not net revenue or profit: ambiguous and unmatched returns are still
not deducted.

### 2.3 Segmentation

For each scenario:

1. Recompute RFM from the remaining lines. The definitions and the reference
   date (10 Dec 2011) are unchanged.
2. Apply `log1p`, then a `StandardScaler` refitted on that scenario.
3. Fit `KMeans(n_clusters=4, random_state=42, n_init=20)`, with the same thread
   limit as notebook 04, as a separate experimental model.
4. Compare it with the original solution:
   - the Adjusted Rand Index (ARI) on the customers present in both solutions;
   - customer transitions, after aligning each experimental cluster to the
     original segment it overlaps most (Hungarian assignment);
   - sizes, medians, value shares, silhouette and Davies-Bouldin.

The segmentation describes the whole period, so it uses the review on the
complete data, as the dashboard does.

### 2.4 Prediction: leakage-safe exclusions

The temporal design of notebook 05 is reproduced exactly:

- **History window:** 180 days, `cutoff − 180 days ≤ date < cutoff`.
- **Target window:** 90 days, `cutoff ≤ date < cutoff + 90 days`.
- **Cutoffs:** 12 Jun 2011 (training) and 10 Sep 2011 (testing).
- **Features:** the original feature order.
- **Models:**
  - Median Baseline;
  - Multiple Linear Regression;
  - Random Forest (300 trees, minimum 5 samples per leaf, random state 42).
- **Clipping:** negative predictions are set to zero.

The full-period review looks into the future, so it is **not** used here.

- **Features of a cohort with cutoff *C*.** The review is re-run on purchase
  and negative lines dated before *C* only, and uniqueness is re-evaluated on
  those records. A historical purchase is removed only if its likely
  cancellation was recorded before *C*.
- **Target of that cohort, ending at *E = C + 90 days*.** The review is re-run
  on records dated before *E*. A target-window purchase is removed only if its
  likely cancellation was recorded before *E*.
- **Training targets.** They end on 10 Sep 2011, the testing cutoff, so they
  use only information available at that cutoff.

**Adjusted target.** The adjusted target is the gross value of purchases in the
90-day window, minus purchase lines that are likely-matched to a cancellation
recorded before the window ends:
- Scenario A removes only such lines of at least £1,000;
- Scenario B removes all such lines.

The original target is the same sum without any exclusion.

Experimental models are fitted in memory on each scenario's training cohort.
The saved models are only used to make predictions.

### 2.5 Reproduction checks (all passed)

- Recomputed RFM equals `customer_rfm.csv`.
- The refitted original K-Means gives labels identical to the official ones
  (ARI 1.0), with silhouette 0.3361 and Davies-Bouldin 1.0177.
- The rebuilt training and testing datasets equal `prediction_train.csv` and
  `test_predictions.csv`.
- The refitted and the saved models both reproduce the exported predictions.
- MAE, RMSE and R² equal `model_comparison.csv`.
- The repeated hypothesis tests on the original cohort equal the official
  exports.
- **Re-running** the notebook gives the same results. Random Forest
  predictions use several threads (`n_jobs=-1`, as in notebook 05), so values
  can differ in about the 15th significant digit (relative difference below
  1e-15) between runs. No reported figure changes.

## 3. Excluded purchases

| Scenario | Lines | Gross value | Share of gross | Invoices | Customers affected | Customers without eligible purchases |
|---|---|---|---|---|---|---|
| A | 16 | £281,348.56 | 3.22% | 12 | 10 | 1 (12346) |
| B | 2,120 | £356,895.48 | 4.08% | 1,008 | 722 | 10 |

## 4. Segmentation results

| | Original | A | B |
|---|---|---|---|
| Customers segmented | 4,334 | 4,333 | 4,324 |
| ARI on common customers | 1.000 | **0.993** | **0.943** |
| Same segment (common customers) | 100% | 99.75% | 97.83% |
| Customers changing segment | — | 11 | 94 |
| … of which own RFM changed | — | 1 | 18 |
| … of which own RFM unchanged | — | 10 | 76 |
| Silhouette | 0.3361 | 0.3362 | 0.3366 |
| Davies-Bouldin | 1.0177 | 1.0164 | 1.0143 |

**Transitions.**
- *Scenario A:*
  - customer 16446 moves from High-Value Loyal to Inactive Low-Value;
  - 10 other customers change segment although their own RFM did not change;
  - customer 12346 drops out.
- *Scenario B:*
  - most moves are towards higher-value segments: 41 customers from Inactive
    Low-Value to Established Repeat, and 21 from Established Repeat to
    High-Value Loyal;
  - 10 customers drop out.

**Why unchanged customers move.** The scaler and the cluster centres are
refitted, so customers near a boundary can change segment.

**Segment profiles** (medians: recency in days, invoices, monetary; then the
value share):

| Segment | Original | A | B |
|---|---|---|---|
| High-Value Loyal | 699 · 9 d · 10 · £3,683.26 · 64.38% | 699 · 9 d · 10 · £3,683.26 · 64.39% | 722 · 9 d · 10 · £3,559.04 · 65.12% |
| Established Repeat | 1,159 · 53 d · 4 · £1,358.74 · 23.97% | 1,164 · 53 d · 4 · £1,352.38 · 23.64% | 1,188 · 55 d · 4 · £1,310.99 · 23.47% |
| Recent Low-Value | 878 · 19 d · 2 · £439.55 · 5.19% | 874 · 19 d · 2 · £437.75 · 5.31% | 863 · 19 d · 2 · £429.84 · 5.21% |
| Inactive Low-Value | 1,598 · 182 d · 1 · £299.68 · 6.46% | 1,596 · 183 d · 1 · £298.71 · 6.65% | 1,551 · 185 d · 1 · £288.97 · 6.20% |

**Commercial interpretation.** It holds in both scenarios. Seven profile
checks pass for every scenario:
- High-Value Loyal is the most recent, most frequent and highest-value
  segment, and has the largest value share;
- Inactive Low-Value is the least recent;
- Established Repeat has more invoices than Recent Low-Value;
- Recent Low-Value is more recent than Established Repeat.

**Exceptional customers.**

| Customer | Original | A and B |
|---|---|---|
| 16446 | High-Value Loyal; recency 1 day, 2 invoices, £168,472.50 | Inactive Low-Value; 206 days, 1 invoice, £2.90 |
| 12346 | Established Repeat; 326 days, 1 invoice, £77,183.60 | No eligible purchases |

Customer 15749 keeps its segment (Established Repeat) but its value falls from
£44,534.30 to £24,850.90. The other seven High-Value Loyal customers with large
likely-cancelled lines keep their segment. See
`affected_customer_case_studies.csv`.

## 5. Prediction results

### 5.1 Effect on the cohorts

| Scenario | Cohort | Customers | Leaving | Changed features | Changed target | Zero-target share |
|---|---|---|---|---|---|---|
| Original | Training | 2,630 | — | — | — | 50.27% |
| Original | Testing | 2,783 | — | — | — | 38.23% |
| A | Training | 2,629 | 1 (12346) | 3 | 0 | 50.25% |
| A | Testing | 2,783 | 0 | 0 | 4 | 38.23% |
| B | Training | 2,625 | 5 | 306 | 88 | 50.17% |
| B | Testing | 2,779 | 4 | 306 | 151 | 38.18% |

Lines removed per window, Scenario A:

| Window | Lines | Value | Note |
|---|---|---|---|
| Training features | 7 | £99,366.00 | Includes customer 12346's £77,183.60 line |
| Training target | 0 | £0.00 | Customer 15769's £1,326.00 line (bought 24 Aug 2011) was cancelled on 22 Sep 2011, after the testing cutoff, so it was **kept** |
| Testing features | 0 | £0.00 | The same line, cancelled after this cutoff, was **kept** |
| Testing target | 7 | £12,186.96 | — |

In Scenario B, the time-limited review removed fewer lines than full hindsight
would have:
- 213 fewer in the training features;
- 111 fewer in the training target;
- 143 fewer in the testing features.

These cancellations happened after the cutoff. In the other direction, 10
lines in the training features (1 in the testing features) were unique matches
with the records available at the cutoff, but become ambiguous once later
records add competing candidates. They are removed, because the analysis may
only use what was known at the cutoff. Customer
16446's large line (9 Dec 2011) falls outside every prediction window, so this
customer's prediction records are unaffected.

### 5.2 Performance on each scenario's own cohort and target

| Model | Original MAE | A MAE | B MAE | Original R² | A R² | B R² |
|---|---|---|---|---|---|---|
| Median Baseline | £902.75 | £898.37 | £892.41 | −0.042 | −0.043 | −0.042 |
| Multiple Linear Regression | **£623.41** | **£615.80** | **£612.27** | 0.592 | 0.649 | 0.652 |
| Random Forest | £667.22 | £662.13 | £659.94 | 0.461 | 0.488 | 0.481 |

RMSE for linear regression is £2,809.27 (original), £2,577.17 (A) and
£2,556.60 (B).

**These errors are not directly comparable.** The scenarios use different
targets, and in B slightly different customers. A lower error can come from an
easier target rather than a better model.

### 5.3 Common test customers: separating the effects

Comparing the four combinations of models, features and target on the same
customers separates three effects:
- **Target effect:** original models on original features, scored against the
  original target and then the adjusted target.
- **Feature effect:** the same original models, given the adjusted features
  instead.
- **Refit effect:** experimental models on the adjusted features, compared with
  the original models on the same inputs.

| Scenario | Model | Original | Target effect | Feature effect | Refit effect | Final |
|---|---|---|---|---|---|---|
| A (2,783) | Linear | £623.41 | −£4.38 | £0.00 | −£3.22 | £615.80 |
| A | Random Forest | £667.22 | −£4.38 | £0.00 | −£0.71 | £662.13 |
| B (2,779) | Linear | £624.15 | −£8.01 | −£0.84 | −£3.03 | £612.27 |
| B | Random Forest | £668.01 | −£8.31 | −£0.53 | +£0.78 | £659.94 |

On the same inputs and the same adjusted target, refitting the linear model
lowers its RMSE noticeably:

| Scenario | Original model RMSE | Refitted model RMSE | Original R² | Refitted R² |
|---|---|---|---|---|
| A | £2,763.04 | £2,577.17 | 0.597 | 0.649 |
| B | £2,744.30 | £2,556.60 | 0.599 | 0.652 |

Most of the MAE change comes from the adjusted target, not from better
models.

### 5.4 Experimental linear coefficients (descriptive)

| Scenario | Recency | Frequency | Monetary | Intercept |
|---|---|---|---|---|
| Original | +0.57 | 89.36 | 0.470 | −241.60 |
| A | +1.09 | 25.29 | 0.591 | −226.03 |
| B | +1.14 | 27.42 | 0.591 | −231.78 |

Removing the training-window lines of customers such as 12346 changes the
fitted frequency coefficient markedly; the recency coefficient stays positive.
These are conditional associations, not causal effects.

### 5.5 Hypothesis tests on the adjusted test cohorts (supplementary)

| Scenario | H1 ρ | H2 ρ | H3 ρ | H1–H3 decision (Holm) | H4 mean difference [95% CI] | H4 p | H4 decision |
|---|---|---|---|---|---|---|---|
| Original | −0.3167 | 0.4702 | 0.5280 | Reject H0 | −£43.82 [−£74.79, −£18.01] | 0.9959 | Not supported |
| A | −0.3167 | 0.4703 | 0.5280 | Reject H0 | −£46.33 [−£83.65, −£15.78] | 0.9906 | Not supported |
| B | −0.3163 | 0.4710 | 0.5286 | Reject H0 | −£47.67 [−£87.14, −£16.65] | 0.9903 | Not supported |

All Holm-adjusted p-values for H1–H3 are below 1e-65.

## 6. Do the main research conclusions remain supported?

| Conclusion | Supported in A and B? |
|---|---|
| Four segments with the same commercial meaning | **Yes.** ARI 0.993 and 0.943; all profile checks pass; silhouette and Davies-Bouldin almost unchanged |
| K = 4 is a business-oriented compromise, not the statistical optimum | Not re-tested for other K; the K = 4 internal scores are essentially unchanged |
| Multiple Linear Regression is the best observed model by test MAE | **Yes**, in every scenario and on common customers; ranking Linear < Random Forest < Baseline unchanged |
| H1–H3 supported | **Yes**; correlations change by less than 0.001 |
| H4 not supported | **Yes**; Random Forest still has the higher error |

**Implications.**

- *Customer level.* The likely-cancelled purchases matter for individual
  customers, especially 16446 and 12346. Their official segment and value
  should be read with the cancellation flag, as the dashboard already does.
- *Segment value.* Excluding likely-cancelled lines lowers the High-Value Loyal
  segment's gross value (from £5,625,297.62 to £5,444,656.24 in A). Its value
  share hardly changes, because other segments also lose value.
- *Prediction.* Cleaner training data mainly reduces large errors (RMSE). The
  effect on MAE is small, and the model ranking does not change.

## 7. Limitations

- Likely matches are inferred. Some could be wrong, and partial or split
  returns are never matched; Scenario B is therefore not a complete net
  measure.
- The £1,000 threshold is a heuristic. Other thresholds were not tested apart
  from "all likely matches" (B).
- Only K = 4 was refitted. The choice of K, the stability analyses and the
  top-1% sensitivity analysis of notebook 04 were not repeated.
- One random state and one temporal split, as in the original. The small MAE
  differences (£3–12) have no uncertainty estimate apart from the H4 bootstrap,
  and should not be read as a meaningful improvement in model quality.
- The test-target review stops at 9 Dec 2011 (exclusive), the data's last day,
  so cancellations recorded on that day cannot adjust test targets.
- Results describe one retailer in 2010–2011.

## 8. Output files (`outputs/sensitivity/`)

| File | Content |
|---|---|
| `scenario_summary.csv` | Excluded lines, value, invoices, customers per scenario |
| `segmentation_comparison.csv` | Customers, ARI, segment changes, silhouette, Davies-Bouldin, inertia |
| `segment_profiles.csv` | Sizes, medians and value shares per segment and scenario |
| `segment_interpretation_checks.csv` | Commercial profile checks |
| `cluster_transitions.csv` | Original → adjusted segment counts, including drop-outs |
| `affected_customer_case_studies.csv` | Ten Scenario A customers: original and adjusted RFM and segment |
| `affected_customer_prediction_records.csv` | Cohort records that changed in A (and 16446/12346 in B) |
| `prediction_window_exclusions.csv` | Lines removed per cohort window, versus full hindsight |
| `prediction_cohorts.csv` | Cohort sizes, changes, zero-target shares |
| `predictive_model_comparison.csv` | MAE, RMSE, R² on own cohorts and on common customers |
| `experimental_linear_coefficients.csv` | Coefficients of the experimental linear models |
| `hypothesis_comparison.csv` | H1–H4 repeated on each scenario |
| `key_results.json` | Headline numbers |
| `segment_shares_by_scenario.png`, `cluster_transitions.png`, `prediction_mae_comparison.png` | Figures |
