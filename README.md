# EU Obligations Tracker for Flanders

[![CI](https://github.com/muhammad-atif-ds/eu-obligations-tracker/actions/workflows/ci.yml/badge.svg)](https://github.com/muhammad-atif-ds/eu-obligations-tracker/actions/workflows/ci.yml)

A data engineering pipeline that downloads EU environment directives from EUR-Lex, finds the
sentences that create obligations, and shows them in a dashboard.

The long-term goal is to compare them with Flemish law and find where it goes beyond what the EU
requires ("gold-plating"). That comparison is planned for Phase 4.

Results are **candidates for human review**, not legal advice.

**Status:** Phase 1 (MVP) and Phase 2 (dbt, Airflow, Docker and CI) are complete. Phase 3 is in progress: a local LLM that checks and explains the obligations. See [PROJECT_TRACKER.md](PROJECT_TRACKER.md).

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
| 2. Parse | Splits the texts into articles and sentences | `raw.acts`, `raw.sentences` |
| 3. Extract | Finds obligations with text rules | `raw.obligations` |
| 4. Transform | dbt cleans, joins and tests the tables | `silver` views, `gold.obligations`, `gold.obligations_per_act` |

All tables are in one DuckDB file, `data/tracker.duckdb`. The first run takes about
4 minutes, because it waits 1 second between requests. Later runs only download new directives and
take about 15 seconds. Use `--skip-download` to work offline with the files you already have.

Each step can also run alone: `python -m src.ingest.run`, `python -m src.parse.run`,
`python -m src.extract.run` and `python -m src.transform.run`. The settings are in `config/settings.yaml`.

## How the tables are built

Python downloads and reads the laws. [dbt](https://docs.getdbt.com) then builds the tables with the
SQL files in `dbt/models/`:

```mermaid
flowchart LR
    raw_acts[raw.acts] --> stg_acts
    raw_sentences[raw.sentences] --> stg_sentences
    raw_obligations[raw.obligations] --> stg_obligations
    subgraph silver
        stg_acts --> int[int_obligations_with_context]
        stg_sentences --> int
        stg_obligations --> int
    end
    subgraph gold
        obligations
        per_act[obligations_per_act]
    end
    int --> obligations
    int --> per_act
    stg_acts --> per_act
    obligations --> dashboard([Dashboard])
```

dbt also runs 26 data tests, for example that IDs are unique and that every obligation belongs to an
existing sentence. If a test fails, the pipeline stops with an error. To create the documentation of
all tables, run this and open `dbt/target/static_index.html`:

```powershell
.\.venv\Scripts\python.exe -m src.transform.run docs generate --static
```

## Run it every day with Airflow

[Airflow](https://airflow.apache.org) runs the same four steps every day at 7:00, in Docker. It needs
[Docker Desktop](https://www.docker.com/products/docker-desktop/). One command starts Airflow, the dashboard and the local LLM:

```powershell
docker compose up -d
```

The first start builds the image and takes a few minutes. Then open http://localhost:8080 and sign
in as `admin`. Airflow creates the password and saves it in `airflow/config/passwords.json`.
Switch on the `eu_obligations` DAG, or press the trigger button to run it now. The dashboard is on
http://localhost:8501.

```mermaid
flowchart LR
    ingest --> parse --> extract --> transform
```

- A step that fails is tried again twice, 5 minutes apart.
- If it still fails, Airflow marks it red and adds a line to `data/alerts.log`.
- Days when the laptop was off are skipped, not run later.

The tasks write to the same `data/tracker.duckdb`, so the dashboard shows their results.
Stop everything with `docker compose down`. DuckDB lets only one program use the file while it is
being written, so if the dashboard reloads during a run (about 30 seconds), it shows an error.
Reload it after the run.

## A local LLM (in progress)

[Ollama](https://ollama.com) runs the open model `qwen3:8b` on the laptop's NVIDIA GPU, in Docker. Nothing is sent to an
outside service. For each sentence, the LLM answers in a fixed JSON format: is it an obligation, who
must act, what kind, the action, the deadline, and a short reason. `src/extract/llm.py` checks every
answer before it is used, and tries again if Ollama fails once.

`docker compose up -d` starts Ollama and downloads the model the first time (about 5 GB). To try the
LLM on the 200 development sentences and compare it with the rules:

```powershell
.\.venv\Scripts\python.exe -m src.extract.try_llm qwen3:8b
```

First results on those development sentences, with the second version of the instructions:

| Method | Precision | Recall | Right addressee | Right type | Time per sentence |
|---|---|---|---|---|---|
| Rules | 0.99 | 0.98 | 0.98 | 0.93 | under 1 ms |
| qwen3:8b | 0.94 | 0.94 | 0.93 | 0.87 | 1.6 s |

The rules still score higher here, partly because the labels follow the same definition the rules
were written for. The fair comparison, on the 100 test sentences after a person has checked them,
comes in milestone M3.3. The LLM joins the pipeline in M3.2.

## Open the dashboard without Docker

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

GitHub Actions runs the same checks on every push, plus the DAG tests in the Airflow image. The
badge at the top shows the result. The DAG tests need Airflow, so on a laptop they run inside Docker:

```powershell
docker compose run --rm --no-deps airflow-scheduler python -m pytest /opt/project/tests/test_dag.py
```

## Explore the data

Open `notebooks/01_explore_eurlex.ipynb` in VS Code, choose the `.venv` kernel and run all cells.
It lists the EU environment directives that are in force. It needs an internet connection.

## Data source

Metadata and texts come from the Publications Office of the EU (CELLAR), through its public
SPARQL endpoint and download service.
