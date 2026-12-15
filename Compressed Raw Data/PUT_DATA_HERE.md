# Put the raw data file here

Place `mimic_adm_timeline_text_train.jsonl.zst` in this folder, then follow
[SETUP.md](../SETUP.md) (in short: fill in `.env`, run `python setup_data.py`).

Everything else in this folder is ignored by git, so the data file can never be
committed by accident. Never share MIMIC data: each person needs their own
credentialed PhysioNet access.
