"""Dashboard for the extracted obligations: streamlit run dashboard/app.py"""

import sys
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

# Streamlit starts in dashboard/, so add the project folder to find src/
sys.path.insert(0, str(Path(__file__).parents[1]))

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

QUERY = """
    SELECT o.*, s.text, s.article_no, s.is_amendment, a.title, a.domain, a.url,
           year(a.date_adopted) AS year
    FROM gold.obligations AS o
    JOIN silver.sentences AS s USING (sentence_id)
    JOIN silver.acts AS a ON a.celex_id = o.celex_id
    ORDER BY year DESC, sentence_id
"""


@st.cache_data(ttl=600)
def load_obligations(database: str) -> pd.DataFrame:
    """Read all obligations, with readable names for the categories."""
    data = read_table(Path(database), QUERY)
    data["addressee"] = data["addressee"].map(ADDRESSEE_NAMES)
    data["obligation_type"] = data["obligation_type"].map(TYPE_NAMES)
    return data


def choose_filters(data: pd.DataFrame) -> pd.DataFrame:
    """Show the filters in one row and return the matching obligations."""
    domain_box, addressee_box, type_box = st.columns(3)
    domains = domain_box.multiselect("Domain", sorted(data["domain"].unique()))
    addressees = addressee_box.multiselect("Who must act", list(ADDRESSEE_NAMES.values()))
    types = type_box.multiselect("Type", list(TYPE_NAMES.values()))
    search_box, amendment_box = st.columns([2, 1], vertical_alignment="bottom")
    word = search_box.text_input("Search in the text", placeholder="for example: waste")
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
    if not with_amendments:
        data = data[~data["is_amendment"]]
    return data


def show_numbers(data: pd.DataFrame) -> None:
    """Show the main numbers for the current selection."""
    boxes = st.columns(4)
    boxes[0].metric("Candidate obligations", f"{len(data):,}")
    boxes[1].metric("Directives", data["celex_id"].nunique())
    boxes[2].metric("Reporting duties", f"{(data['obligation_type'] == 'Reporting').sum():,}")
    boxes[3].metric("With a deadline", f"{data['deadline_text'].notna().sum():,}")


def show_year_chart(data: pd.DataFrame) -> None:
    """Bar chart: obligations per year in which the directive was adopted."""
    st.subheader("Obligations by year of adoption")
    per_year = data.groupby("year").agg(
        obligations=("obligation_id", "count"), directives=("celex_id", "nunique")
    )
    chart = (
        alt.Chart(per_year.reset_index())
        .mark_bar(color=BLUE, size=10, cornerRadiusEnd=3)
        .encode(
            x=alt.X("year:Q", title=None, axis=alt.Axis(format="d", grid=False)),
            y=alt.Y("obligations:Q", title="Obligations"),
            tooltip=[
                alt.Tooltip("year:Q", title="Year", format="d"),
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
    st.dataframe(
        data[
            ["text", "addressee", "obligation_type", "deadline_text", "confidence"]
            + ["year", "celex_id", "article_no", "url"]
        ],
        column_config={
            "text": st.column_config.TextColumn("Text", width="large"),
            "addressee": "Who must act",
            "obligation_type": "Type",
            "deadline_text": "Deadline",
            "confidence": st.column_config.TextColumn(
                "Confidence", help="High when the sentence names who must act"
            ),
            "year": st.column_config.NumberColumn("Year", format="%d"),
            "celex_id": "CELEX",
            "article_no": "Article",
            "url": st.column_config.LinkColumn("Law", display_text="Open"),
        },
        hide_index=True,
    )


def main() -> None:
    """Build the page."""
    st.set_page_config(page_title="EU Obligations Tracker", layout="wide")
    st.title("EU Obligations Tracker")
    st.caption(
        "Obligations found by simple text rules in EU directives that are in force. "
        "These are candidates for human review, not legal advice."
    )

    database = ROOT / load_settings()["paths"]["database"]
    if not database.exists():
        st.error("No data yet. Run `python main.py` first.")
        st.stop()

    selection = choose_filters(load_obligations(str(database)))
    if selection.empty:
        st.info("No obligations match these filters.")
        st.stop()

    show_numbers(selection)
    show_year_chart(selection)
    left, right = st.columns(2)
    with left:
        show_category_chart(selection, "addressee", "Who must act")
    with right:
        show_category_chart(selection, "obligation_type", "Type of obligation")
    show_table(selection)


main()
