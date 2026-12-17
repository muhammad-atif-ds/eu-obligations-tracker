# EU Obligations Tracker for Flanders

A data engineering pipeline that downloads EU environment directives from EUR-Lex, finds the
sentences that create obligations, and shows them in a dashboard.

The long-term goal is to compare them with Flemish law and find where it goes beyond what the EU
requires ("gold-plating"). That comparison is planned for Phase 4.

Results are **candidates for human review**, not legal advice.

**Status:** Phase 1 (MVP) is complete. Next is Phase 2: dbt, Airflow and Docker. See [PROJECT_TRACKER.md](PROJECT_TRACKER.md).

![Dashboard with filters, totals and obligations per year](docs/dashboard.png)

## Setup (Windows, Python 3.13)

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## Run the pipeline

```powershell
.\.venv\Scripts\python.exe main.py
```

| Step | What it does | Result |
|---|---|---|
| 1. Ingest | Downloads the list of directives and their texts | `data/bronze/` |
| 2. Parse | Splits the texts into articles and sentences | `silver.acts`, `silver.sentences` |
| 3. Extract | Finds obligations with text rules | `gold.obligations`, `gold.obligations_per_act` |

The silver and gold tables are in one DuckDB file, `data/tracker.duckdb`. The first run takes about
4 minutes, because it waits 1 second between requests. Later runs only download new directives and
take about 15 seconds. Use `--skip-download` to work offline with the files you already have.

Each step can also run alone: `python -m src.ingest.run`, `python -m src.parse.run` and
`python -m src.extract.run`. The settings are in `config/settings.yaml`.

## Open the dashboard

```powershell
.\.venv\Scripts\python.exe -m streamlit run dashboard/app.py
```

Then open http://localhost:8501 in your browser.

## Results so far

124 environment directives give 13,888 sentences and **8,459 candidate obligations**.

Scores on 100 random sentences that were not used to write the rules:

| Precision | Recall | Right addressee | Right type |
|---|---|---|---|
| 0.97 | 1.00 | 0.96 | 0.89 |

**These scores are preliminary and probably too high.** An AI assistant (Claude) made both the rules
and the labels, and no person has checked the labels yet. See
[data/labels/README.md](data/labels/README.md). To calculate them again:
`python -m src.extract.evaluate test`.

## Known limits

- Only the articles are used, not the introductions ("recitals") or annexes.
- Texts are as first adopted. Later changes are in separate amending directives, so an obligation
  can be counted twice. The dashboard can hide amendments.
- There is at most one obligation per sentence, also when a sentence has a list of duties.
- In about 4 of 10 obligations the sentence does not name who must act, for example "It shall be
  made public".

## How AI was used

I set the goal, scope, tools and milestones. Claude Code, an AI coding assistant, wrote the code
and tests from that plan, and labelled the sentences used for the scores. The working rules it
follows are in [CLAUDE.md](CLAUDE.md).

## Run the checks

```powershell
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m ruff check .
```

## Explore the data

Open `notebooks/01_explore_eurlex.ipynb` in VS Code, choose the `.venv` kernel and run all cells.
It lists the EU environment directives that are in force. It needs an internet connection.

## Data source

Metadata and texts come from the Publications Office of the EU (CELLAR), through its public
SPARQL endpoint and download service.
