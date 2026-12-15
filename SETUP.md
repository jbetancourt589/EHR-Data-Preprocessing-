# Setting up the EHR Clinical Analytics dashboard

This guide takes you from a fresh computer to the same dashboard the project owner
runs, built from your own copy of the data. The work is done by one script,
`setup_data.py`; the rest of this guide installs what it needs.

**Time:** about 30 minutes of your own effort, then 2 to 4 hours of unattended
building. **Disk space:** about 40 GB free (12 GB cleaned data file, 12 GB
database, room to work).

---

## Before you start: data access

The dashboard is built from `mimic_adm_timeline_text_train.jsonl.zst` (about 1.9 GB),
a MIMIC-derived file. MIMIC's data use agreement requires **each person to have their
own credentialed PhysioNet access**. Get the file through your own access; do not
copy it from someone else, and never upload it anywhere.

Everything in this project runs on your own computer. Nothing is sent to the cloud.

---

## 1. Install the software

You need three programs.

| Program | Version | Where to get it |
|---|---|---|
| **Python** | 3.11 or newer | python.org/downloads. On Windows, tick **"Add python.exe to PATH"** in the installer. |
| **PostgreSQL** | 18 (16 or newer should work) | postgresql.org/download. The installer asks you to **choose a password for the `postgres` user. Write it down**: you need it in step 5. Keep the default port, 5432. |
| **Git** | any | git-scm.com (only needed to download the code) |

pgAdmin is installed alongside PostgreSQL. You don't need to open it for this setup.

To check the installs worked, open a terminal (on Windows: PowerShell) and run:

```bash
python --version      # should say 3.11 or higher
git --version
```

---

## 2. Download the code

```bash
git clone https://github.com/jbetancourt589/EHR-Data-Preprocessing-.git
cd EHR-Data-Preprocessing-
git checkout feature/sql-analytics
```

All the commands below are run from inside this `EHR-Data-Preprocessing-` folder.

---

## 3. Install the Python packages

Create a private Python environment for the project, turn it on, and install the
packages into it:

```bash
python -m venv .venv
```

Turn it on (do this again every time you open a new terminal):

| System | Command |
|---|---|
| Windows PowerShell | `.venv\Scripts\Activate.ps1` |
| Windows cmd | `.venv\Scripts\activate.bat` |
| Mac / Linux | `source .venv/bin/activate` |

Your prompt now starts with `(.venv)`. Then:

```bash
pip install -r requirements.txt
```

If PowerShell refuses to run `Activate.ps1`, run this once and try again:
`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`

---

## 4. Put the data file in place

Copy `mimic_adm_timeline_text_train.jsonl.zst` into the **`Compressed Raw Data`**
folder inside the project. The folder already exists and holds a short note
(`PUT_DATA_HERE.md`). Keep the file name exactly as it is.

Git ignores everything in that folder except the note, so the data cannot be
committed by accident.

---

## 5. Create your settings file (`.env`)

The project reads its database settings from a file called `.env`. The repository
only contains a blank template, `.env.example`. Make your own copy:

| System | Command |
|---|---|
| Windows PowerShell | `Copy-Item .env.example .env` |
| Windows cmd | `copy .env.example .env` |
| Mac / Linux | `cp .env.example .env` |

Open `.env` in any text editor and change the two lines that say `change-me`:

| Setting | What to put |
|---|---|
| `DB_PASSWORD` | the `postgres` password you chose when installing PostgreSQL |
| `DASHBOARD_DB_PASSWORD` | a **new** password you make up now; the script creates a read-only dashboard login with it |

Leave everything else as it is. The defaults match a standard PostgreSQL install:
`DB_HOST=localhost`, `DB_PORT=5432`, `DB_NAME=ehr_analytics`, `DB_USER=postgres`,
`DASHBOARD_DB_USER=ehr_dashboard`.

**Your passwords stay private.** `.env` is ignored by git, so it is never uploaded.
They are passwords for the PostgreSQL on *your* computer, so nobody else needs them,
and you never need anyone else's.

---

## 6. (Optional) Quick trial run, about 5 minutes

Before the long build, you can check that everything is wired up correctly using
only the first 2,000 admissions:

```bash
python setup_data.py --sample 2000
```

This builds a separate small database, `ehr_analytics_sample`, so it never mixes
with the real one. When it finishes it prints the command to view it. With so little
data, many numbers show as `<11` (hidden for privacy); that is expected.

You can delete the trial database afterwards in pgAdmin, or leave it.

---

## 7. Build everything

```bash
python setup_data.py
```

It runs 7 steps and reports each one:

| Step | What happens | Time (full data) |
|---|---|---|
| 1 | Checks Python, packages, `.env` and the data file | seconds |
| 2 | Creates the `ehr_analytics` database and its 7 tables | seconds |
| 3 | Cleans the raw file with `src/format.py` into `output.jsonl` | 30 to 70 min |
| 4 | Imports `output.jsonl` into PostgreSQL with `src/load_to_sql.py` | 1 to 2 hours |
| 5 | Creates the read-only `ehr_dashboard` login | seconds |
| 6 | Builds the summary tables the dashboard reads (`sql/analytics/001` to `006`) | about 25 min |
| 7 | Logs in as the dashboard and checks it can read the data | seconds |

**If it stops** (error, closed terminal, computer went to sleep), fix the problem it
names and run the same command again. Finished work is skipped: a completed
`output.jsonl` is reused and admissions already imported are not imported twice.

If the script stops with a message, it tells you what to fix. The common ones are
listed under Troubleshooting below.

---

## 8. Open the dashboard

```bash
streamlit run dashboard/app.py
```

Your browser opens **http://localhost:8501** (open it yourself if not). The dashboard
only listens on your own computer. Stop it with **Ctrl + C** in the terminal.

Next time, you only need:

```bash
cd EHR-Data-Preprocessing-
.venv\Scripts\Activate.ps1          # or the command for your system, step 3
streamlit run dashboard/app.py
```

---

## How to know it matches

With the same data file and code, every number is identical to the project owner's
dashboard. Quick checks:

| Where | Expected |
|---|---|
| Hospital Overview, headline cards | **201,117** patients, **491,699** admissions |
| Data Quality & ETL, "Rows loaded" | **66,561,872** |
| Data Quality & ETL, "Summaries vs source" | **All match** |
| Transfers & Journeys, "Care-unit stays" | **1,312,703** |

Step 4's summary should show `lab_results_inserted: 27241023` and
`medications_inserted: 32836667`.

---

## Troubleshooting

| Message or problem | Fix |
|---|---|
| `Missing Python packages` | The environment isn't on, or packages aren't installed. Do step 3 again. |
| `Created .env from .env.example` / `Replace the change-me passwords` | Do step 5, then rerun. |
| `Raw data file not found` | The file isn't in `Compressed Raw Data`, or its name was changed. See step 4. |
| `Could not connect to PostgreSQL` | PostgreSQL isn't running, or `DB_PASSWORD` is wrong. On Windows, open *Services* and start `postgresql-x64-18`. |
| `DB_USER must be allowed to create databases` | Use `DB_USER=postgres`. |
| `The dashboard login could not read the data` | An `ehr_dashboard` login already existed with a different password. Put that password in `DASHBOARD_DB_PASSWORD`, or in pgAdmin run `ALTER ROLE ehr_dashboard PASSWORD '...'`. |
| A page says "summaries have not been built yet" | Step 6 didn't finish. Run `python setup_data.py` again. |
| `python` not found (Windows) | Reinstall Python with "Add python.exe to PATH" ticked, or use `py` instead of `python`. |
| Port 8501 already in use | Another dashboard is running. Close it, or run `streamlit run dashboard/app.py --server.port 8502`. |

---

## Optional: run the tests

The tests use a small **synthetic** database, never real data.

1. Create the test database. On Windows, run `sql/admin/002_test_database.sql` as
   `postgres` in pgAdmin's Query Tool. On Mac/Linux that file's Windows language
   setting won't work; run `CREATE DATABASE ehr_analytics_test;` instead.
2. Then (pytest was installed with the requirements):

```bash
pytest
```

Expected: everything passes (a few are skipped unless the test database exists).
Opt-in checks against your real database: set `RUN_LIVE_DB_TESTS=1`, then run `pytest`.

---

## What the script does, by hand

For anyone who prefers to run the steps manually, `setup_data.py` is equivalent to:

1. Create the database `ehr_analytics` and run `sql/schema.sql` in it.
2. `python src/format.py` (raw file to `output.jsonl`).
3. `python src/load_to_sql.py` (`output.jsonl` into the database).
4. Run `sql/admin/001_dashboard_role.sql`, then set its password with
   `\password ehr_dashboard` in `psql`.
5. Run `sql/analytics/001` to `006` in order.

Running the files by hand needs `psql` on your PATH; the script does not.
