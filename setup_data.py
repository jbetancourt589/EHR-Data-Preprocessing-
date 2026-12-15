"""One-command build: raw MIMIC file -> PostgreSQL database -> dashboard summaries.

    python setup_data.py                 full build (about 2-4 hours the first time)
    python setup_data.py --sample 2000   quick trial on the first 2,000 admissions,
                                         in a separate database (<DB_NAME>_sample)

Before running (see SETUP.md for the full guide):
  1. Put mimic_adm_timeline_text_train.jsonl.zst in "Compressed Raw Data/".
  2. Copy .env.example to .env and replace both change-me passwords.

Safe to re-run. Every step checks whether it is already done and skips it, so
if the run is interrupted (or the computer sleeps) just start it again:
  * the database, tables and dashboard login are only created if missing;
  * cleaning (src/format.py) is skipped once output.jsonl is complete;
  * the import skips admissions that are already loaded;
  * summaries are only created if missing (refreshed if new data was loaded).

Nothing here prints passwords, patient identifiers or clinical text.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import shutil
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src"
RAW_FILE = ROOT / "Compressed Raw Data" / "mimic_adm_timeline_text_train.jsonl.zst"
STATE_FILE = ROOT / ".setup_state.json"
PLACEHOLDER_PASSWORD = "change-me"  # the value used in .env.example
DASHBOARD_ROLE = "ehr_dashboard"    # the summary SQL files grant to this exact name
ANALYTICS_FILES = (
    "001_schema_and_views",
    "002_medication_summaries",   # ~10 min on the full data
    "003_grants",
    "004_lab_summaries",          # ~12 min
    "005_data_quality",           # ~2 min
    "006_transfer_summaries",     # ~1 min
)
DASHBOARD_TABLES = ("patients", "admissions", "lab_results", "medications", "transfers", "microbiology")


# --------------------------------------------------------------------------- helpers
def step(n: int, title: str) -> None:
    print(f"\n[{n}/7] {title}", flush=True)


def fail(message: str) -> None:
    print(f"\nSTOPPED: {message}", flush=True)
    sys.exit(1)


def load_state() -> dict:
    try:
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def save_state(state: dict) -> None:
    STATE_FILE.write_text(json.dumps(state, indent=2), encoding="utf-8")


def file_key(path: Path) -> str:
    st = path.stat()
    return f"{path.name}:{st.st_size}:{int(st.st_mtime)}"


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# --------------------------------------------------------------------------- checks
def check_prerequisites(db_name_override: str | None) -> dict:
    step(1, "Checking prerequisites")
    if sys.version_info < (3, 11):
        fail("Python 3.11 or newer is required.")
    missing = [m for m in ("psycopg", "sqlalchemy", "dotenv", "zstandard", "streamlit", "plotly", "pandas")
               if importlib.util.find_spec(m) is None]
    if missing:
        fail(f"Missing Python packages ({', '.join(missing)}). Run: pip install -r requirements.txt")

    env_file = ROOT / ".env"
    if not env_file.is_file():
        shutil.copy(ROOT / ".env.example", env_file)
        fail("Created .env from .env.example. Open .env, replace both change-me passwords "
             "(see SETUP.md, step 5), then run this again.")
    from dotenv import load_dotenv
    load_dotenv(env_file)
    if db_name_override:
        os.environ["DB_NAME"] = db_name_override   # the import script and checks below read this

    cfg = {
        "host": os.getenv("DB_HOST", "localhost"),
        "port": int(os.getenv("DB_PORT", "5432")),
        "user": os.getenv("DB_USER", ""),
        "password": os.getenv("DB_PASSWORD", ""),
        "db": os.getenv("DB_NAME", "ehr_analytics"),
        "dash_user": os.getenv("DASHBOARD_DB_USER", DASHBOARD_ROLE),
        "dash_password": os.getenv("DASHBOARD_DB_PASSWORD", ""),
    }
    if not cfg["user"]:
        fail("DB_USER is empty in .env (usually: postgres).")
    if PLACEHOLDER_PASSWORD in (cfg["password"], cfg["dash_password"]):
        fail("Replace the change-me passwords in .env first: DB_PASSWORD is the PostgreSQL password "
             "you chose when installing PostgreSQL; DASHBOARD_DB_PASSWORD is a new password of your choice.")
    if cfg["dash_user"] != DASHBOARD_ROLE:
        fail(f"DASHBOARD_DB_USER must be {DASHBOARD_ROLE} (the SQL files grant access to that name).")
    if not RAW_FILE.is_file():
        fail(f'Raw data file not found. Put mimic_adm_timeline_text_train.jsonl.zst in the '
             f'"{RAW_FILE.parent.name}" folder of this project.')
    print(f"  Python {sys.version.split()[0]}, packages OK, .env OK, raw file found "
          f"({RAW_FILE.stat().st_size / 1e9:.1f} GB). Target database: {cfg['db']}")
    return cfg


def connect(cfg: dict, dbname: str):
    import psycopg
    try:
        return psycopg.connect(host=cfg["host"], port=cfg["port"], user=cfg["user"],
                               password=cfg["password"] or None, dbname=dbname, autocommit=True,
                               connect_timeout=10)
    except psycopg.OperationalError as exc:
        fail("Could not connect to PostgreSQL. Is it installed and running, and are DB_HOST, DB_PORT, "
             f"DB_USER and DB_PASSWORD in .env correct? ({type(exc).__name__})")


# --------------------------------------------------------------------------- steps
def ensure_database(cfg: dict) -> None:
    from psycopg import sql
    step(2, f"Creating database {cfg['db']} and tables (if missing)")
    with connect(cfg, "postgres") as admin:
        if not admin.execute("SELECT rolsuper OR rolcreatedb FROM pg_roles WHERE rolname = current_user").fetchone()[0]:
            fail("DB_USER must be allowed to create databases (the postgres user is).")
        if admin.execute("SELECT 1 FROM pg_database WHERE datname = %s", (cfg["db"],)).fetchone():
            print("  Database already exists.")
        else:
            admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(cfg["db"])))
            print("  Database created.")
    with connect(cfg, cfg["db"]) as conn:
        conn.execute((ROOT / "sql" / "schema.sql").read_text(encoding="utf-8"))
    print("  Tables ready.")


def clean_raw_data(output: Path, sample: int | None, reformat: bool) -> None:
    step(3, "Cleaning the raw file with src/format.py")
    if output.is_file() and not reformat and sample is None:
        print(f"  {output.name} already exists, skipping (use --reformat to redo it).")
        return
    print("  This reads the whole compressed file once. Full data: roughly 30-70 minutes.")
    fmt = load_module("ehr_format", SRC / "format.py")
    partial = output.with_name(output.name + ".partial")
    fmt.INPUT_FILE = RAW_FILE
    fmt.OUTPUT_FILE = partial
    fmt.MAX_RECORDS = sample
    fmt.main()
    os.replace(partial, output)        # only a finished file gets the real name


def load_database(cfg: dict, output: Path, state: dict) -> bool:
    """Returns True if new rows were inserted."""
    step(4, "Importing into PostgreSQL with src/load_to_sql.py")
    key = f"{cfg['db']}|{file_key(output)}"
    if key in state.get("loaded_all", []):
        print("  This file is already fully loaded into this database, skipping.")
        return False
    print("  Full data: roughly 1-2 hours. If interrupted, run again; loaded admissions are skipped.")
    sys.path.insert(0, str(SRC))
    loader = load_module("ehr_load", SRC / "load_to_sql.py")
    from sqlalchemy import text
    with loader.engine.connect() as c:
        actual = c.execute(text("SELECT current_database()")).scalar()
        before = c.execute(text("SELECT count(*) FROM admissions")).scalar()
    if actual != cfg["db"]:
        fail(f"Import would go to the wrong database ({actual}).")
    loader.INPUT_FILE = output
    loader.PROGRESS_EVERY = 25_000
    loader.main()
    with loader.engine.connect() as c:
        after = c.execute(text("SELECT count(*) FROM admissions")).scalar()
    loader.engine.dispose()
    state.setdefault("loaded_all", []).append(key)
    save_state(state)
    with connect(cfg, cfg["db"]) as conn:
        conn.execute("ANALYZE")
    return after > before


def ensure_dashboard_role(cfg: dict) -> None:
    from psycopg import sql
    step(5, "Setting up the read-only dashboard login")
    with connect(cfg, cfg["db"]) as conn:
        exists = conn.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (DASHBOARD_ROLE,)).fetchone()
        if exists:
            print(f"  Login {DASHBOARD_ROLE} already exists (its password is left unchanged).")
        else:
            # Hash the password locally (like psql's \password) so plain text never reaches the server log.
            verifier = conn.pgconn.encrypt_password(cfg["dash_password"].encode(), DASHBOARD_ROLE.encode(),
                                                    b"scram-sha-256").decode()
            conn.execute(sql.SQL(
                "CREATE ROLE {} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS "
                "NOINHERIT CONNECTION LIMIT 10 PASSWORD {}").format(sql.Identifier(DASHBOARD_ROLE),
                                                                   sql.Literal(verifier)))
            for setting in ("default_transaction_read_only = on", "statement_timeout = '15s'",
                            "idle_in_transaction_session_timeout = '60s'", "jit = off"):
                conn.execute(sql.SQL("ALTER ROLE {} SET " + setting).format(sql.Identifier(DASHBOARD_ROLE)))
            print(f"  Login {DASHBOARD_ROLE} created (read-only, 15 s query limit, no access to notes).")
        conn.execute(sql.SQL("GRANT CONNECT ON DATABASE {} TO {}").format(
            sql.Identifier(cfg["db"]), sql.Identifier(DASHBOARD_ROLE)))
        conn.execute(sql.SQL("GRANT USAGE ON SCHEMA public TO {}").format(sql.Identifier(DASHBOARD_ROLE)))
        conn.execute(sql.SQL("GRANT SELECT ON TABLE {} TO {}").format(
            sql.SQL(", ").join(sql.Identifier("public", t) for t in DASHBOARD_TABLES),
            sql.Identifier(DASHBOARD_ROLE)))
    print("  Read access granted (clinical notes excluded).")


def build_summaries(cfg: dict, new_data: bool) -> None:
    step(6, "Building the dashboard summaries (sql/analytics)")
    with connect(cfg, cfg["db"]) as conn:
        if new_data and conn.execute("SELECT 1 FROM pg_matviews WHERE schemaname = 'analytics' LIMIT 1").fetchone():
            print("  New data was loaded, so existing summaries are refreshed first.")
            views = conn.execute("SELECT c.oid::regclass::text FROM pg_class c WHERE c.relkind = 'm' "
                                 "AND c.relnamespace = 'analytics'::regnamespace ORDER BY c.oid").fetchall()
            conn.execute("SET statement_timeout = 0")
            for (view,) in views:                     # creation order = dependency order
                conn.execute(f"REFRESH MATERIALIZED VIEW {view}")
        for name in ANALYTICS_FILES:
            started = time.perf_counter()
            with conn.transaction():
                conn.execute("SET LOCAL statement_timeout = 0")
                conn.execute("SET LOCAL work_mem = '256MB'")
                conn.execute("SET LOCAL jit = off")
                conn.execute((ROOT / "sql" / "analytics" / f"{name}.sql").read_text(encoding="utf-8"))
            print(f"  {name}: done in {time.perf_counter() - started:,.0f} s", flush=True)
        conn.execute("ANALYZE")


def verify_dashboard(cfg: dict) -> None:
    step(7, "Checking the dashboard can read the data")
    sys.path.insert(0, str(SRC))
    from ehr_analytics.db import get_dashboard_engine
    from sqlalchemy import text
    try:
        engine = get_dashboard_engine()
        with engine.connect() as c:
            admissions = c.execute(text("SELECT count(*) FROM public.admissions")).scalar()
            checks = c.execute(text("SELECT count(*) FROM analytics.dq_checks")).scalar()
        engine.dispose()
    except Exception as exc:  # noqa: BLE001
        fail(f"The dashboard login could not read the data ({type(exc).__name__}). If the "
             f"{DASHBOARD_ROLE} login existed before, make sure DASHBOARD_DB_PASSWORD in .env is its password.")
    print(f"  OK: {admissions:,} admissions and {checks} data-quality checks visible to the dashboard.")


# --------------------------------------------------------------------------- main
def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--sample", type=int, metavar="N",
                        help="quick trial: only the first N admissions, into a separate <DB_NAME>_sample database")
    parser.add_argument("--reformat", action="store_true", help="redo the cleaning step even if output.jsonl exists")
    args = parser.parse_args()
    if args.sample is not None and args.sample < 1:
        parser.error("--sample must be a positive number")

    started = time.perf_counter()
    sample_db = None
    if args.sample:
        from dotenv import dotenv_values
        env_values = dotenv_values(ROOT / ".env") if (ROOT / ".env").is_file() else {}
        sample_db = (os.getenv("DB_NAME") or env_values.get("DB_NAME") or "ehr_analytics") + "_sample"
    cfg = check_prerequisites(sample_db)
    output = ROOT / ("output_sample.jsonl" if args.sample else "output.jsonl")
    state = load_state()

    ensure_database(cfg)
    clean_raw_data(output, args.sample, args.reformat)
    new_data = load_database(cfg, output, state)
    ensure_dashboard_role(cfg)
    build_summaries(cfg, new_data)
    verify_dashboard(cfg)

    minutes = (time.perf_counter() - started) / 60
    print(f"\nAll done in {minutes:,.0f} min. Start the dashboard with:\n")
    if args.sample:
        print(f'  PowerShell:  $env:DB_NAME="{cfg["db"]}"; streamlit run dashboard/app.py')
        print(f'  cmd:         set "DB_NAME={cfg["db"]}" && streamlit run dashboard/app.py')
        print(f"  Mac/Linux:   DB_NAME={cfg['db']} streamlit run dashboard/app.py")
        print("\n  (Sample data: many small groups will show '<11'. Run without --sample for the full build.)")
    else:
        print("  streamlit run dashboard/app.py")
    print("\nThen open http://localhost:8501")


if __name__ == "__main__":
    main()
