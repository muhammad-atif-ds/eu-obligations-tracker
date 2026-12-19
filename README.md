# EU Obligations Tracker for Flanders

[![CI](https://github.com/muhammad-atif-ds/eu-obligations-tracker/actions/workflows/ci.yml/badge.svg)](https://github.com/muhammad-atif-ds/eu-obligations-tracker/actions/workflows/ci.yml)

A data engineering pipeline that downloads EU directives from EUR-Lex, finds the sentences that
create obligations with text rules, checks each one with a local LLM, and shows them in a dashboard.
It covers four policy areas: environment, energy, consumer protection and safety at work.

The long-term goal is to compare them with Flemish law and find where it goes beyond what the EU
requires ("gold-plating"). That comparison is planned for Phase 4.

Results are **candidates for human review**, not legal advice.

**Status:** Phases 1–3 are complete (v0.3.0): the pipeline, its production setup (dbt, Airflow, Docker, CI) and a local LLM that checks and explains each obligation. Phase 4, the comparison with Flemish law, is next. See [PROJECT_TRACKER.md](PROJECT_TRACKER.md).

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
| 4. Check | A local LLM reads each obligation and gives its own answer and a reason | `raw.llm_answers` |
| 5. Transform | dbt cleans, joins and tests the tables | `silver` views, `gold.obligations`, `gold.obligations_per_act` |

All tables are in one DuckDB file, `data/tracker.duckdb`. The check step needs the local LLM (see
below). The first run is long: about 8 minutes of downloads and 2.5 hours of LLM questions. Every
answer is saved, so later runs only ask about new sentences and take under a minute. Use
`--skip-download` to work offline with the files you already have, or set `llm.enabled: false` in
`config/settings.yaml` to run without the LLM.

Each step can also run alone: `python -m src.ingest.run`, `python -m src.parse.run`,
`python -m src.extract.run`, `python -m src.extract.llm_run` and `python -m src.transform.run`.
The settings are in `config/settings.yaml`, including the policy areas: adding one is one line.

## How the tables are built

Python downloads and reads the laws. [dbt](https://docs.getdbt.com) then builds the tables with the
SQL files in `dbt/models/`:

```mermaid
flowchart LR
    raw_acts[raw.acts] --> stg_acts
    raw_sentences[raw.sentences] --> stg_sentences
    raw_obligations[raw.obligations] --> stg_obligations
    raw_answers[raw.llm_answers] --> stg_llm_answers
    subgraph silver
        stg_acts --> int[int_obligations_with_context]
        stg_sentences --> int
        stg_obligations --> int
        stg_llm_answers --> int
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

dbt also runs 35 data tests, for example that IDs are unique and that every obligation belongs to an
existing sentence. If a test fails, the pipeline stops with an error. To create the documentation of
all tables, run this and open `dbt/target/static_index.html`:

```powershell
.\.venv\Scripts\python.exe -m src.transform.run docs generate --static
```

## Run it every day with Airflow

[Airflow](https://airflow.apache.org) runs the same five steps every day at 7:00, in Docker. It needs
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
    ingest --> parse --> extract --> check_with_llm --> transform
```

- A step that fails is tried again twice, 5 minutes apart.
- If it still fails, Airflow marks it red and adds a line to `data/alerts.log`.
- Days when the laptop was off are skipped, not run later.

The tasks write to the same `data/tracker.duckdb`, so the dashboard shows their results.
Stop everything with `docker compose down`. DuckDB lets only one program use the file while it is
being written, so if the dashboard reloads during a run (about 30 seconds), it shows an error.
Reload it after the run.

## A local LLM

[Ollama](https://ollama.com) runs the open model `qwen3:8b` on the laptop's NVIDIA GPU, in Docker.
Nothing is sent to an outside service. For every obligation the rules find, the LLM answers in a
fixed JSON format: is it an obligation, who must act, what kind, the action, the deadline, and a
short reason. `src/extract/llm.py` checks every answer before it is used.

- **Saved answers:** `raw.llm_answers` is never cleared. A sentence is asked again only when its
  text, the model or the prompt version changes.
- **Speed:** 4 questions at once, 0.6 seconds per sentence on an 8 GB laptop GPU.
- **Safe to stop:** answers are saved every 50 sentences, and the next run continues from there.
  If Ollama fails, each question is tried 3 times; if it is down, the step stops with a clear error.
- **Marked, not deleted:** when the LLM disagrees, the obligation stays, marked "Rejected" with the
  LLM's reason, so a person can decide.

The dashboard shows the rules and the LLM side by side, with a filter on the LLM's check, and a
**Try it yourself** tab that sends any sentence to the rules and the LLM live.

To try the LLM on the 200 development sentences: `python -m src.extract.try_llm qwen3:8b`.

### Rules or rules + LLM?

On the 100 test sentences (not used to write the rules or the prompt):

| Method | Precision | Recall | Right addressee | Right type |
|---|---|---|---|---|
| Rules only | 0.97 | 1.00 | 0.96 | 0.89 |
| Rules, and the LLM must agree | 0.98 | 0.93 | 0.96 | 0.91 |
| LLM alone (without the rules) | 0.90 | 0.93 | 0.94 | 0.83 |

On these labels the LLM does not make the rules better: it removes 1 false alarm but also 4 real
obligations. Most disagreements are definition questions. For "penalties shall be proportionate",
the LLM says nobody has to act; the labels count it as a duty of the Member States. That is why the
LLM marks obligations instead of deleting them: its "no", with a reason, points a reviewer to the
8% of cases worth a second look.

**The labels were made by an AI assistant and no person has checked them yet**, so these scores are
preliminary. The rules, the LLM and the label agree on 89 of the 100 sentences. The other 11 are
borderline legal questions for a domain expert, on a small review page:

```powershell
.\.venv\Scripts\python.exe -m streamlit run dashboard/review.py
```

It saves each answer in the label file, marked as checked by a person. Then
`python -m src.extract.compare test` recalculates the scores in seconds, because the LLM's answers
are saved.

## Open the dashboard without Docker

```powershell
.\.venv\Scripts\python.exe -m streamlit run dashboard/app.py
```

Then open http://localhost:8501 in your browser.

## Results so far

| Policy area | Directives | Obligations (rules) | Confirmed by the LLM |
|---|---|---|---|
| Environment | 124 | 8,459 | 7,814 (92%) |
| Consumer protection | 74 | 3,048 | 2,763 (91%) |
| Safety at work | 52 | 1,624 | 1,511 (93%) |
| Energy | 8 | 1,197 | 1,099 (92%) |
| **Total** | **258** | **14,328** | **13,187 (92%)** |

A directive in two areas counts once, for the first: most energy directives are also environment
directives. 5 very long sentences (over 4,000 characters) are not checked by the LLM.

Time per step, in Airflow on one laptop:

| Step | First run | Next day, nothing new |
|---|---|---|
| Ingest (download) | 8 min | 8 s |
| Parse (23,463 sentences) | 26 s | 26 s |
| Extract (rules) | 2 s | 2 s |
| Check with the LLM | 2.5 h (14,328 questions) | 0 s |
| Transform (dbt) | 14 s | 14 s |

The database is 29 MB and the downloaded texts 80 MB. The rules' own scores are in the table
above, under "Rules only".

## Known limits

- Only the articles are used, not the introductions ("recitals") or annexes.
- Texts are as first adopted. Later changes are in separate amending directives, so an obligation
  can be counted twice. The dashboard can hide amendments.
- There is at most one obligation per sentence, also when a sentence has a list of duties.
- The LLM needs an NVIDIA GPU. Without one, set `llm.enabled: false`: CI does the same, and tests
  the LLM step with a fake LLM.
- In about 4 of 10 obligations the sentence does not name who must act, for example "It shall be
  made public".

## How AI was used

I set the goal, scope, tools and milestones. Claude Code, an AI coding assistant, wrote the code
and tests from that plan, and labelled the sentences used for the scores. The local LLM in the
pipeline (`qwen3:8b`) is a separate, open model that runs on my laptop. The working rules it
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
It lists the EU environment directives that are in force (the exploration done before the first milestone). It needs an internet connection.

## Data source

Metadata and texts come from the Publications Office of the EU (CELLAR), through its public
SPARQL endpoint and download service.
