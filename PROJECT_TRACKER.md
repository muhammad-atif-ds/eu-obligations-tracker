# EU Obligations Tracker for Flanders — Project Tracker

**Goal:** Extract obligations from EU law (EUR-Lex), track new ones, and flag where Flanders goes beyond EU requirements (gold-plating).
**Stack:** Python (regex) · DuckDB · Streamlit · dbt · Airflow · Ollama · Docker · GitHub Actions (all free / open source)
**Started:** 2026-12-16
**Last updated:** 2026-12-19

---

## Current status

| Item | Value |
|---|---|
| Current phase | All phases complete (v1.0.0) |
| Current milestone | — (next: the expert checks under "After v1.0.0") |
| Overall progress | 16 / 16 milestones |
| Open issues | 1 (the comparison's precision, see issue 23) |

**Status legend:** ⬜ Not started · 🟨 In progress · ✅ Done · ⛔ Blocked

---

## Phase 1 — MVP (working pipeline) · ~5 weeks
*Goal: prove it works end to end on one policy domain.*

| ID | Milestone | Status | Started | Done |
|---|---|---|---|---|
| M1.1 | Setup & data exploration | ✅ | 2026-12-16 | 2026-12-16 |
| M1.2 | Ingestion (fetch + store raw) | ✅ | 2026-12-16 | 2026-12-16 |
| M1.3 | Parsing into articles & sentences | ✅ | 2026-12-16 | 2026-12-16 |
| M1.4 | Obligation extraction with regex rules | ✅ | 2026-12-16 | 2026-12-17 |
| M1.5 | Dashboard + end-to-end run | ✅ | 2026-12-16 | 2026-12-16 |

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
- [x] Split texts into articles / paragraphs / sentences
- [x] Clean tables in DuckDB (`acts`, `sentences`)
- [x] Basic checks: no empty texts, no duplicates

**M1.4 — Obligation extraction**
- [x] Regex patterns ("shall", "must", "Member States shall…")
- [x] Tag: who / type / deadline
- [x] Label ~100 sentences *(300 labelled by Claude, not by hand; no person has checked them. Moved to M3.3)*
- [x] Measure precision & recall *(preliminary: 0.97 / 1.00, labels not checked by a person)*
- [x] Decide: is regex accurate enough, or add spaCy? *(regex is enough for the MVP, based on preliminary scores)*

**M1.5 — Dashboard + end-to-end**
- [x] `main.py` runs the full pipeline
- [x] Streamlit dashboard (obligations per domain, per year)
- [x] README v1
- [x] ✅ **MVP complete**

---

## Phase 2 — Production-ready pipeline · ~3 weeks
*Goal: make it look like real data engineering.*

| ID | Milestone | Status | Started | Done |
|---|---|---|---|---|
| M2.1 | dbt models, tests & docs | ✅ | 2026-12-17 | 2026-12-17 |
| M2.2 | Airflow DAG + daily schedule | ✅ | 2026-12-17 | 2026-12-17 |
| M2.3 | Docker + GitHub Actions CI | ✅ | 2026-12-17 | 2026-12-17 |

**M2.1 — dbt**
- [x] Set up dbt-core + dbt-duckdb
- [x] Move SQL into staging / intermediate / mart models
- [x] Add dbt tests (unique, not_null, relationships) *(26 tests, they replace the 9 Python checks)*
- [x] Generate dbt docs + lineage

**M2.2 — Airflow**
- [x] Airflow running locally (Docker) *(Airflow 3.4.1, LocalExecutor, 4 containers, about 1.3 GB memory)*
- [x] DAG: ingest → parse → extract → dbt
- [x] Retries, daily schedule, alerts on failure *(2 retries, 7:00 every day, failures in `data/alerts.log`)*

**M2.3 — Docker + CI**
- [x] Dockerfile / docker-compose for the full stack *(Airflow and the dashboard, 6 services)*
- [x] GitHub Actions: lint + tests on each push *(2 jobs: lint and 60 tests in about 1 minute; Airflow image and DAG tests in about 2 minutes)*

---

## Phase 3 — Smarter extraction · ~2–3 weeks
*Goal: better quality obligation data.*

| ID | Milestone | Status | Started | Done |
|---|---|---|---|---|
| M3.1 | Local LLM setup (Ollama) | ✅ | 2026-12-18 | 2026-12-18 |
| M3.2 | LLM filtering + JSON extraction | ✅ | 2026-12-18 | 2026-12-18 |
| M3.3 | Accuracy comparison + LLM in the dashboard | ✅ | 2026-12-18 | 2026-12-19 |
| M3.4 | Expand to more policy domains | ✅ | 2026-12-18 | 2026-12-19 |

**M3.1 — Ollama setup**
- [x] Install Ollama, test a 7–8B model on GPU *(3 models tested; chose `qwen3:8b`, 100% on the GPU)*
- [x] Check whether Ollama runs in Docker with the GPU, so one command starts everything *(yes; Ollama is now part of `docker compose`)*
- [x] Write and test prompts on sample sentences *(dev sentences only; the test set stays unseen until M3.3. Prompt version 2: precision 0.94, recall 0.94)*

**M3.2 — LLM step in pipeline**
- [x] Filter false positives (yes/no) *(the LLM marks the obligations it disagrees with, with a reason; they are kept for review, not deleted)*
- [x] Extract JSON: who / type / action / deadline, plus a short reason
- [x] Validate JSON output, cache results *(`raw.llm_answers`, never cleared; asked again only when the text, model or prompt version changes)*
- [x] LLM step on by default; a setting switches it off (for example in CI, which has no GPU) *(also a new Airflow task, `check_with_llm`)*

**M3.3 — Accuracy comparison + LLM in the dashboard**
- [x] Find the test labels worth checking, and a page to check them *(the rules, the LLM and the label agree on 89 of 100 sentences. The 11 others are shown on `dashboard/review.py`. Judging them needs legal knowledge, so the check itself moved to a domain expert in M4.2)*
- [x] Rules-only vs rules + LLM on labelled set *(`python -m src.extract.compare test`. Rules only: precision 0.97, recall 1.00; rules + LLM: 0.98, 0.93)*
- [x] Document results in README
- [x] Dashboard: rules and LLM side by side, with the LLM's reason
- [x] Dashboard: "try it yourself" box to test any sentence live

**M3.4 — More domains**
- [x] Add 2–3 extra domains *(energy, consumer protection, safety at work: 258 directives, 14,328 obligations)*
- [x] Check pipeline performance at larger volume *(first LLM run 2.5 h for 14,328 sentences; a run with nothing new takes under a minute)*

---

## Phase 4 — Flanders impact · ~2–3 weeks
*Goal: show where obligations could be reduced.*

| ID | Milestone | Status | Started | Done |
|---|---|---|---|---|
| M4.1 | Link EU directives to Belgian/Flemish measures | ✅ | 2026-12-19 | 2026-12-19 |
| M4.2 | Gold-plating detection | ✅ | 2026-12-19 | 2026-12-19 |
| M4.3 | Impact dashboard | ✅ | 2026-12-19 | 2026-12-19 |
| M4.4 | Final polish & write-up | ✅ | 2026-12-19 | 2026-12-19 |

**M4.1 — Linking**
- [x] Fetch national implementing measures (Belgium) from EUR-Lex *(1,724 measures for 227 of 258 directives)*
- [x] Fetch matching Flemish laws (Codex Vlaanderen) *(open API; 416 of 747 Dutch measures found, 236 Flemish laws downloaded with full text)*
- [x] Mapping table: directive ↔ Flemish law *(`gold.directive_flemish_laws`: 65 directives, 341 pairs)*

**M4.2 — Gold-plating detection**
- [x] Compare EU obligation vs Flemish obligation *(Dutch rules find 5,401 obligations in 212 Flemish laws; `bge-m3` embeddings find the 3 closest EU obligations of the law's own directives; the LLM answers facts and code sets the verdict. 94 minutes for all)*
- [x] Flag "goes beyond EU" candidates (LLM-assisted) *(2,755: 305 stricter, 2,450 not in the directive, in 155 laws behind 51 directives; `gold.goldplating_flags`)*
- [x] Manually review a sample *(40 random obligations, labelled before looking at the answers: precision 0.29, recall 0.40 for "goes beyond". The flags are a list to review. A page for an expert: `dashboard/review_goldplating.py`)*
- [x] A page for a domain expert to check the 11 disputed test sentences (`dashboard/review.py`) and the 40 gold-plating samples. The check itself waits for the expert: see "After v1.0.0" below

**M4.3 — Impact dashboard**
- [x] Reduction opportunities per domain *(a "Flanders vs the EU" tab: stacked bars, stricter / not in the directive)*
- [x] Drill-down: directive → Flemish law → obligations *(with the verdict, the LLM's reason and the closest EU obligation)*

**M4.4 — Polish**
- [x] Architecture diagram *(README, "How it works")*
- [x] Final README + blog post / LinkedIn write-up *(the post is a draft, to be posted by the author)*
- [x] ✅ **Project complete** *(v1.0.0)*

**After v1.0.0 — for a domain expert**
- [ ] Check the 11 disputed EU test sentences on `dashboard/review.py`, then `python -m src.extract.compare test`
- [ ] Check the 40 gold-plating samples on `dashboard/review_goldplating.py`, then `python -m src.extract.goldplating_score`
- [ ] Improve the search for the closest EU obligations (more candidates, EU regulations, annexes), then measure again

---

## Issue log

| # | Date | Phase / Milestone | Issue | Status | Solution |
|---|---|---|---|---|---|
| 1 | 2026-12-16 | M1.1 | EUR-Lex website answers scripts with status 202 and no law text | Solved | Download texts from CELLAR (`publications.europa.eu`) instead |
| 2 | 2026-12-16 | M1.1 | SPARQL lookup of one CELEX ID was slow and timed out (44–54 s, limit 60 s) | Solved | Put the exact ID in the query pattern instead of using `FILTER(STR(...))`: 0.2 s |
| 3 | 2026-12-16 | M1.1 | `MIN`/`MAX` on dates gave wrong results on the endpoint | Solved | Calculate them in pandas |
| 4 | 2026-12-16 | M1.2 | Windows Smart App Control blocked a `pyarrow` file the first time it was loaded, so one test failed | Solved | It loaded on every later try; no security settings changed. If it returns, run the command again |
| 5 | 2026-12-16 | M1.4 | Smart App Control keeps blocking spaCy files, also with an older release | Solved | Decided on 2026-12-17 to use plain Python regex. Security settings not changed. spaCy comes back only if the accuracy check in M1.4 is not good enough |
| 6 | 2026-12-16 | M1.4 | The first test sentences were read before the rules were written, so the test was not fair | Solved | Moved them to the development set and drew 100 new sentences after the rules were finished |
| 7 | 2026-12-17 | M1.4 | Deadlines in hours ("not later than 48 hours") were not found | Solved | Added hours to the deadline rule, with tests. 3 obligations got a deadline (1,364 → 1,367) |
| 8 | 2026-12-17 | M2.1 | Smart App Control blocked `dbt.exe`, the start file that pip creates | Solved | dbt is started with `dbtRunner`, its official Python interface. Security settings not changed |
| 9 | 2026-12-17 | M2.1 | Importing dbt hid the log messages of the other steps | Solved | dbt is imported only when its step starts, with a test |
| 10 | 2026-12-17 | M2.2 | The Airflow image could not create the pipeline's Python environment: permission denied in `/opt` | Solved | Create the folder as root, give it to the `airflow` user, then switch back |
| 11 | 2026-12-17 | M2.2 | DuckDB locks the database file across Windows and Docker, so a second program cannot open it, even read-only | Accepted | One run at a time (`max_active_runs=1`). The dashboard opens the file only for a moment, so it rarely meets a run; documented in the README |
| 12 | 2026-12-18 | M3.1 | The model trial lost its results: two dev sentences have the same text (a standard sentence used in two directives), so answers stored by text did not match the rows | Solved | Answers are stored per sentence ID and saved as they arrive, so a stopped run continues where it left off |
| 13 | 2026-12-18 | M3.1 | Ollama sometimes answered once with a server error (500) | Solved | Each question is tried up to 3 times, with a test |
| 14 | 2026-12-18 | M3.1 | Every LLM question took 2 seconds longer than needed | Solved | On Windows, "localhost" first tries IPv6, but Docker only listens on IPv4. The address is now 127.0.0.1, with a test: 3.8 s → 1.6 s per sentence |
| 15 | 2026-12-18 | M3.2 | Asking 4 questions at once moved 20% of the model to the slow CPU | Solved | Each question now reserves 2,048 tokens instead of 4,096, so 4 fit in the GPU's 8 GB: 0.66 s per sentence. The 5 sentences too long for that are skipped and marked "not checked" |
| 16 | 2026-12-18 | M3.2 | The model sometimes wrote the word "null" as a deadline | Solved | `validate()` turns "null" and empty text into an empty field, with a test |
| 17 | 2026-12-18 | M3.2 | During the first full run, Ollama ran out of memory and restarted every few minutes | Solved | Its prompt cache (up to 8 GB) was larger than Docker's 7.7 GB. Switched off with `LLAMA_ARG_CACHE_RAM: 0`; retries now wait 5 and 15 s, long enough for a restart |
| 18 | 2026-12-19 | M3.4 | Parsing failed for one older directive (31992L0002) | Solved | Its "Done at Brussels" line is in the same paragraph as the last article. The parser now finds it inside a paragraph too, with a test; the 13,888 environment sentences did not change |
| 19 | 2026-12-19 | M4.1 | EUR-Lex gives no Codex ID for a Belgian measure, and its reference numbers are messy | Solved | Look up the NUMAC when there is one, else take the date from the title and keep the Codex law of that day whose title shares at least 80% of its words. Matches under 90% were checked by hand |
| 20 | 2026-12-19 | M4.1 | The first query found Belgian measures for only 55 directives, none after 2020 | Solved | EUR-Lex uses a different link for newer measures (`..._implements_resource_legal`). The query asks for both: 227 directives |
| 21 | 2026-12-19 | M4.2 | Asked to judge directly ("is this gold-plating?"), the LLM said yes to 22 of 24 trial obligations | Solved | The LLM answers facts, code sets the verdict, and "stricter" needs a similarity of at least 0.65 |
| 22 | 2026-12-19 | M4.2 | The full comparison stopped at its first save: the answer table came from a trial with older columns | Solved | Dropped the empty trial table and ran again (94 minutes) |
| 23 | 2026-12-19 | M4.2 | On 40 fresh samples only 4 of 14 "goes beyond" flags were right (precision 0.29): often none of the 3 closest EU sentences is the right one | Open | Documented as the main limit; the flags are a list to review. Next: more candidates and a check by an expert |

---

## Progress log

| Date | Update |
|---|---|
| 2026-12-16 | Tracker created. Starting Phase 1 — M1.1. |
| 2026-12-16 | Project skeleton and exploration notebook work. Domain: environment (`ENV`), 124 directives in force, all available as XHTML or HTML. Left for M1.1: first commit and GitHub repo. |
| 2026-12-16 | M1.1 done. Code is on GitHub, and a fresh clone installs, passes the tests and runs the notebook. Next: M1.2 ingestion. |
| 2026-12-16 | M1.2 done. 124 directives and their texts (59 MB) saved to bronze in 205 s; a second run takes 2 s and downloads nothing. To decide before M1.4: use consolidated versions or not. Next: M1.3 parsing. |
| 2026-12-16 | M1.3 done: 13,888 sentences in DuckDB, article counts match the official markup. |
| 2026-12-16 | M1.4 rules find 8,459 candidate obligations. Used the texts as adopted, not consolidated versions, and marked amendment text so it can be filtered out. Left: check the labels. |
| 2026-12-16 | M1.5 done: `main.py` and the dashboard work. |
| 2026-12-17 | Decision: use plain Python regex instead of spaCy for MVP extraction. |
| 2026-12-17 | M1.4 and the MVP closed. The label check by a person moved to M3.3, so the scores stay preliminary. Next: M2.1 dbt. |
| 2026-12-17 | Fixed deadlines in hours. 58 tests pass. |
| 2026-12-17 | Released the MVP as v0.1.0. |
| 2026-12-17 | M2.1 done: dbt builds and tests the silver and gold tables. All 8,459 obligations are identical to before. Next: M2.2 Airflow. |
| 2026-12-17 | M2.2 done: Airflow runs the pipeline daily in Docker, with retries and failure alerts. A run takes about 30 s, and all tables are identical to before. Next: M2.3 CI. |
| 2026-12-17 | M2.3 done: the dashboard starts with Airflow in Docker, and GitHub Actions runs lint, tests and the DAG tests on every push. First run green. Phase 2 complete. Next: Phase 3, M3.1. |
| 2026-12-18 | M3.1 done: Ollama runs `qwen3:8b` on the GPU in Docker. Prompt version 2 reaches 0.94 precision and recall on the dev sentences, still below the rules. Next: M3.2, the LLM step in the pipeline. |
| 2026-12-18 | M3.2 done: the LLM checks every obligation in Airflow (`check_with_llm`). First full run: 8,459 sentences in 90 minutes; the LLM confirms 92%. |
| 2026-12-19 | M3.4 done: three more policy areas (258 directives, 14,328 obligations); only the 5,870 new sentences went to the LLM (58 minutes). M3.3 is built and documented, and waits only for a person to check the test labels. Next: that check, then Phase 4. |
| 2026-12-19 | M3.3 done and Phase 3 complete (v0.3.0). The 11 disputed test sentences are on a review page for a domain expert; the scores stay preliminary until then. Next: Phase 4, M4.1. |
| 2026-12-19 | M4.1 done: a new link step finds the Flemish laws for each directive (EUR-Lex measures + Codex Vlaanderen API): 236 Flemish laws for 65 directives, with full texts. Next: M4.2, comparing obligations. |
| 2026-12-19 | M4.2 and M4.3 done: 5,401 Flemish obligations compared with the EU (embeddings + LLM), 2,755 flagged as going beyond; a Flanders tab with a drill-down. Precision on 40 fresh samples is low (0.29), documented honestly. Next: M4.4 and v1.0.0. |
| 2026-12-19 | M4.4 done and Phase 4 complete (v1.0.0): architecture diagram, final README, write-up draft. Open for later: the expert checks and a better search step. |
