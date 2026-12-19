"""Dashboard for the extracted obligations: streamlit run dashboard/app.py"""

import sys
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

# Streamlit starts in dashboard/, so add the project folder to find src/
sys.path.insert(0, str(Path(__file__).parents[1]))

from dashboard.flanders import show_flanders  # noqa: E402
from src.extract import llm  # noqa: E402
from src.extract.rules import extract_obligation  # noqa: E402
from src.load.database import read_table  # noqa: E402
from src.utils.config import ROOT, load_settings  # noqa: E402

BLUE = "#257de0"

ADDRESSEE_NAMES = {
    "member_state": "Member States",
    "eu_institution": "EU institutions",
    "business": "Businesses",
    "citizen": "Citizens",
    "other": "Not named in the sentence",
}
TYPE_NAMES = {
    "reporting": "Reporting",
    "permit": "Permits",
    "record_keeping": "Record keeping",
    "prohibition": "Prohibitions",
    "other": "Other",
}

# The LLM's check of each obligation the rules found
CONFIRMED, REJECTED, NOT_CHECKED = "Confirmed", "Rejected", "Not checked yet"

QUERY = "SELECT * FROM gold.obligations ORDER BY year_adopted DESC, sentence_id"


@st.cache_data(ttl=600)
def load_obligations(database: str) -> pd.DataFrame:
    """Read all obligations, with readable names for the categories."""
    data = read_table(Path(database), QUERY)
    for column in ("addressee", "llm_addressee"):
        data[column] = data[column].map(ADDRESSEE_NAMES)
    for column in ("obligation_type", "llm_obligation_type"):
        data[column] = data[column].map(TYPE_NAMES)
    data["llm_check"] = data["llm_is_obligation"].map({True: CONFIRMED, False: REJECTED})
    data["llm_check"] = data["llm_check"].fillna(NOT_CHECKED)
    return data


def choose_filters(data: pd.DataFrame) -> pd.DataFrame:
    """Show the filters in one row and return the matching obligations."""
    domain_box, addressee_box, type_box = st.columns(3)
    domains = domain_box.multiselect("Domain", sorted(data["domain"].unique()))
    addressees = addressee_box.multiselect("Who must act", list(ADDRESSEE_NAMES.values()))
    types = type_box.multiselect("Type", list(TYPE_NAMES.values()))
    search_box, check_box, amendment_box = st.columns([2, 1, 1], vertical_alignment="bottom")
    word = search_box.text_input("Search in the text", placeholder="for example: waste")
    checks = check_box.multiselect(
        "LLM check",
        [CONFIRMED, REJECTED, NOT_CHECKED],
        help="The rules find the candidates. The local LLM then reads each one and says whether "
        "it agrees that it is an obligation.",
    )
    with_amendments = amendment_box.toggle(
        "Include amendments",
        value=True,
        help="Amendments are new text for an older directive. "
        "Including them can count the old and the new version of the same obligation.",
    )

    if domains:
        data = data[data["domain"].isin(domains)]
    if addressees:
        data = data[data["addressee"].isin(addressees)]
    if types:
        data = data[data["obligation_type"].isin(types)]
    if word:
        data = data[data["text"].str.contains(word, case=False, regex=False)]
    if checks:
        data = data[data["llm_check"].isin(checks)]
    if not with_amendments:
        data = data[~data["is_amendment"]]
    return data


def show_numbers(data: pd.DataFrame) -> None:
    """Show the main numbers for the current selection."""
    boxes = st.columns(5)
    boxes[0].metric("Candidate obligations", f"{len(data):,}")
    boxes[1].metric("Confirmed by the LLM", f"{(data['llm_check'] == CONFIRMED).sum():,}")
    boxes[2].metric("Directives", data["celex_id"].nunique())
    boxes[3].metric("Reporting duties", f"{(data['obligation_type'] == 'Reporting').sum():,}")
    boxes[4].metric("With a deadline", f"{data['deadline_text'].notna().sum():,}")


def show_year_chart(data: pd.DataFrame) -> None:
    """Bar chart: obligations per year in which the directive was adopted."""
    st.subheader("Obligations by year of adoption")
    per_year = data.groupby("year_adopted").agg(
        obligations=("obligation_id", "count"), directives=("celex_id", "nunique")
    )
    chart = (
        alt.Chart(per_year.reset_index())
        .mark_bar(color=BLUE, size=10, cornerRadiusEnd=3)
        .encode(
            x=alt.X("year_adopted:Q", title=None, axis=alt.Axis(format="d", grid=False)),
            y=alt.Y("obligations:Q", title="Obligations"),
            tooltip=[
                alt.Tooltip("year_adopted:Q", title="Year", format="d"),
                alt.Tooltip("obligations:Q", title="Obligations", format=","),
                alt.Tooltip("directives:Q", title="Directives"),
            ],
        )
        .properties(height=280)
    )
    st.altair_chart(chart, width="stretch")


def show_category_chart(data: pd.DataFrame, column: str, title: str) -> None:
    """Horizontal bar chart: obligations per category, largest first."""
    st.subheader(title)
    counts = data[column].value_counts().rename_axis("name").reset_index(name="obligations")
    # End the axis after the longest bar, so there is room for its number
    axis_end = float(counts["obligations"].max()) * 1.2
    base = alt.Chart(counts).encode(
        y=alt.Y("name:N", sort="-x", title=None, axis=alt.Axis(labelLimit=220)),
        x=alt.X(
            "obligations:Q",
            title=None,
            axis=None,
            scale=alt.Scale(domain=[0, axis_end], nice=False),
        ),
        tooltip=[
            alt.Tooltip("name:N", title="Category"),
            alt.Tooltip("obligations:Q", title="Obligations", format=","),
        ],
    )
    bars = base.mark_bar(color=BLUE, size=18, cornerRadiusEnd=3)
    numbers = base.mark_text(align="left", dx=5, color="#808080").encode(
        text=alt.Text("obligations:Q", format=",")
    )
    st.altair_chart((bars + numbers).properties(height=200), width="stretch")


def show_table(data: pd.DataFrame) -> None:
    """Show the obligations themselves, with a link to the law."""
    st.subheader("The obligations")
    st.caption("The rules and the LLM side by side. Columns marked LLM are the LLM's answer.")
    st.dataframe(
        data[
            ["text", "addressee", "obligation_type", "deadline_text", "confidence"]
            + ["llm_check", "llm_reason", "llm_addressee", "llm_obligation_type", "llm_action"]
            + ["year_adopted", "celex_id", "article_no", "url"]
        ],
        column_config={
            "text": st.column_config.TextColumn("Text", width="large"),
            "addressee": "Who must act",
            "obligation_type": "Type",
            "deadline_text": "Deadline",
            "confidence": st.column_config.TextColumn(
                "Confidence", help="High when the sentence names who must act"
            ),
            "llm_check": "LLM check",
            "llm_reason": st.column_config.TextColumn("LLM: why", width="large"),
            "llm_addressee": "LLM: who",
            "llm_obligation_type": "LLM: type",
            "llm_action": "LLM: action",
            "year_adopted": st.column_config.NumberColumn("Year", format="%d"),
            "celex_id": "CELEX",
            "article_no": "Article",
            "url": st.column_config.LinkColumn("Law", display_text="Open"),
        },
        hide_index=True,
    )


def show_overview(data: pd.DataFrame) -> None:
    """The filters, numbers, charts and table of all obligations."""
    selection = choose_filters(data)
    if selection.empty:
        st.info("No obligations match these filters.")
        return
    show_numbers(selection)
    show_year_chart(selection)
    left, right = st.columns(2)
    with left:
        show_category_chart(selection, "addressee", "Who must act")
    with right:
        show_category_chart(selection, "obligation_type", "Type of obligation")
    show_table(selection)


def show_try_box(settings: dict) -> None:
    """Let a visitor type any sentence, and show what the rules and the LLM make of it."""
    st.subheader("Try any sentence")
    sentence = st.text_area(
        "A sentence from a law",
        value="By 31 March 2027, Member States shall report to the Commission on their progress.",
    )
    if not st.button("Check it", type="primary") or not sentence.strip():
        return

    rules_box, llm_box = st.columns(2)
    with rules_box:
        st.markdown("**The rules**")
        found = extract_obligation(sentence)
        if found:
            st.success("An obligation")
            st.write(f"Who must act: {ADDRESSEE_NAMES[found['addressee']]}")
            st.write(f"Type: {TYPE_NAMES[found['obligation_type']]}")
            st.write(f"Deadline: {found['deadline_text'] or 'none'}")
        else:
            st.info("Not an obligation")
    with llm_box:
        st.markdown(f"**The LLM** ({settings.get('llm', {}).get('model', 'switched off')})")
        if not settings.get("llm", {}).get("enabled"):
            st.warning("The LLM is switched off in config/settings.yaml.")
            return
        try:
            with st.spinner("Asking the local LLM..."):
                answer = llm.ask(sentence, settings)
        except llm.LlmError as error:
            st.warning(f"No answer from the LLM: {error}")
            return
        if answer["is_obligation"]:
            st.success("An obligation")
            st.write(f"Who must act: {ADDRESSEE_NAMES[answer['addressee']]}")
            st.write(f"Type: {TYPE_NAMES[answer['obligation_type']]}")
            st.write(f"Action: {answer['action'] or 'not given'}")
            st.write(f"Deadline: {answer['deadline'] or 'none'}")
        else:
            st.info("Not an obligation")
        st.caption(f"Why: {answer['reason']} ({answer['seconds']} s)")


def main() -> None:
    """Build the page."""
    st.set_page_config(page_title="EU Obligations Tracker", layout="wide")
    st.title("EU Obligations Tracker")
    st.caption(
        "Obligations in EU directives that are in force, found by text rules and checked by a "
        "local LLM. These are candidates for human review, not legal advice."
    )

    settings = load_settings()
    database = ROOT / settings["paths"]["database"]
    if not database.exists():
        st.error("No data yet. Run `python main.py` first.")
        st.stop()

    overview, flanders, try_it = st.tabs(
        ["EU obligations", "Flanders vs the EU", "Try it yourself"]
    )
    with overview:
        show_overview(load_obligations(str(database)))
    with flanders:
        show_flanders(database)
    with try_it:
        show_try_box(settings)


main()
