# EHR Clinical Analytics Platform

**Healthcare data engineering | PostgreSQL analytics | Streamlit dashboard | Python**

A local, privacy-conscious pipeline and dashboard for MIMIC-derived electronic health record (EHR) data:

1. **Preprocess** raw admission timelines into clean, chronologically ordered patient records.
2. **Load** them into a PostgreSQL database (about 200k patients, 490k admissions, 27M lab results, 33M medication events).
3. **Explore** the data in a multipage Streamlit dashboard where every number comes from a visible SQL query.

> **Status:** all six dashboard pages are built and run on the full dataset (Hospital Overview, Medication Analytics, Lab Results Analytics, Transfers & Patient Journeys, Data Quality & ETL, Patient Cohort Explorer). A new machine is set up with one command, `python setup_data.py` (see [SETUP.md](SETUP.md)). Remaining work is listed under [Project status](#project-status).

### Data at a glance

| Table | Rows loaded |
|---|---:|
| patients | 201,117 |
| admissions | 491,699 |
| lab_results | 27,241,023 |
| medications (orders and stops) | 32,836,667 |
| transfers | 3,117,189 |
| clinical_notes | 1,326,988 |
| microbiology | 1,347,189 |
| **total** | **66,561,872** |

Built from one MIMIC-derived file, `mimic_adm_timeline_text_train.jsonl.zst` (about 1.9 GB compressed).

## Safety and privacy first

- **Everything runs locally.** The dashboard binds to `localhost`, sends no telemetry, and calls no external APIs.
- **No MIMIC data is in this repository.** Raw data, processed output (`output.jsonl`) and `.env` are git-ignored. Only a tiny synthetic sample (`data/synthetic_sample.jsonl`) is tracked.
- **Read-only access.** The dashboard connects as a dedicated `ehr_dashboard` role: SELECT only, read-only transactions, 15 s statement timeout, no access to `clinical_notes`. The app refuses to start as a superuser.
- **Aggregates only.** No patient identifiers, individual encounters or note text are ever displayed.
- **Provisional disclosure controls** (not proof of MIMIC/PhysioNet compliance): counts under 11 are suppressed or merged, complementary suppression where exact counts are shown, breakdown and filtered counts rounded to the nearest 5, filter-differencing check, statistics require 30 or more values, no min/max shown.
- Filter values are sent as bind parameters. There is no free-form SQL input.

You must hold the appropriate PhysioNet credentials to use MIMIC data. This project does not provide or redistribute it.

## Architecture

`setup_data.py` runs this whole pipeline in order; each stage can also be run on its own.

```text
Compressed MIMIC timelines (.jsonl.zst)           (local only, git-ignored)
        |  src/format.py            parse labs/meds/transfers/notes, deduplicate, order
        v
output.jsonl                                      (local only, git-ignored)
        |  src/load_to_sql.py       batched, transactional, resumable import
        v
PostgreSQL: ehr_analytics (7 tables, public schema)
        |  sql/analytics/*.sql      precomputed AGGREGATE-ONLY summaries (analytics schema)
        v
sql/queries/<page>/*.sql            readable page queries ({{ base }} / {{ where }} templates)
        |  repositories -> presenters -> charts
        v
dashboard/ (Streamlit, Plotly)      each card has SQL | Table | Chart tabs
```

Layers, all in `src/ehr_analytics/`:

| Layer | Responsibility |
|---|---|
| `db.py`, `sql_loader.py` | read-only engine; loads and renders `.sql` templates |
| `filters.py` | whitelisted filters turned into bind parameters |
| `repositories/` | run a query, return data plus the exact SQL and parameters |
| `presenters/` | apply privacy rules and formatting |
| `privacy.py` | suppression, rounding, differencing checks |
| `charts/` | pure Plotly functions (light and dark themes) |

Precomputed summaries exist because scanning 27M to 33M rows per click is too slow. They store only counts and quartiles by drug or test, unit, admission type, age band, year and day of stay.

## SQL showcase

The queries use CTEs, window functions (`ROW_NUMBER`, `FIRST_VALUE`), `FILTER (WHERE ...)`, `GROUPING SETS` with `GROUPING()`, `PERCENTILE_CONT`, `width_bucket` histograms, `HAVING`, `EXISTS`, and `string_agg`. Open any card's **SQL** tab in the dashboard to see the exact query behind it.

## Dashboard pages

| Page | What it shows | Status |
|---|---|---|
| **Hospital Overview** | admissions, length of stay, admission types, discharge destinations, anchor-age groups | done |
| **Medication Analytics** | top drugs, orders vs stops, utilization, drug explorer (routes, spelling variants), co-ordering pairs and lift | done |
| **Lab Results Analytics** | most common tests, results by day of stay and year, value distributions, flag and value-type breakdown | done |
| **Transfers & Patient Journeys** | busiest care units, hours per stay, where patients go next (flow heatmap), most common journeys, units visited per admission | done |
| **Data Quality & ETL** | rows loaded, 31 automated data-quality checks (with where each problem comes from), summaries-vs-source reconciliation, lab parsing outcomes, known preprocessing issues | done |
| **Patient Cohort Explorer** | combine gender, age, race (grouped), insurance, admission type and discharge filters; compare the cohort with all admissions (mix, stay length, in-hospital deaths) | done |
| **Methods & Privacy** | definitions, disclosure controls, security notes, known data quirks | done |

## Project status

Done:

- All six pages, built and checked against the full dataset (summaries reconcile with the source tables).
- One-command setup (`setup_data.py`) and a step-by-step guide (`SETUP.md`), tested from a fresh Python environment.
- **Preprocessing fixes applied and the data reloaded.** `src/format.py` now stores the source's `nan` lab results as result type `missing` and keeps drug-name casing (`tests/test_format.py`). The reload was compared with the previous one: every table's row count matched, and row checksums differed only by those two fixes.
- 266 automated tests passing (synthetic data, plus opt-in checks against the real database).

Not done yet:

- **No screenshots.** They should be made from a synthetic database, never real data.
- **Privacy rules are provisional.** They have not been formally reviewed.
- The **Patient Cohort Explorer** filters on demographics and admission fields only. Filtering by diagnoses, labs or medications needs summaries that have not been built.
- **Lab medians ignore the dashboard filters** (precomputed over all admissions), and the lab day-of-stay and histogram views ignore the year filter.

### Known data quirks (found in the source file)

- **Every lab is flagged "abnormal"** (27.2M of 27.2M), so an abnormal rate cannot be computed. The dashboard reports it as "Not estimable".
- **About 578,000 lab results have no value** (the source wrote the text `nan`). They are stored as result type `missing` and counted as *missing results*, not text findings.
- **Lab names that differ only by capitalisation are merged** in the summaries (for example "Mesothelial cells" and "Mesothelial Cells").
- **Drug names keep the source casing.** An earlier version of `format.py` title-cased them (`D5Ns` for D5NS); this was fixed and the data reloaded.
- **Exact-duplicate events are removed during preprocessing** (same time, type and text): 3,865,177 events, almost all medication events (about 10% of them) plus some microbiology rows. Genuine repeats cannot be told apart from duplicates, so this is documented rather than changed.
- **Patient demographics are first/last-wins per batch.** A few patients (about 9 in 200,000) have different race, insurance or marital status on different admissions in the source; the loader keeps one of them, and which one can depend on the batch size.
- 132 admissions lack admit/discharge times and 157 have a discharge before admission. They are excluded from length-of-stay statistics only and are never modified or deleted.
- MIMIC shifts dates per patient, so calendar years are not real. Day of stay is the meaningful time axis.

## Setup

**Full step-by-step guide, including troubleshooting: [SETUP.md](SETUP.md).**

### Quick start

Requires Python 3.11 or newer, PostgreSQL (developed on 18), and your own credentialed access to the MIMIC-derived data file.

1. Install the packages: `python -m venv .venv`, activate it, then `pip install -r requirements.txt`.
2. Put `mimic_adm_timeline_text_train.jsonl.zst` in the `Compressed Raw Data/` folder.
3. Copy `.env.example` to `.env` and replace the two `change-me` passwords (`.env` is git-ignored).
4. Build everything with one command (2 to 4 hours; safe to re-run if interrupted):

   ```bash
   python setup_data.py                # or: python setup_data.py --sample 2000  (5-minute trial)
   ```

5. Start the dashboard: `streamlit run dashboard/app.py`, then open http://localhost:8501.

### Manual setup (what `setup_data.py` does)

```bash
python src/format.py               # compressed raw data -> output.jsonl (large, local only)
psql -d ehr_analytics -f sql/schema.sql   # after: CREATE DATABASE ehr_analytics;
python src/load_to_sql.py          # import into PostgreSQL (batched, resumable)
```

Then create the dashboard role and summaries. Review each file first, then run as a PostgreSQL administrator:

```bash
psql -d ehr_analytics -f sql/admin/001_dashboard_role.sql     # then: \password ehr_dashboard
psql -d ehr_analytics -f sql/analytics/001_schema_and_views.sql
psql -d ehr_analytics -f sql/analytics/002_medication_summaries.sql
psql -d ehr_analytics -f sql/analytics/003_grants.sql
psql -d ehr_analytics -f sql/analytics/004_lab_summaries.sql   # about 12 minutes
psql -d ehr_analytics -f sql/analytics/005_data_quality.sql    # Data Quality page
psql -d ehr_analytics -f sql/analytics/006_transfer_summaries.sql  # Transfers & Journeys page
```

Put the `ehr_dashboard` password in `.env` as `DASHBOARD_DB_PASSWORD`. Summary files can be rebuilt with the `refresh_*` and `drop_lab_summaries.sql` scripts.

### Run the dashboard

```bash
streamlit run dashboard/app.py
```

Open http://localhost:8501. Pages whose summaries have not been built show a setup message instead of failing.

## Tests

```bash
pytest
```

266 tests: SQL queries checked against hand-computed results, privacy rules, chart and presenter logic, headless runs of every dashboard page, and the preprocessing parsers.

They run against a **synthetic** database named `ehr_analytics_test` (create it with `sql/admin/002_test_database.sql` on Windows, or `CREATE DATABASE ehr_analytics_test;` elsewhere). The tests refuse to run against any other database and never touch real data. Tests that need the synthetic database are skipped if it is missing. Opt-in checks against the real database: set `RUN_LIVE_DB_TESTS=1`, then run `pytest`.

## Repository layout

```text
setup_data.py         one-command build: raw file -> database -> summaries (see SETUP.md)
SETUP.md              step-by-step setup guide for a new machine
Compressed Raw Data/  put the raw data file here (git-ignored except a short note)
dashboard/            Streamlit app: app.py, views/ (pages), components/
.streamlit/           Streamlit settings (binds to localhost only)
src/ehr_analytics/    analytics package (db, filters, privacy, repositories, presenters, charts)
src/format.py         raw timelines -> cleaned JSONL
src/load_to_sql.py    JSONL -> PostgreSQL
src/*.py              diagnostics (inspect_mimic, validate_output, analyze_lab_failure)
sql/schema.sql        table definitions and indexes
sql/admin/            dashboard role and test database
sql/analytics/        precomputed summary views (aggregate-only)
sql/queries/          one folder of readable queries per dashboard page
tests/                pytest suite (synthetic data only)
data/synthetic_sample.jsonl   synthetic example record
patient_checker.py    small script for inspecting a few records
```

## Limitations

- Orders are not confirmed administrations, and names are never merged or mapped to a standard vocabulary.
- No reference ranges are inferred, so lab abnormality is only what the source flag says.
- Nothing here is clinical decision support. It is a data-engineering and analytics demonstration.

## Author

**Jonathan Betancourt**, Computer Science, University of Florida

Research interests: Healthcare Data Science, Biomedical Informatics, Machine Learning, Computational Genomics

[GitHub](https://github.com/jbetancourt589) | [LinkedIn](https://www.linkedin.com/in/jonathan-a-betancourt)
