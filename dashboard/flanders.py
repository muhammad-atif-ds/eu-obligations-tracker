"""The Flanders tab of the dashboard: where Flemish law asks more than the EU directives."""

from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

from src.extract.goldplating import VERDICT_NAMES
from src.load.database import read_table

BLUE, ORANGE = "#257de0", "#f47230"

BEYOND = [VERDICT_NAMES["stricter"], VERDICT_NAMES["extra"]]
NOT_COMPARED = "Not compared yet"


@st.cache_data(ttl=600)
def load_flags(database: str) -> pd.DataFrame:
    """Read every Flemish obligation with its verdict, with readable verdict names."""
    data = read_table(Path(database), "SELECT * FROM gold.goldplating_flags")
    data["verdict"] = data["verdict"].map(VERDICT_NAMES).fillna(NOT_COMPARED)
    data["domain"] = data["domain"].fillna("unknown")
    return data


@st.cache_data(ttl=600)
def load_links(database: str) -> pd.DataFrame:
    """Read which Flemish laws belong to which directive."""
    return read_table(Path(database), "SELECT * FROM gold.directive_flemish_laws")


def show_numbers(flags: pd.DataFrame) -> None:
    """The main numbers: how many Flemish obligations go beyond the EU."""
    beyond = flags[flags["goes_beyond_eu"]]
    boxes = st.columns(4)
    boxes[0].metric("Flemish obligations", f"{len(flags):,}")
    boxes[1].metric("Go beyond the EU", f"{len(beyond):,}", help="Stricter or not in the directive")
    boxes[2].metric("Flemish laws with these", beyond["codex_id"].nunique())
    boxes[3].metric("Directives behind them", beyond["celex_id"].nunique())


def show_domain_chart(flags: pd.DataFrame) -> None:
    """Stacked bars: per domain, the obligations that are stricter or not in the directive."""
    st.subheader("Reduction opportunities per domain")
    beyond = flags[flags["goes_beyond_eu"]]
    if beyond.empty:
        st.info("No Flemish obligations go beyond the EU in this selection.")
        return
    counts = beyond.groupby(["domain", "verdict"]).size().reset_index(name="obligations")
    # The largest domain first; sorting in pandas keeps each domain on its own row
    order = beyond["domain"].value_counts().index.tolist()
    chart = (
        alt.Chart(counts)
        .mark_bar(size=22, stroke="white", strokeWidth=2)
        .encode(
            y=alt.Y("domain:N", sort=order, title=None),
            x=alt.X("obligations:Q", stack=True, title="Flemish obligations that go beyond the EU"),
            color=alt.Color(
                "verdict:N",
                scale=alt.Scale(domain=BEYOND, range=[BLUE, ORANGE]),
                legend=alt.Legend(title=None, orient="top"),
            ),
            order=alt.Order("verdict:N"),
            tooltip=[
                alt.Tooltip("domain:N", title="Domain"),
                alt.Tooltip("verdict:N", title="Verdict"),
                alt.Tooltip("obligations:Q", title="Obligations", format=","),
            ],
        )
        .properties(height=60 * len(order) + 40)
    )
    st.altair_chart(chart, width="stretch")


def directive_label(row: pd.Series) -> str:
    """How a directive is shown in the list: CELEX number, short title and number of flags."""
    title = row["directive_title"]
    if len(title) > 90:
        title = title[:87] + "..."
    return f"{row['celex_id']} · {title} ({row['flags']} go beyond)"


def show_drill_down(flags: pd.DataFrame, links: pd.DataFrame) -> None:
    """Directive -> Flemish law -> obligations."""
    st.subheader("From directive to Flemish law to obligation")
    # Count the flags per law, then per directive through the laws that implement it
    flags_per_law = flags.groupby("codex_id")["goes_beyond_eu"].sum().rename("flags")
    laws = links.join(flags_per_law, on="codex_id").fillna({"flags": 0})
    laws["flags"] = laws["flags"].astype(int)
    directives = (
        laws.groupby(["celex_id", "directive_title"], as_index=False)["flags"]
        .sum()
        .sort_values(["flags", "celex_id"], ascending=[False, True])
    )
    if directives.empty:
        st.info("No directives are linked to Flemish laws yet.")
        return

    labels = directives.apply(directive_label, axis=1).tolist()
    chosen = st.selectbox("Directive", range(len(labels)), format_func=lambda i: labels[i])
    celex_id = directives.iloc[chosen]["celex_id"]
    its_laws = laws[laws["celex_id"] == celex_id].sort_values("flags", ascending=False)
    st.dataframe(
        its_laws[["law_title", "law_type", "date_made", "flags", "law_url"]],
        column_config={
            "law_title": st.column_config.TextColumn("Flemish law", width="large"),
            "law_type": "Type",
            "date_made": st.column_config.DateColumn("Made on", format="YYYY-MM-DD"),
            "flags": st.column_config.NumberColumn(
                "Go beyond the EU", help="Obligations in the whole law, for all its directives"
            ),
            "law_url": st.column_config.LinkColumn("Codex", display_text="Open"),
        },
        hide_index=True,
    )

    law_box, only_box = st.columns([3, 1], vertical_alignment="bottom")
    law_titles = dict(zip(its_laws["codex_id"], its_laws["law_title"], strict=True))
    codex_id = law_box.selectbox(
        "Flemish law", list(law_titles), format_func=lambda law: law_titles[law][:120]
    )
    only_beyond = only_box.toggle("Only those that go beyond", value=True)
    obligations = flags[flags["codex_id"] == codex_id]
    if only_beyond:
        obligations = obligations[obligations["goes_beyond_eu"]]
    if obligations.empty:
        st.info("No obligations to show for this law.")
        return
    st.dataframe(
        obligations[
            ["verdict", "text", "reason", "flemish_rule", "eu_rule", "eu_text"]
            + ["article_no", "law_url"]
        ],  # fmt: skip
        column_config={
            "verdict": "Verdict",
            "text": st.column_config.TextColumn("Flemish obligation", width="large"),
            "reason": st.column_config.TextColumn("LLM: why", width="medium"),
            "flemish_rule": "Flemish rule",
            "eu_rule": "EU rule",
            "eu_text": st.column_config.TextColumn("Closest EU obligation", width="large"),
            "article_no": "Article",
            "law_url": st.column_config.LinkColumn("Codex", display_text="Open"),
        },
        hide_index=True,
    )


def show_flanders(database: Path) -> None:
    """The whole tab: filters, numbers, the chart per domain and the drill-down."""
    st.caption(
        "Each obligation in the Flemish laws that implement these directives, compared by the "
        'local LLM with the closest EU obligations. "Goes beyond" means stricter than the EU, or '
        "not in the directive at all. These are candidates where Flanders could cut, for a "
        "lawyer to check."
    )
    try:
        flags, links = load_flags(str(database)), load_links(str(database))
    except Exception:  # an old database without the Flemish tables
        st.info("No Flemish data yet. Run `python main.py` to link and compare the Flemish laws.")
        return

    domain_box, verdict_box, amendment_box = st.columns([2, 2, 1], vertical_alignment="bottom")
    domains = domain_box.multiselect(
        "Domain", sorted(flags["domain"].unique()), key="flemish_domain"
    )
    verdicts = verdict_box.multiselect(
        "Verdict", list(VERDICT_NAMES.values()) + [NOT_COMPARED], key="flemish_verdict"
    )
    with_amendments = amendment_box.toggle(
        "Include amending laws",
        value=True,
        help="Sentences in articles that change another law. They can repeat the duty itself.",
    )
    if domains:
        flags = flags[flags["domain"].isin(domains)]
        links = links[links["domain"].isin(domains)]
    if verdicts:
        flags = flags[flags["verdict"].isin(verdicts)]
    if not with_amendments:
        flags = flags[~flags["is_amendment"]]

    show_numbers(flags)
    show_domain_chart(flags)
    show_drill_down(flags, links)
