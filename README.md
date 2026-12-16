# EU Obligations Tracker for Flanders

A data engineering pipeline that extracts obligations from EU law (EUR-Lex), tracks new ones
over time, and flags where Flemish law may go beyond what the EU requires ("gold-plating").

Results are **candidates for human review**, not legal advice.

**Status:** Phase 1 (MVP), in progress. See [PROJECT_TRACKER.md](PROJECT_TRACKER.md).

## Setup (Windows, Python 3.13)

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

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
