"""Check the disputed test sentences by hand: streamlit run dashboard/review.py

Shows the test sentences where the rules, the LLM and the label do not all agree. A person answers
each one; the answer goes into data/labels/labelled_sentences.csv, marked as checked by a person.
"""

import sys
from pathlib import Path

import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).parents[1]))

from src.extract.compare import answers_file, read_saved_answers  # noqa: E402
from src.extract.llm import ADDRESSEES, TYPES  # noqa: E402
from src.extract.review import disputed, save_review  # noqa: E402
from src.utils.config import ROOT, load_settings  # noqa: E402

ANSWER = {True: "An obligation", False: "Not an obligation"}

HOW_TO = """
**For each sentence, ask one question: does it require someone to do, or not to do, something?**

| Counts | Does not count |
|---|---|
| Duties: "Member States shall report..." | Permissions: "Member States may..." |
| Passive duties: "Waste shall be treated..." | Definitions: "'waste' means..." |
| Limits: "may be hunted only in..." | Edits to a law: "Article 3 shall be replaced by..." |
| Duties of the Commission and EU bodies | Scope and start dates: "This Directive shall apply" |

If it is an obligation, also choose who must act **according to the words of the sentence**
("other" when it names nobody) and what kind of obligation it is. When in doubt, choose what a
reader of the law would expect, and move on: there is no perfect answer for every sentence.
"""


def default_choice(row: pd.Series, column: str, options: list[str]) -> int:
    """Pre-select the label's value if it has one, else the LLM's, else the rules'."""
    for value in (row[column], row[f"llm_{column}"], row[f"rules_{column}"]):
        if isinstance(value, str) and value in options:
            return options.index(value)
    return options.index("other")


def show_sentence(number: int, row: pd.Series, act_page: str) -> tuple:
    """Show one sentence with what the rules and the LLM said. Returns the person's answer."""
    st.markdown(f"#### {number}. {row['sentence_id']}")
    st.markdown(f"> {row['text']}")
    st.caption(f"[Open the law on EUR-Lex]({act_page.format(celex_id=row['sentence_id'][:10])})")
    rules_box, llm_box = st.columns(2)
    rules_box.markdown(f"**The rules:** {ANSWER[row['rules_says']]}")
    llm_box.markdown(f"**The LLM:** {ANSWER[row['llm_says']]}  \n*Why: {row['llm_reason']}*")

    checked = bool(row["reviewed_by_human"])
    choice = st.radio(
        "Your answer",
        list(ANSWER.values()),
        index=(0 if row["is_obligation"] else 1) if checked else None,
        key=f"answer_{row['sentence_id']}",
        horizontal=True,
    )
    who_box, type_box = st.columns(2)
    addressee = who_box.selectbox(
        "If it is an obligation: who must act?",
        ADDRESSEES,
        index=default_choice(row, "addressee", ADDRESSEES),
        key=f"who_{row['sentence_id']}",
    )
    kind = type_box.selectbox(
        "If it is an obligation: what kind?",
        TYPES,
        index=default_choice(row.rename({"obligation_type": "type"}), "type", TYPES),
        key=f"type_{row['sentence_id']}",
    )
    st.divider()
    return row["sentence_id"], choice, addressee, kind


def main() -> None:
    """Build the page."""
    st.set_page_config(page_title="Check the disputed sentences", layout="centered")
    st.title("Check the disputed test sentences")
    settings = load_settings()
    path = ROOT / settings["paths"]["labels"] / "labelled_sentences.csv"
    labels = pd.read_csv(path)
    labels = labels[labels["split"] == "test"]
    answers = read_saved_answers(answers_file(settings, "test"))
    if not answers:
        st.error("No saved LLM answers yet. Run `python -m src.extract.compare test` first.")
        st.stop()

    to_check = disputed(labels, answers)
    done = int(to_check["reviewed_by_human"].sum()) if not to_check.empty else 0
    st.write(
        f"In {len(labels) - len(to_check)} of the {len(labels)} test sentences, the rules, the LLM "
        f"and the label all agree. These **{len(to_check)}** do not. "
        f"Checked so far: **{done} of {len(to_check)}**."
    )
    with st.expander("How to decide", expanded=done == 0):
        st.markdown(HOW_TO)

    with st.form("review"):
        results = [
            show_sentence(number, row, settings["sources"]["act_page"])
            for number, (_, row) in enumerate(to_check.iterrows(), start=1)
        ]
        saved = st.form_submit_button("Save my answers", type="primary")

    if saved:
        answered = [result for result in results if result[1] is not None]
        for sentence_id, choice, addressee, kind in answered:
            save_review(path, sentence_id, choice == ANSWER[True], addressee, kind)
        st.success(
            f"Saved {len(answered)} answers. To see the new scores, run "
            "`python -m src.extract.compare test`."
        )


main()
