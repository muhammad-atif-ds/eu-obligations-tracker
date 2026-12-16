# EU Obligations Tracker for Flanders — Project Tracker

**Goal:** Extract obligations from EU law (EUR-Lex), track new ones, and flag where Flanders goes beyond EU requirements (gold-plating).
**Stack:** Python · DuckDB · spaCy · Streamlit · dbt · Airflow · Ollama · Docker · GitHub Actions (all free / open source)
**Started:** 2026-12-16
**Last updated:** 2026-12-16

---

## Current status

| Item | Value |
|---|---|
| Current phase | Phase 1 — MVP |
| Current milestone | M1.3 — Parsing (not started) |
| Overall progress | 2 / 16 milestones |
| Open issues | 0 |

**Status legend:** ⬜ Not started · 🟨 In progress · ✅ Done · ⛔ Blocked

---

## Phase 1 — MVP (working pipeline) · ~5 weeks
*Goal: prove it works end to end on one policy domain.*

| ID | Milestone | Status | Started | Done |
|---|---|---|---|---|
| M1.1 | Setup & data exploration | ✅ | 2026-12-16 | 2026-12-16 |
| M1.2 | Ingestion (fetch + store raw) | ✅ | 2026-12-16 | 2026-12-16 |
| M1.3 | Parsing into articles & sentences | ⬜ | | |
| M1.4 | Obligation extraction with spaCy rules | ⬜ | | |
| M1.5 | Dashboard + end-to-end run | ⬜ | | |

**M1.1 — Setup & data exploration**
- [x] Create GitHub repo, Python venv, folder structure
- [x] Test EUR-Lex SPARQL endpoint queries
- [x] Understand CELEX IDs and available file formats
- [x] Choose one policy domain (e.g. environment)
- [x] Notebook: fetch a list of directives for that domain

**M1.2 — Ingestion**
- [x] Script to fetch directive metadata
- [x] Script to download full texts
- [x] Save raw data as Parquet (bronze) *(directive list as Parquet, texts as original files)*
- [x] Error handling + retries
- [x] Incremental load (only new acts)

**M1.3 — Parsing**
- [ ] Split texts into articles / paragraphs / sentences
- [ ] Clean tables in DuckDB (`acts`, `sentences`)
- [ ] Basic checks: no empty texts, no duplicates

**M1.4 — Obligation extraction**
- [ ] spaCy patterns ("shall", "must", "Member States shall…")
- [ ] Tag: who / type / deadline
- [ ] Hand-label ~100 sentences
- [ ] Measure precision & recall

**M1.5 — Dashboard + end-to-end**
- [ ] `main.py` runs the full pipeline
- [ ] Streamlit dashboard (obligations per domain, per year)
- [ ] README v1
- [ ] ✅ **MVP complete**

---

## Phase 2 — Production-ready pipeline · ~3 weeks
*Goal: make it look like real data engineering.*

| ID | Milestone | Status | Started | Done |
|---|---|---|---|---|
| M2.1 | dbt models, tests & docs | ⬜ | | |
| M2.2 | Airflow DAG + daily schedule | ⬜ | | |
| M2.3 | Docker + GitHub Actions CI | ⬜ | | |

**M2.1 — dbt**
- [ ] Set up dbt-core + dbt-duckdb
- [ ] Move SQL into staging / intermediate / mart models
- [ ] Add dbt tests (unique, not_null, relationships)
- [ ] Generate dbt docs + lineage

**M2.2 — Airflow**
- [ ] Airflow running locally (Docker)
- [ ] DAG: ingest → parse → extract → dbt
- [ ] Retries, daily schedule, alerts on failure

**M2.3 — Docker + CI**
- [ ] Dockerfile / docker-compose for the full stack
- [ ] GitHub Actions: lint + tests on each push

---

## Phase 3 — Smarter extraction · ~2–3 weeks
*Goal: better quality obligation data.*

| ID | Milestone | Status | Started | Done |
|---|---|---|---|---|
| M3.1 | Local LLM setup (Ollama) | ⬜ | | |
| M3.2 | LLM filtering + JSON extraction | ⬜ | | |
| M3.3 | Accuracy comparison | ⬜ | | |
| M3.4 | Expand to more policy domains | ⬜ | | |

**M3.1 — Ollama setup**
- [ ] Install Ollama, test a 7–8B model on GPU
- [ ] Write and test prompts on sample sentences

**M3.2 — LLM step in pipeline**
- [ ] Filter false positives (yes/no)
- [ ] Extract JSON: who / type / action / deadline
- [ ] Validate JSON output, cache results

**M3.3 — Accuracy comparison**
- [ ] Rules-only vs rules + LLM on labelled set
- [ ] Document results in README

**M3.4 — More domains**
- [ ] Add 2–3 extra domains
- [ ] Check pipeline performance at larger volume

---

## Phase 4 — Flanders impact · ~2–3 weeks
*Goal: show where obligations could be reduced.*

| ID | Milestone | Status | Started | Done |
|---|---|---|---|---|
| M4.1 | Link EU directives to Belgian/Flemish measures | ⬜ | | |
| M4.2 | Gold-plating detection | ⬜ | | |
| M4.3 | Impact dashboard | ⬜ | | |
| M4.4 | Final polish & write-up | ⬜ | | |

**M4.1 — Linking**
- [ ] Fetch national implementing measures (Belgium) from EUR-Lex
- [ ] Fetch matching Flemish laws (Codex Vlaanderen)
- [ ] Mapping table: directive ↔ Flemish law

**M4.2 — Gold-plating detection**
- [ ] Compare EU obligation vs Flemish obligation
- [ ] Flag "goes beyond EU" candidates (LLM-assisted)
- [ ] Manually review a sample

**M4.3 — Impact dashboard**
- [ ] Reduction opportunities per domain
- [ ] Drill-down: directive → Flemish law → obligations

**M4.4 — Polish**
- [ ] Architecture diagram
- [ ] Final README + blog post / LinkedIn write-up
- [ ] ✅ **Project complete**

---

## Issue log

| # | Date | Phase / Milestone | Issue | Status | Solution |
|---|---|---|---|---|---|
| 1 | 2026-12-16 | M1.1 | EUR-Lex website answers scripts with status 202 and no law text | Solved | Download texts from CELLAR (`publications.europa.eu`) instead |
| 2 | 2026-12-16 | M1.1 | SPARQL lookup of one CELEX ID was slow and timed out (44–54 s, limit 60 s) | Solved | Put the exact ID in the query pattern instead of using `FILTER(STR(...))`: 0.2 s |
| 3 | 2026-12-16 | M1.1 | `MIN`/`MAX` on dates gave wrong results on the endpoint | Solved | Calculate them in pandas |
| 4 | 2026-12-16 | M1.2 | Windows Smart App Control blocked a `pyarrow` file the first time it was loaded, so one test failed | Solved | It loaded on every later try; no security settings changed. If it returns, run the command again |

---

## Progress log

| Date | Update |
|---|---|
| 2026-12-16 | Tracker created. Starting Phase 1 — M1.1. |
| 2026-12-16 | Project skeleton and exploration notebook work. Domain: environment (`ENV`), 124 directives in force, all available as XHTML or HTML. Left for M1.1: first commit and GitHub repo. |
| 2026-12-16 | M1.1 done. Code is on GitHub, and a fresh clone installs, passes the tests and runs the notebook. Next: M1.2 ingestion. |
| 2026-12-16 | M1.2 done. 124 directives and their texts (59 MB) saved to bronze in 205 s; a second run takes 2 s and downloads nothing. To decide before M1.4: use consolidated versions or not. Next: M1.3 parsing. |
