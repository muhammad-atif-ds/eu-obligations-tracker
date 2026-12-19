# EU Obligations Tracker for Flanders

[![CI](https://github.com/muhammad-atif-ds/eu-obligations-tracker/actions/workflows/ci.yml/badge.svg)](https://github.com/muhammad-atif-ds/eu-obligations-tracker/actions/workflows/ci.yml)

A data engineering pipeline that finds where Flemish law asks more than the EU requires
("gold-plating"), so the Flemish government knows where it could cut rules.

1. It downloads 258 EU directives from EUR-Lex (environment, energy, consumer protection and safety
   at work), finds the 14,328 sentences that create obligations with text rules, and checks each
   one with a local LLM.
2. It links each directive to the Flemish laws that put it into Flemish law (236 laws), and finds
   the 5,401 obligations in them with Dutch text rules.
3. It compares each Flemish obligation with the closest EU obligations, using a multilingual
   embedding model and the local LLM, and flags those that are stricter or not in the directive.

Results are **candidates for human review**, not legal advice.

**Status:** complete (v1.0.0). All four phases are done: the pipeline, its production setup (dbt,
Airflow, Docker, CI), the local LLM, and the comparison with Flemish law. See
[PROJECT_TRACKER.md](PROJECT_TRACKER.md).

![The Flanders tab: Flemish obligations that go beyond the EU, per domain](docs/flanders.png)

## How it works

```mermaid
flowchart LR
    subgraph sources[Free, open sources]
        eurlex[(EUR-Lex<br/>SPARQL + texts)]
        codex[(Codex Vlaanderen<br/>open API)]
    end
    subgraph python[Python steps]
        ingest[1 Ingest] --> parse[3 Parse] --> extract[4 Extract<br/>EU rules]
        link[2 Link<br/>Belgian measures → Flemish laws]
        extract --> check[5 Check<br/>LLM]
        flemish[6 Flemish duties<br/>Dutch rules] --> compare[7 Compare<br/>embeddings + LLM]
    end
    subgraph duckdb[DuckDB: data/tracker.duckdb]
        bronze[(bronze files)]
        raw[(raw)]
        silver[(silver views)]
        gold[(gold tables)]
    end
    ollama{{Ollama on the GPU<br/>qwen3:8b + bge-m3}}
    eurlex --> ingest --> bronze
    eurlex --> link
    codex --> link --> raw
    parse --> raw
    raw --> flemish
    check -.-> ollama
    compare -.-> ollama
    raw --> dbt[8 dbt<br/>tests + models] --> silver --> gold
    gold --> dashboard([Streamlit dashboard])
    airflow[[Airflow, daily 7:00]] -. runs .-> python
    airflow -. runs .-> dbt
```

Everything runs on one laptop with `docker compose up -d`: Airflow (scheduler, web page and its
Postgres database), the dashboard and Ollama. GitHub Actions runs ruff, pytest and the DAG tests on
every push.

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
| 2. Link | Finds the Flemish laws that put each directive into Flemish law | `raw.belgian_measures`, `raw.flemish_laws` |
| 3. Parse | Splits the texts into articles and sentences | `raw.acts`, `raw.sentences` |
| 4. Extract | Finds obligations with text rules | `raw.obligations` |
| 5. Check | A local LLM reads each obligation and gives its own answer and a reason | `raw.llm_answers` |
| 6. Flemish duties | Splits the Flemish laws into sentences and finds obligations with Dutch rules | `raw.flemish_sentences`, `raw.flemish_obligations` |
| 7. Compare | Finds the closest EU obligations and lets the LLM compare them | `raw.goldplating_matches`, `raw.goldplating_answers` |
| 8. Transform | dbt cleans, joins and tests the tables | `silver` views, `gold.obligations`, `gold.obligations_per_act`, `gold.directive_flemish_laws`, `gold.goldplating_flags` |

All tables are in one DuckDB file, `data/tracker.duckdb`. The check step needs the local LLM (see
below). The first run is long: about 20 minutes of downloads and 4 hours of LLM questions. Every
answer is saved, so later runs only ask about new sentences and take under a minute. Use
`--skip-download` to work offline with the files and Flemish laws you already have, or set `llm.enabled: false` in
`config/settings.yaml` to run without the LLM.

Each step can also run alone: `python -m src.ingest.run`, `python -m src.ingest.flanders`,
`python -m src.parse.run`,
`python -m src.extract.run`, `python -m src.extract.llm_run`, `python -m src.extract.flemish`,
`python -m src.extract.goldplating` and `python -m src.transform.run`.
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
    raw_measures[raw.belgian_measures] --> stg_belgian_measures
    raw_laws[raw.flemish_laws] --> stg_flemish_laws
    raw_flemish[raw.flemish_obligations] --> stg_flemish_obligations
    raw_compare[raw.goldplating_answers] --> stg_goldplating_answers
    subgraph silver
        stg_acts --> int[int_obligations_with_context]
        stg_sentences --> int
        stg_obligations --> int
        stg_llm_answers --> int
        stg_belgian_measures
        stg_flemish_laws
        stg_flemish_obligations
        stg_goldplating_answers
    end
    subgraph gold
        obligations
        per_act[obligations_per_act]
        links[directive_flemish_laws]
        flags[goldplating_flags]
    end
    stg_flemish_obligations --> flags
    stg_goldplating_answers --> flags
    stg_flemish_laws --> flags
    stg_belgian_measures --> links
    stg_flemish_laws --> links
    stg_acts --> links
    int --> obligations
    int --> per_act
    stg_acts --> per_act
    obligations --> dashboard([Dashboard])
    flags --> dashboard
```

dbt also runs 65 data tests, for example that IDs are unique and that every obligation belongs to an
existing sentence. If a test fails, the pipeline stops with an error. To create the documentation of
all tables, run this and open `dbt/target/static_index.html`:

```powershell
.\.venv\Scripts\python.exe -m src.transform.run docs generate --static
```

## Run it every day with Airflow

[Airflow](https://airflow.apache.org) runs the same eight steps every day at 7:00, in Docker. It needs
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
    ingest --> link_flanders --> parse --> extract --> check_with_llm
    check_with_llm --> find_flemish_obligations --> compare_with_eu --> transform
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

## Linking directives to Flemish law

To see where Flanders goes beyond the EU, we first need to know which Flemish law belongs to which
directive. The link step finds them in two free, open sources:

1. **EUR-Lex** lists, for each directive, the laws that each EU country used to put it into
   national law ("national implementing measures"). For Belgium these come from all its
   governments: federal, Flemish, Walloon and Brussels.
2. **[Codex Vlaanderen](https://codex.vlaanderen.be)**, the database of Flemish law, has an
   [open API](https://codex.opendata.api.vlaanderen.be/docs/) with the full text of each law.

EUR-Lex gives no link to Codex, only a title, a date and a reference. So each Dutch title is looked
up in Codex: by its NUMAC number (the Belgian Official Journal's ID) when the reference has one,
otherwise by the date in the title. Codex lists all laws of a day, and the one whose title shares
at least 80% of its words with the EUR-Lex title is kept. Right matches share 80–100% of their
words; wrong ones at most about 65%. Every match under 90% was checked by hand. Each measure is
looked up only once: the results are saved in `data/bronze/codex/found.json`.

| | Count |
|---|---|
| Belgian measures for our 258 directives | 1,724, for 227 directives |
| Of which with a Dutch title | 747 |
| Found in Codex | 416 (33 by NUMAC, the rest by date and title) |
| Flemish laws (decrees and orders of the Flemish Government) | **236**, of which 212 still in force |
| Directives linked to at least one Flemish law | **65** (61 environment, 3 energy, 1 safety at work) |

Most Dutch titles that are not found are federal laws or Brussels laws, which are not in Codex.
Consumer protection and safety at work are mostly federal matters in Belgium: 111 of their 126
directives have Belgian measures, but almost none are Flemish. The full text of each Flemish law
(87 MB in all) is saved in `data/bronze/codex/laws/` for the next step, the comparison.

## Comparing Flemish obligations with the EU

This is the last step: for each obligation in a Flemish law, does Flanders ask more than the
directive the law implements?

1. **Flemish obligations.** The current articles of the 212 Flemish laws in force are split into
   89,202 sentences. Dutch text rules ("moet", "is verplicht", "is verboden", ...) find **5,401**
   obligations in 3 seconds. Definitions and changes to other laws are skipped.
2. **The closest EU obligations.** An embedding model, [`bge-m3`](https://ollama.com/library/bge-m3),
   turns each sentence into a vector. It understands Dutch and English, so a Flemish sentence and
   the English EU sentence it comes from end up close together. For each Flemish obligation, the 3
   closest EU obligations **of the directives its own law implements** are kept.
3. **The LLM answers facts, the code decides.** The LLM gets the Flemish sentence and the 3 EU
   sentences, and answers small questions: does the sentence create a duty, for whom, which EU
   sentence is about the same thing, what each rule asks, and which asks more. Plain Python turns
   the facts into a verdict:

| Verdict | When | Count |
|---|---|---|
| Not in the EU directive ("extra") | A duty for businesses or citizens, and none of the EU sentences is about the same thing | 2,450 |
| Stricter than the EU | The same subject, Flanders asks more, and the two sentences are at least 0.65 similar | 305 |
| Implements the EU rule | The same subject, not asking more | 1,282 |
| Task for the government | A duty for a Flemish government body | 1,270 |
| Not an obligation | The rules were wrong | 94 |

"Stricter" and "extra" together are the gold-plating candidates: **2,755 obligations in 155 laws,
behind 51 directives**. Like the EU check, every answer is saved and a duty is asked again only
when its text, its EU candidates, the model or the prompt version change. The first run took 94
minutes; the next day takes seconds.

**How good is it?** I tuned the questions on 24 obligations, then labelled 40 other ones, chosen at
random, *before* looking at the answers (`data/labels/goldplating_sample.csv`). On those 40:

| | |
|---|---|
| Same verdict as my label | 19 of 40 (47%) |
| "Goes beyond" flags that are right | 4 of 14 (precision 0.29) |
| Gold-plating in my labels that is flagged | 4 of 10 (recall 0.40) |

So the flags are **a list to review, not findings**. The main cause is the search step: when none
of the 3 closest EU sentences is the right one, the LLM finds no match and the verdict becomes
"extra". Other errors are the LLM calling the same rule "stricter". My labels are not a lawyer's
either: `dashboard/review_goldplating.py` lets an expert check the 40 and recalculate the scores
with `python -m src.extract.goldplating_score`.

The dashboard's **Flanders vs the EU** tab shows the candidates per domain, and a drill-down from
a directive to its Flemish laws to each obligation, with the LLM's reason and the closest EU
sentence.

## Open the dashboard without Docker

```powershell
.\.venv\Scripts\python.exe -m streamlit run dashboard/app.py
```

Then open http://localhost:8501 in your browser.

## Results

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
| Link to Flemish law | 11 min | 10 s |
| Parse (23,463 sentences) | 26 s | 26 s |
| Extract (rules) | 2 s | 2 s |
| Check with the LLM | 2.5 h (14,328 questions) | 0 s |
| Flemish obligations (rules) | 3 s | 3 s |
| Compare with the EU (5,401 questions) | 94 min | seconds |
| Transform (dbt) | 15 s | 15 s |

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
- About half of the linked Flemish laws (116 of 236) only change an older law ("tot wijziging
  van ..."). The older law itself is only linked if Belgium reported it to EUR-Lex.
- The links are only as complete as what Belgium reported to the EU.
- The comparison shows the LLM only the 3 closest EU sentences, so many "extra" flags are a missed
  match (see the scores above). Duties that come from EU regulations, which are not downloaded,
  also look "extra".
- Annexes are skipped on both sides, and many technical limits are in annexes.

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
SPARQL endpoint and download service. Flemish laws come from the open data API of Codex
Vlaanderen, by the Flemish government.
