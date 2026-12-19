# CLAUDE.md — EU Obligations Tracker for Flanders

This file gives Claude Code the context for this project. Read it at the start of every session, together with `PROJECT_TRACKER.md`.

---

## 1. Project overview

**What:** A data engineering pipeline that extracts obligations from EU law (EUR-Lex), tracks new ones over time, and flags where Flemish law goes beyond what the EU requires ("gold-plating").

**Why:** The Flemish government wants to reduce regulatory obligations. Gold-plating is where Flanders has the most room to cut.

**Context:** Portfolio project by Muhammad Atif, Master's student in Statistics & Data Science at UHasselt.

---

## 2. Working rules

- Work **one milestone at a time**, following `PROJECT_TRACKER.md`.
- Start each milestone with a **short plan**: the steps and the files it creates.
- Prefer **simple, readable code** over clever code.
- **Ask before** adding a new dependency, changing the folder structure, or deleting files.
- When something fails, explain the cause before fixing it.

### Updating the tracker
After each of these, update `PROJECT_TRACKER.md`:
- A checklist item is done → tick `[x]`
- A milestone starts or finishes → update its status emoji and Started/Done dates, plus the "Current status" table
- We hit a real problem → add a row to the **Issue log** (date, milestone, issue, status, solution)
- End of a work session → add one line to the **Progress log**
- Always update "Last updated" at the top

Status legend: ⬜ Not started · 🟨 In progress · ✅ Done · ⛔ Blocked

---

## 3. Tech stack (free / open source only)

| Purpose | Tool | Phase |
|---|---|---|
| Language | Python 3.11+ | 1 |
| HTTP / SPARQL | `requests`, `SPARQLWrapper` | 1 |
| Parsing HTML/XML | `beautifulsoup4`, `lxml` | 1 |
| Storage | Parquet (`pyarrow`) + **DuckDB** | 1 |
| Obligation rules | Plain Python **regex** (`re`). spaCy only if accuracy is too low (decided after M1.4) | 1 |
| Dashboard | **Streamlit** | 1 |
| Testing / linting | `pytest`, `ruff` | 1 |
| Transformations | **dbt-core** + `dbt-duckdb` | 2 |
| Orchestration | **Apache Airflow** (Docker) | 2 |
| Containers / CI | **Docker**, **GitHub Actions** | 2 |
| Local LLM | **Ollama** (7–8B model, runs on local GPU) | 3 |

No paid APIs or cloud services. Everything must run on one laptop (Windows, NVIDIA GPU).

---

## 4. Data sources

- **EUR-Lex / CELLAR SPARQL endpoint:** `https://publications.europa.eu/webapi/rdf/sparql`
  Use it for act metadata (CELEX number, title, date, type, subject/EuroVoc domain).
- **EUR-Lex full texts:** download per CELEX number (HTML or Formex XML).
- **National implementing measures (Belgium):** the same SPARQL endpoint (`cdm:measure_national_implementing_*`).
- **Flemish legislation:** Codex Vlaanderen open data API, `https://codex.opendata.api.vlaanderen.be/api` (free, no key). Full text of each law as JSON.

**Rules for fetching:**
- Be polite: rate-limit requests (e.g. 1 request/second) and retry with backoff.
- Cache downloads. Never re-download a file that already exists unless forced.
- **Directives only**, in the policy areas listed in `config/settings.yaml` (environment first, more added in M3.4).

---

## 5. Architecture (medallion)

```
EUR-Lex (SPARQL + texts)
   │
   ▼
bronze/   raw metadata + raw texts (Parquet / original files, never modified)
   │
   ▼
raw       tables written by Python: acts, sentences (DuckDB)
   │
   ▼
extract   regex rules (+ LLM in Phase 3) → raw.obligations
   │
   ▼
silver    dbt: clean and joined views
   │
   ▼
gold      dbt: obligations table + aggregates
   │
   ▼
Streamlit dashboard
```

---

## 6. Folder structure

```
eu-obligations-tracker/
├── CLAUDE.md
├── PROJECT_TRACKER.md
├── README.md
├── pyproject.toml / requirements.txt
├── .gitignore
├── main.py                 # runs full pipeline
├── config/
│   └── settings.yaml       # domain, date range, paths, rate limits
├── src/
│   ├── ingest/             # SPARQL queries, text downloads
│   ├── parse/              # split into articles / sentences
│   ├── extract/            # regex rules (later: LLM step)
│   ├── load/               # write to DuckDB
│   ├── transform/          # runs dbt
│   └── utils/              # logging, retries, helpers
├── .github/workflows/      # CI: lint and tests on every push
├── docker-compose.yml      # Airflow (database, web page, scheduler) and the dashboard
├── airflow/
│   ├── Dockerfile          # Airflow + a separate Python environment for the pipeline
│   └── dags/               # the pipeline as an Airflow DAG
├── dbt/                    # SQL models, data tests and docs
│   ├── models/             # staging, intermediate, marts
│   ├── macros/
│   └── tests/
├── dashboard/
│   └── app.py              # Streamlit
├── docs/                   # images for the README
├── notebooks/              # exploration only
├── tests/
└── data/                   # NOT committed to git
    ├── bronze/
    ├── tracker.duckdb      # schemas raw, silver and gold
    └── labels/             # hand-labelled sentences (small, can be committed)
```

---

## 7. Data model (first version)

- **acts**: `celex_id` (PK), `title`, `act_type`, `date_adopted`, `domain`, `url`, `ingested_at`
- **sentences**: `sentence_id` (PK), `celex_id` (FK), `article_no`, `paragraph_no`, `text`
- **obligations**: `obligation_id` (PK), `sentence_id` (FK), `celex_id` (FK), `addressee` (member_state / business / citizen / other), `obligation_type` (reporting / permit / record_keeping / prohibition / other), `deadline_text`, `method` (rule / llm), `confidence`
- **llm_answers**: `sentence_id` (PK), `text`, `model`, `prompt_version`, `is_obligation`, `addressee`, `obligation_type`, `action`, `deadline`, `reason`, `seconds`, `answered_at`. The LLM's check of each rule obligation. Never cleared: a sentence is asked again only when its text, the model or the prompt version changes

- **belgian_measures**: `measure_id` + `celex_id` (one law can implement several directives), `title`, `act_type`, `date_document`, the references, and `codex_id`, `found_by` (numac / date and title), `word_overlap` when found in Codex
- **flemish_laws**: `codex_id` (PK), `title`, `law_type`, `date_made`, `date_published`, `numac`, `is_federal`, `in_force`, `url`
- dbt mart **directive_flemish_laws**: one row per directive and Flemish (not federal) law

- **flemish_sentences**: `flemish_sentence_id` (PK), `codex_id` (FK), `article_no`, `text`, `is_amendment`. Only the current articles of laws in force, no annexes
- **flemish_obligations**: `flemish_obligation_id` (PK), `flemish_sentence_id` (FK), `codex_id`, `addressee` (government / business / citizen / other), `obligation_type`, `deadline_text`. Found by Dutch regex rules
- **embeddings**: `text_hash` + `model` (PK), `vector`. Never cleared, so a text is embedded only once
- **goldplating_matches**: `flemish_obligation_id`, `rank`, `sentence_id`, `similarity`. The closest EU obligations of the law's own directives
- **goldplating_answers**: `flemish_obligation_id` (PK), `text`, `eu_sentence_ids`, `model`, `prompt_version`, `verdict` (implements / stricter / extra / government_task / not_an_obligation), the LLM's facts (`creates_duty`, `addressee`, `eu_match_sentence_id`, `flemish_rule`, `eu_rule`, `comparison`), `reason`, `seconds`, `answered_at`. The verdict is set by code from the facts. Never cleared
- dbt mart **goldplating_flags**: one row per Flemish obligation with its verdict, the closest EU obligation, the law and the directive. `goes_beyond_eu` marks the candidates

---

## 8. Coding conventions

- Use `pathlib` for paths (Windows + Linux compatible).
- Config in `config/settings.yaml`, not hard-coded values.
- Use `logging`, not `print`, in pipeline code.
- Every pipeline step must be **idempotent** (safe to re-run).
- Type hints and short docstrings on functions.
- Run `ruff` and `pytest` before saying a milestone is done.
- Never commit `data/` (except `data/labels/`), `.env`, or virtual environments.
- Small, clear git commits per checklist item, e.g. `ingest: add SPARQL query for directives`.

---

## 9. Definition of done (per milestone)

1. All checklist items in `PROJECT_TRACKER.md` ticked
2. Code runs from a clean start with one command
3. Tests pass, `ruff` is clean
4. README updated if usage changed
5. Tracker updated (status, dates, progress log)

---

## 10. Out of scope (for now)

- Legal advice or treating extracted obligations as legally accurate. Outputs are **candidates for human review**.
- Languages other than English for EU texts (Dutch Flemish texts come in Phase 4).
- Paid tools, cloud hosting, user accounts.
