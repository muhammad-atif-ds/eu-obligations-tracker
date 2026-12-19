"""Check the gold-plating sample by hand: streamlit run dashboard/review_goldplating.py

Shows the 40 sampled Flemish obligations with the closest EU obligations. A person with legal
knowledge chooses a verdict for each; it goes into data/labels/goldplating_sample.csv, marked as
checked by a person. Then `python -m src.extract.goldplating_score` gives the new scores.
"""

import sys
from pathlib import Path

import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).parents[1]))

from src.extract.goldplating import VERDICT_NAMES  # noqa: E402
from src.extract.goldplating_score import save_review  # noqa: E402
from src.load.database import read_table  # noqa: E402
from src.utils.config import ROOT, load_settings  # noqa: E402

HOW_TO = """
**For each Flemish sentence, compare it with the EU obligations below it and choose one verdict.**

| Verdict | When |
|---|---|
| Stricter than the EU | The same duty, but Flanders asks more: a shorter deadline, a lower limit |
| Not in the EU directive | A duty for businesses or citizens that the EU sentences do not ask for |
| Implements the EU rule | The EU duty itself, or the practical detail of how to meet it |
| Task for the government | A duty for a Flemish government body, not for businesses or citizens |
| Not an obligation | A definition, a right, a permission or a change to another law |

The three EU sentences are the closest in meaning, not always the right ones. When none is about
the same thing, the directive may still say it elsewhere: open the directive to check.
"""

EU_CANDIDATES = """
SELECT matches.flemish_obligation_id, matches.rank, matches.similarity, sentences.text,
       sentences.celex_id
FROM raw.goldplating_matches AS matches
JOIN raw.sentences AS sentences USING (sentence_id)
ORDER BY matches.flemish_obligation_id, matches.rank
"""
ANSWERS = "SELECT flemish_obligation_id, verdict, reason FROM raw.goldplating_answers"


def show_obligation(number: int, row: pd.Series, candidates: pd.DataFrame, page: str) -> tuple:
    """Show one Flemish obligation with its EU candidates. Returns the person's verdict."""
    st.markdown(f"#### {number}. {row['flemish_obligation_id']}")
    st.markdown(f"> {row['text']}")
    codex_id = row["flemish_obligation_id"].split("-")[1]
    st.caption(f"[Open the Flemish law in Codex]({page.format(codex_id=codex_id)})")
    for eu in candidates.itertuples(index=False):
        st.markdown(f"- *EU {eu.celex_id}, {eu.similarity:.2f} close:* {eu.text}")
    llm_verdict = VERDICT_NAMES.get(row.get("verdict"), "No answer yet")
    st.markdown(f"**The LLM:** {llm_verdict}  \n*Why: {row.get('reason') or '-'}*")

    names = list(VERDICT_NAMES.values())
    checked = bool(row["reviewed_by_human"])
    choice = st.radio(
        "Your verdict",
        names,
        index=names.index(VERDICT_NAMES[row["label"]]) if checked else None,
        key=f"verdict_{row['flemish_obligation_id']}",
    )
    st.divider()
    return row["flemish_obligation_id"], choice


def main() -> None:
    """Build the page."""
    st.set_page_config(page_title="Check the gold-plating sample", layout="centered")
    st.title("Check the gold-plating sample")
    settings = load_settings()
    path = ROOT / settings["paths"]["labels"] / "goldplating_sample.csv"
    database = ROOT / settings["paths"]["database"]
    sample = pd.read_csv(path)
    try:
        candidates = read_table(database, EU_CANDIDATES)
        answers = read_table(database, ANSWERS)
    except Exception:  # no comparison has run yet
        st.error("No comparison yet. Run `python -m src.extract.goldplating` first.")
        st.stop()
    sample = sample.merge(answers, on="flemish_obligation_id", how="left")

    done = int(sample["reviewed_by_human"].sum())
    st.write(
        f"{len(sample)} Flemish obligations, chosen at random. Checked by a person so far: "
        f"**{done} of {len(sample)}**."
    )
    with st.expander("How to decide", expanded=done == 0):
        st.markdown(HOW_TO)

    with st.form("review"):
        results = [
            show_obligation(
                number,
                row,
                candidates[candidates["flemish_obligation_id"] == row["flemish_obligation_id"]],
                settings["codex"]["page"],
            )
            for number, (_, row) in enumerate(sample.iterrows(), start=1)
        ]
        saved = st.form_submit_button("Save my verdicts", type="primary")

    if saved:
        to_code = {name: code for code, name in VERDICT_NAMES.items()}
        answered = [(obligation, choice) for obligation, choice in results if choice is not None]
        for obligation, choice in answered:
            save_review(path, obligation, to_code[choice])
        st.success(
            f"Saved {len(answered)} verdicts. To see the new scores, run "
            "`python -m src.extract.goldplating_score`."
        )


main()
