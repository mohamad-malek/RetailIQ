# RetailIQ architecture guide

RetailIQ v1.0 — Academic Edition. This guide explains how the dashboard code
is organised, how data moves through it and why it was built this way. It is
written for students preparing an educational explanation or a university
defence.

---

## 1. The big picture

The project has two separate parts:

1. **The analysis** (`notebooks/01`–`05`) was run once. It cleaned the data,
   computed RFM, trained the models and **exported** the results as CSV files
   and `.joblib` model files. A supplementary notebook 06 later refitted the
   segmentation and the models in a separate experiment without
   likely-cancelled purchase lines; its results are in `outputs/sensitivity/`
   and never replace the official exports.
2. **The dashboard** (`dashboard/`) only **reads** those exports. It never
   changes them, never re-cleans the data and never retrains a model.

Inside the dashboard there are three layers:

| Layer | Folder | Job | Uses Streamlit? |
|---|---|---|---|
| Services | `services/` | Load and check files; filter, aggregate and calculate | Only for caching |
| Components | `components/` | Reusable pieces of user interface | Yes |
| Views | `views/` | Arrange one page or one tab | Yes |

Keeping calculations in services means they can be tested without a browser,
and the same calculation can be reused by several pages.

```
notebooks ──export──► data/processed, outputs/tables, models
                             │
                             ▼
                 services/data_service.py   (cached, validated loading)
                             │
          ┌──────────────────┼───────────────────┐
          ▼                  ▼                   ▼
   other services     prediction_service   cancellation_service
 (filters, summaries)  (model inference)    (likely matches)
          └──────────────────┼───────────────────┘
                             ▼
                views/  (one module per page/tab)
                             │  uses
                             ▼
                components/  (headers, cards, charts, tables, downloads)
                             │
                             ▼
                          browser
```

---

## 2. File inventory

### Entry point and configuration

| File | Responsibility |
|---|---|
| `dashboard/app.py` | Page settings, CSS, logo, navigation, sidebar footer; runs the selected page |
| `.streamlit/config.toml` | Light and dark theme colours, fonts, sizes; server settings |
| `dashboard/assets/styles.css` | Page width, side margins, caption contrast |
| `dashboard/assets/logo.svg`, `logo_icon.svg` | Logo (large and collapsed sidebar) |

### Components (`dashboard/components/`)

| File | Responsibility | Important functions |
|---|---|---|
| `navigation.py` | Registers the eight pages in two sections | `build_navigation()` |
| `layout.py` | Page structure | `page_header`, `section_header`, `panel`, `card_grid`, `key_findings`, `show_data_error`, `empty_state`, `escape_markdown` |
| `metrics.py` | Number formats and KPI cards | `format_currency`, `format_compact_currency`, `format_count`, `format_days`, `format_p_value`, `metric_card`, `metric_row` |
| `charts.py` | Shared Plotly style and chart builders | `style_figure`, `render_chart`, `monthly_bar_chart`, `share_comparison_chart`, `ranked_bar_chart` |
| `model_charts.py` | Charts of stored test predictions | `actual_vs_predicted`, `error_histogram` |
| `tables.py` | Column formats for tables | `money_column`, `count_column`, `share_column`, `date_column` |
| `filters.py` | Filter widgets with a reliable reset | `widget_key`, `reset_button`, `range_inputs` |
| `downloads.py` | Download buttons that build files only on click | `csv_download`, `text_download` |
| `review.py` | Shared explanation of the cancellation review | `matching_method` |
| `theme.py` | Chart colours and segment/model colour maps | `PALETTE`, `SEGMENT_COLORS`, `MODEL_COLORS`, `SEGMENT_BADGES` |

### Services (`dashboard/services/`)

| File | Responsibility | Important functions |
|---|---|---|
| `data_service.py` | Find, read, validate and cache every export | `load_table`, `load_sensitivity_table`, `load_processed`, `load_purchases`, `load_customers`, `load_segmentation_artifact`, `load_reviewed_transactions`, `validate_frame`, `DataError` |
| `cancellation_service.py` | Infer likely cancellation matches | `review_cancellations`, `exceptional_pairs`, `status_breakdown` |
| `purchase_service.py` | Purchase Analytics filters and aggregates | `apply_filters`, `summarize_kpis`, `monthly_trend`, `market_performance`, `product_performance` |
| `insights_service.py` | Short descriptive sentences | `purchase_insights` |
| `export_service.py` | CSV bytes and file names | `to_csv_bytes`, `export_filename` |
| `filtering.py` | Small shared filters | `within`, `contains_text`, `range_errors` |
| `customer_service.py` | Explorer, Customer 360, review notices | `filter_customers`, `selection_summary`, `segment_overview`, `review_candidates`, `build_profile`, `review_notice` |
| `prediction_service.py` | Load, check and run the prediction models | `load_artifact`, `validate_artifact`, `verify_reproduction`, `predict`, `input_errors`, `input_warnings`, `example_scenarios`, `evaluation_windows` |
| `campaign_service.py` | Campaign templates and audiences | `TEMPLATES`, `INDICATORS`, `review_flags`, `build_audience`, `audience_summary`, `audience_export`, `campaign_brief` |
| `evaluation_service.py` | Model Evaluation calculations | `spearman_tests`, `holm`, `paired_bootstrap`, `reproduction_checks`, `errors_by_outcome`, `linear_terms`, `cluster_centres`, `cancellations_in_cohorts`, `cancellation_robustness`, `conclusions_hold` |
| `quality_service.py` | Data Quality Center | `field_table`, `overlap_facts`, `cleaning_stages`, `reconciliation`, `threshold_context`, `filter_negatives` |

### Views (`dashboard/views/`)

| Page (URL) | Page module | Tab modules |
|---|---|---|
| Executive Overview (`/`) | `overview.py` | — |
| Purchase Analytics (`/purchases`) | `purchase_analytics.py` | — |
| Customer Intelligence (`/customers`) | `customer_intelligence.py` | `customer_segments.py`, `customer_explorer.py`, `customer_360.py` |
| Predictive Intelligence (`/predictions`) | `predictive_intelligence.py` | `prediction_performance.py`, `prediction_history.py`, `prediction_simulator.py` |
| Marketing Strategy (`/marketing`) | `marketing_strategy.py` | `marketing_templates.py`, `campaign_planner.py` |
| Model Evaluation (`/evaluation`) | `model_evaluation.py` | `evaluation_clustering.py`, `evaluation_prediction.py`, `evaluation_hypotheses.py`, `evaluation_sensitivity.py` |
| Data Quality Center (`/data-quality`) | `data_quality.py` | `quality_dataset.py`, `quality_cleaning.py`, `quality_review.py` |
| About & Methodology (`/methodology`) | `methodology.py` | — |

Each page module has a `render()` function. Pages with tabs first load all
their data into a small *dataclass* (for example `CustomerData`,
`PredictionData`, `MarketingData`, `EvaluationData`, `QualityData`) and pass it
to every tab, so the files are read once per run.

### Tests (`dashboard/tests/`)

| File | Covers |
|---|---|
| `test_foundation.py` | File validation, chart styling, chart colour contrast |
| `test_cancellation_service.py`, `test_purchase_service.py` | Phase 1 services |
| `test_customer_service.py`, `test_prediction_service.py` | Phase 2 services |
| `test_campaign_service.py`, `test_evaluation_service.py`, `test_quality_service.py` | Phase 3 services |
| `test_cancellation_robustness.py` | Supplementary sensitivity summary: figures against the CSV files, rejected inputs, Model Evaluation text, page without the files |
| `test_app.py`, `test_app_phase2.py`, `test_app_phase3.py`, `test_app_phase4.py` | Pages with Streamlit `AppTest` |
| `helpers.py` | Independent reference calculations with the `csv` module |

---

## 3. Data flow, step by step

1. A view calls a loader, for example `load_customers()`.
2. `data_service` builds the path (`data/processed/segmented_customers.csv`),
   reads the file's modification time and calls the cached `read_csv`.
3. The frame is checked by `validate_frame` against `SCHEMAS`: the file must
   exist, have rows, contain the expected columns with the expected types and
   have no blanks in required columns. Identifiers such as `CustomerID` and
   `StockCode` are read as text so that "85123A" stays intact.
4. If anything is wrong, a `DataError` with a readable message is raised. The
   view catches it, shows the message with `show_data_error` and stops, so the
   page never crashes.
5. Services turn the frames into what the page needs (filters, summaries,
   audiences, checks). They return pandas objects and never draw anything.
6. Components draw cards, charts and tables in a consistent style.

**Official figures are displayed, not recalculated.** Segment summaries,
model metrics and hypothesis results come straight from the exports. Where the
dashboard does compute something (filters, Customer 360, reconciliation,
reproduction checks), tests compare it with the exports or with an independent
calculation.

---

## 4. Model loading and inference

### Prediction models (`models/purchase_prediction_models.joblib`)

1. `load_artifact()` reads **only** the fixed project path, because
   `joblib.load` can run code and must only be used on trusted files.
2. `validate_artifact()` checks the bundle: the three models, the feature
   names **in order** (Recency, Frequency, Monetary), `lookback_days = 180`,
   `forecast_days = 90`, both cutoff dates and the clipping setting.
3. `verify_reproduction()` predicts the stored test cohort again and compares
   with `test_predictions.csv`. A difference above £0.01 (for example after a
   scikit-learn upgrade) stops the model from being used.
4. The checked artifact is cached with `st.cache_resource`.

**Inference** (`predict(artifact, inputs)`):

- Inputs must describe a **180-day** window: recency 1–180 whole days,
  frequency ≥ 1, monetary > 0. `input_errors` rejects impossible values;
  `input_warnings` flags unusual but possible ones by comparing them with the
  training cohort.
- Columns are put into the fitted order, each model predicts, and negative
  outputs are set to £0, exactly as in notebook 05. Both the clipped and the
  raw values are returned so the page can explain the clipping.
- The estimate is gross purchase value over the following **90 days** for
  hypothetical inputs. It is not a forecast for a real, current customer.

**Never mix the two RFM definitions.** Segmentation RFM covers the whole
period (recency at 10 Dec 2011); prediction RFM covers 180 days before a
cutoff. The code never passes segmentation data to the models, and export
column names state the basis (`..._FullPeriod...` or `..._180d`).

### Segmentation model (`models/kmeans_model.joblib`)

`load_segmentation_artifact()` reads the bundle (model, scaler, PCA, settings)
with `st.cache_resource`. It is used to show the scaler parameters, the
cluster centres, the PCA variance and a check that the saved model reproduces
all 4,334 exported assignments (`log1p` → saved scaler → saved model). It is
never refitted.

---

## 5. Caching

| What | Mechanism | Cache key |
|---|---|---|
| Every CSV | `st.cache_data` on `read_csv` | Path and file modification time |
| Observation window | `st.cache_data` | File modification time |
| Cancellation review | `st.cache_data` on `_reviewed` | Modification times of both transaction files |
| Prediction artifact | `st.cache_resource` | Model and prediction file times |
| K-Means artifact | `st.cache_resource` | File modification time |
| PCA variance | `st.cache_data` | File modification time |
| Simulator training reference | `st.cache_resource` | Training data |
| Paired bootstrap (10,000 resamples) | `st.cache_data` | Test predictions and iterations |
| Random Forest importances | `st.cache_data` | Identity of the loaded artifact |

Because the modification time is part of the key, a re-exported file is read
again automatically. `cache_data` returns a copy, which protects the cached
frame from accidental changes; `cache_resource` shares one object, which suits
models.

Measured with warm caches (Phase 4), every page opens in under 0.6 seconds
and every widget interaction tested reruns in under 0.4 seconds, apart from
Purchase Analytics filtering (about 0.35–0.6 seconds over 391,153 lines).

**Downloads** pass a function to `st.download_button`, so the file is only
built when it is clicked.

---

## 6. Session state

- **Persistent widgets.** Filters and inputs use `persist_state="session"`, so
  they keep their values when the user moves to another page and back.
- **Reliable reset.** Each filter group has a scope (`pa` Purchase Analytics,
  `ce` Customer Explorer, `ph` prediction history, `cp` Campaign Planner, `dq`
  Data Quality) and a counter `"{scope}_filter_generation"`. Widget keys end
  with that number, for example `cp_limit_0`. *Reset filters* increases the
  counter, so new widgets appear at their defaults. This avoids conflicts
  between widget defaults and values stored in Session State.
- **Template-specific defaults.** The planner's segment selector key includes
  the template (`cp_segments_winback_0`), so choosing a template starts with
  its own recommended segment.
- **Not reset on purpose:** the campaign template and name, the selected
  Customer 360 customer and the simulator inputs (the simulator has its own
  reset button).

---

## 7. Navigation

`build_navigation()` registers callable pages with `st.Page` in two sections,
*Business Intelligence* and *Research & Validation*, and passes
`expanded=True` so all eight items are always listed (never hidden behind
"View more"). Each page has a fixed `url_path`, so it can be bookmarked. The
sidebar footer is drawn in `app.py` after navigation and shows only the
product identity; academic details are on the About & Methodology page.

---

## 8. Theme architecture

- **Native elements** (text, cards, tables, badges, alerts, formulas) follow
  the light or dark theme defined in `.streamlit/config.toml`. `base = "dark"`
  is the default; users can switch under *Settings*.
- **Charts** use Streamlit's Plotly theme for fonts, axes and grids, and
  **fixed mid-tone colours** from `components/theme.py` for data series.
  Each colour has at least 3:1 contrast with the page and card backgrounds of
  both themes (tested).
- **Why fixed colours (v1.0 change).** Up to v1.3 the charts used Streamlit's
  placeholder colours `#000001`–`#000005`, which the browser swaps for the
  theme palette. Reading the Streamlit 1.67.0 frontend showed that, after a
  theme switch, the swap is applied to the figure that was already swapped, so
  the old theme's series colours stay until the page reloads. Fixed colours
  remove that dependency.
- **CSS** is kept minimal: page width and side margins, and captions drawn at
  80% of the current text colour for better contrast in Light Mode.

---

## 9. Safety rules built into the code

- Exports and models are read-only; there is no write path to them.
- Only fixed project paths are loaded with `joblib`.
- Cancellation flags are retrospective and are never model inputs.
- Values shown in Markdown are escaped (`escape_markdown`) so characters such
  as `$` or `*` in product names cannot change the formatting.
- Empty selections show an explanation instead of empty charts; reversed
  ranges show an error message instead of a result.
