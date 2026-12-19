"""Fetch the Belgian laws that put our directives into national law (EUR-Lex), as Parquet.

EUR-Lex calls them "national implementing measures". Belgium sends them in for each directive,
from all its governments: federal, Flemish, Walloon and Brussels.
"""

import logging
from datetime import date
from pathlib import Path

import pandas as pd

from src.utils import http

logger = logging.getLogger(__name__)

# Directives per query: a few dozen IDs keep the query short enough for the endpoint
CHUNK = 60


def build_query(celex_ids: list[str]) -> str:
    """Build the SPARQL query for the Belgian measures of these directives."""
    ids = " ".join(f'"{celex_id}"^^xsd:string' for celex_id in celex_ids)
    return f"""
    PREFIX cdm:     <http://publications.europa.eu/ontology/cdm#>
    PREFIX country: <http://publications.europa.eu/resource/authority/country/>
    PREFIX xsd:     <http://www.w3.org/2001/XMLSchema#>

    SELECT ?celex_id ?measure_id ?title ?act_type ?date_document
           ?reference_local ?reference_country ?reference_journal WHERE {{
        VALUES ?celex_id {{ {ids} }}
        ?directive cdm:resource_legal_id_celex ?celex_id .
        # Older measures use the first link, newer ones the second
        ?measure cdm:measure_national_implementing_implements_directive
                 | cdm:measure_national_implementing_implements_resource_legal ?directive .
        ?measure cdm:measure_national_implementing_implemented_by_country country:BEL ;
                 cdm:resource_legal_id_celex ?measure_id .
        OPTIONAL {{ ?measure cdm:work_title ?title }}
        OPTIONAL {{ ?measure cdm:measure_national_implementing_type_act ?act_type }}
        OPTIONAL {{ ?measure cdm:work_date_document ?date_document }}
        OPTIONAL {{ ?measure cdm:resource_legal_id_local ?reference_local }}
        OPTIONAL {{ ?measure cdm:measure_national_implementing_reference_member-state
                    ?reference_country }}
        OPTIONAL {{ ?measure cdm:measure_national_implementing_number_official_journal
                    ?reference_journal }}
    }}
    """


def fetch_measures(celex_ids: list[str], settings: dict) -> pd.DataFrame:
    """Ask the endpoint for the Belgian measures of these directives.

    Returns one row per measure and directive. One law can put several directives into
    national law, so the same measure_id can appear for more than one directive.
    """
    rows = []
    for start in range(0, len(celex_ids), CHUNK):
        response = http.get(
            settings["sources"]["sparql_endpoint"],
            settings["fetching"],
            headers={"Accept": "application/sparql-results+json"},
            params={"query": build_query(celex_ids[start : start + CHUNK])},
        )
        if response.status_code != 200:
            raise ValueError(f"SPARQL endpoint answered with status {response.status_code}")
        response.encoding = "utf-8"  # Dutch and French titles have accents
        for row in response.json()["results"]["bindings"]:
            rows.append({key: cell["value"] for key, cell in row.items()})

    columns = [
        "celex_id",
        "measure_id",
        "title",
        "act_type",
        "date_document",
        "reference_local",
        "reference_country",
        "reference_journal",
    ]
    measures = pd.DataFrame(rows, columns=columns)
    # An optional field with two values gives two rows: keep the first
    measures = measures.drop_duplicates(["celex_id", "measure_id"], ignore_index=True)
    measures["date_document"] = pd.to_datetime(measures["date_document"]).dt.date
    measures["ingested_at"] = pd.Timestamp.now("UTC")
    logger.info(
        "%s Belgian measures for %s of %s directives",
        measures["measure_id"].nunique(),
        measures["celex_id"].nunique(),
        len(celex_ids),
    )
    return measures.sort_values(["celex_id", "measure_id"], ignore_index=True)


def save_measures(measures: pd.DataFrame, bronze: Path, day: date) -> Path:
    """Save the measures as one Parquet file per day. Running again on the same day replaces it."""
    folder = bronze / "measures"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"belgian_measures_{day.isoformat()}.parquet"
    temporary = path.with_suffix(".tmp")
    measures.to_parquet(temporary, index=False)
    temporary.replace(path)
    logger.info("Saved %s rows to %s", len(measures), path.name)
    return path
