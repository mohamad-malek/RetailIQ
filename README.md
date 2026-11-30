# RetailIQ — Marketing Intelligence Platform

**RetailIQ v1.0 — Academic Edition.** The academic release that follows
development version v1.3. It is a research and teaching application, not a
production system.

RetailIQ turns a year of online-retail transactions (2010–2011) into marketing decision
support. It segments customers by their purchasing behaviour, estimates how
much they may buy in the next 90 days, tests the research hypotheses and shows
every result with its limitations.

## Research

**Title:** *E-Commerce Marketing Decision Support Through RFM-Based Customer
Segmentation and Future Purchase-Value Prediction*

| | |
|---|---|
| Student | Mohamad Malek |
| Supervisor | Ali Al Mosawi |
| University | Lebanese University, Faculty of Economics and Business Administration, First Branch |
| Specialization | Management Information Systems |
| Academic year | Fall 2026–2027 |

## Dashboard features

| Page | What it shows |
|---|---|
| Executive Overview | Headline figures, segment value, best observed model, disclosures |
| Purchase Analytics | Date, country and product filters; trends, markets, products, returns; CSV exports |
| Customer Intelligence | Segmentation, customer explorer, Customer 360 with review flags |
| Predictive Intelligence | Test performance, historical test explorer, prediction simulator |
| Marketing Strategy | Segment strategies, four campaign templates, campaign planner with audience CSV and Markdown brief |
| Model Evaluation | Clustering validation, prediction diagnostics, hypothesis tests, sensitivity |
| Data Quality Center | Raw quality issues, cleaning waterfall, reconciliation, cancellation review |
| About & Methodology | Research context, data, methods, formulas, architecture, limitations |

## Research workflow

1. **Data preparation** (notebook 01): quality checks, removal of duplicates,
   rows without a CustomerID and invalid prices; returns and non-merchandise
   lines set aside.
2. **Analysis** (notebooks 02–03): exploratory analysis and full-period RFM.
3. **Segmentation** (notebook 04): log1p, standardisation, K-Means with four
   segments.
4. **Prediction** (notebook 05): 180-day RFM features, 90-day purchase-value
   target, Median Baseline, Multiple Linear Regression and Random Forest.
5. **Evaluation** (notebooks 04–05): validation scores, stability, temporal
   testing, hypothesis tests, sensitivity analysis.
   Supplementary (notebook 06): cancellation sensitivity analysis, refitted
   in a separate experiment without changing the official results.
6. **Marketing decisions** (this dashboard): proposed strategies and
   reviewable audiences.

## Technology stack

Python 3.12, Streamlit 1.67.0, Plotly 7.2.0, pandas 3.1.1, NumPy, scikit-learn
1.9.1, SciPy, statsmodels and joblib. Exact versions are pinned in
`requirements.txt`. Tests use the standard-library `unittest` module and
Streamlit's `AppTest`.

## Project structure

```
MIS-DA-08/
├── data/
│   ├── raw/                 Online Retail.xlsx (original dataset)
│   └── processed/           cleaned purchases, returns, RFM, segments, prediction sets
├── notebooks/               01–05: the analysis pipeline; 06: supplementary
│                            cancellation sensitivity analysis
├── outputs/
│   ├── tables/              exported analytical results (CSV)
│   ├── figures/             exported notebook figures (PNG)
│   └── sensitivity/         supplementary results of notebook 06 (CSV, PNG, SUMMARY.md)
├── models/                  kmeans_model.joblib, purchase_prediction_models.joblib
├── dashboard/
│   ├── app.py               entry point
│   ├── requirements.txt     runtime dependencies only (used by Streamlit Community Cloud)
│   ├── components/          shared UI: layout, charts, metrics, filters, theme
│   ├── services/            data loading, validation and calculations
│   ├── views/               one module per page or tab
│   ├── assets/              logo and CSS
│   ├── tests/               automated tests
│   └── docs/                development log, architecture guide, verification
├── .streamlit/config.toml   light and dark themes, server settings
└── requirements.txt         full research environment (notebooks, Jupyter, tests)
```

## Installation

Requires **Python 3.12**. Clone the repository and work from its root folder.

There are two dependency files with identical pinned versions:

| File | Contents | Use it for |
|---|---|---|
| `requirements.txt` | Full research environment: dashboard, notebooks, Jupyter, statsmodels | Re-running the notebooks and the test suite |
| `dashboard/requirements.txt` | The dashboard's runtime packages only | Running or deploying the dashboard |

Linux and macOS:

```bash
python3.12 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

Windows (PowerShell):

```powershell
py -3.12 -m venv .venv
.venv\Scripts\pip install -r requirements.txt
```

Install `dashboard/requirements.txt` instead if you only need the dashboard.

The analytical exports and models in `data/processed/`, `outputs/` and
`models/` are part of the repository and must stay in place: the dashboard reads
them and never changes them. `scikit-learn` must remain at the pinned 1.9.1,
the version both saved models were created with.

## Launching the dashboard

From the project root, so that `.streamlit/config.toml` (themes) is used:

```bash
.venv/bin/streamlit run dashboard/app.py --server.address 127.0.0.1
```

On Windows, use `.venv\Scripts\streamlit` instead.

Then open http://127.0.0.1:8501. `--server.address 127.0.0.1` keeps the app
reachable from this computer only; without it, Streamlit also listens on the
local network. Switch between Light and Dark under
**⋮ → Settings → Theme**.

## Deploying to Streamlit Community Cloud

The repository is ready to deploy as it is: no secrets, databases or
environment variables are needed.

1. Push the repository to GitHub (public or private).
2. At https://share.streamlit.io, sign in with GitHub, create an app from the
   GitHub repository and enter:

   | Setting | Value |
   |---|---|
   | Repository | `<your-account>/<repository>` |
   | Branch | `main` |
   | Main file path | `dashboard/app.py` |
   | App URL | optional, for example `retailiq` |
   | Advanced settings → Python version | **3.12** |
   | Advanced settings → Secrets | leave empty |

3. Select **Deploy**. Community Cloud installs `dashboard/requirements.txt`,
   because a dependency file next to the entrypoint takes precedence over the
   one at the root, and reads the themes from `.streamlit/config.toml`.

Notes:

- The Python version cannot be changed after deployment; it requires deleting
  and redeploying the app.
- Community Cloud overrides some settings in `config.toml`; for example, it
  turns usage statistics on. The themes are not affected.
- If a page still shows old values after you push new data or models, reboot
  the app from its menu to clear the cache.
- Peak memory measured locally across all eight pages in one session was about
  570 MiB.

## Running the tests

```bash
.venv/bin/python -W error::UserWarning -m unittest discover -s dashboard/tests -t dashboard
```

The suite contains 206 tests and takes about one minute.

## Main analytical findings

- **Data:** 391,153 eligible purchase lines from 4,334 identified customers,
  18,402 invoices, 3,660 products and 37 countries; £8,737,227.64 historical
  gross purchase value.
- **Segments:** High-Value Loyal Customers are 16.13% of customers and 64.38%
  of gross purchase value. Four segments were chosen as a business-oriented
  compromise; two clusters scored better on the silhouette score (0.433
  against 0.336).
- **Prediction:** Multiple Linear Regression is the best observed model by test
  MAE (£623.41; RMSE £2,809.27; R² 0.592), ahead of Random Forest (£667.22)
  and the Median Baseline (£902.75).
- **Hypotheses:** H1–H3 are supported (recency, frequency and monetary value
  are associated with next-90-day spending, Holm-adjusted). H4 (Random Forest
  more accurate than Linear Regression) is not supported (p = 0.9959).
- **Cancellation review:** 16 large purchase lines (£281,348.56) have a likely,
  not confirmed, matching cancellation and remain in the official totals.
- **Supplementary cancellation sensitivity** (notebook 06,
  `outputs/sensitivity/`): excluding the 16 large likely-cancelled lines
  (Scenario A) or all 2,120 likely-cancelled lines, £356,895.48 (Scenario B),
  gives segment agreement ARI 0.993 and 0.943 with the official solution.
  Multiple Linear Regression remains the best observed model (MAE £615.80 and
  £612.27 against the adjusted targets), H1–H3 remain supported and H4 remains
  not supported. The adjusted MAE values are not evidence of a better model,
  and the original results remain the official primary results.

## Scientific limitations

- One UK retailer, December 2010 to December 2011. Results describe the past,
  not current customer behaviour.
- Identified customers only; rows without a CustomerID were removed.
- Gross purchase value is not net revenue or profit. Returns are reported
  separately and are not subtracted.
- Full-period RFM (segmentation) and 180-day RFM (prediction) are different
  and are never mixed.
- Retention priorities are heuristic. Marketing campaigns are proposals; no
  outcome has been measured.
- One chronological test split, customers present in both cohorts, and a model
  ranking chosen on the test cohort. Hypothesis tests show associations, not
  causes.
- Cancellation matches are inferred, not confirmed. The supplementary
  sensitivity analysis tests two exclusion scenarios with one random state and
  one time split; it does not replace the official results.

## Dataset attribution

Chen, D. (2015). *Online Retail* [Dataset]. UCI Machine Learning Repository.
https://doi.org/10.24432/C5BW33. Licensed under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

`data/raw/Online Retail.xlsx` is the original, unmodified file. The files in
`data/processed/`, `outputs/` and `models/` are derived from it and were
changed by this project: they were cleaned, filtered, aggregated and modelled
as described in notebooks 01–06. The CC BY 4.0 licence covers the dataset
only, not the code in this repository.

## Further documentation

- `dashboard/docs/ARCHITECTURE_GUIDE.md`: how the code is organised.
- `dashboard/docs/FINAL_VERIFICATION.md`: manual checks and reference values.
- `dashboard/docs/DEVELOPMENT_LOG.md`: decisions made in each phase.
