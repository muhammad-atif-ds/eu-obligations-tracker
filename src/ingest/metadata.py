"""Fetch the list of directives from the EU SPARQL endpoint and save it as Parquet."""

import logging
from datetime import date
from pathlib import Path

import pandas as pd

from src.utils import http

logger = logging.getLogger(__name__)


def build_query(subject_matter: str, domains: dict) -> str:
    """Build the SPARQL query for one policy area (a EUR-Lex subject matter code, such as ENV)."""
    in_force = ""
    if domains["in_force_only"]:
        in_force = """
        ?work cdm:resource_legal_in-force ?in_force .
        FILTER(STR(?in_force) IN ("1", "true"))"""

    # The REGEX keeps plain CELEX IDs and drops corrections such as 32008L0098R(01)
    return f"""
    PREFIX cdm:  <http://publications.europa.eu/ontology/cdm#>
    PREFIX sm:   <http://publications.europa.eu/resource/authority/subject-matter/>
    PREFIX rt:   <http://publications.europa.eu/resource/authority/resource-type/>
    PREFIX lang: <http://publications.europa.eu/resource/authority/language/>

    SELECT DISTINCT ?celex_id ?title ?date_adopted WHERE {{
        ?work cdm:resource_legal_id_celex ?celex_id ;
              cdm:work_has_resource-type rt:{domains["resource_type"]} ;
              cdm:resource_legal_is_about_subject-matter sm:{subject_matter} ;
              cdm:work_date_document ?date_adopted .
        ?expression cdm:expression_belongs_to_work ?work ;
                    cdm:expression_uses_language lang:ENG ;
                    cdm:expression_title ?title .
        FILTER(REGEX(STR(?celex_id), "^3[0-9]{{4}}L[0-9]{{4}}$")){in_force}
    }}
    """


def fetch_area(name: str, subject_matter: str, settings: dict) -> pd.DataFrame:
    """Ask the endpoint for all directives in one policy area. Returns one row per directive."""
    response = http.get(
        settings["sources"]["sparql_endpoint"],
        settings["fetching"],
        headers={"Accept": "application/sparql-results+json"},
        params={"query": build_query(subject_matter, settings["domains"])},
    )
    if response.status_code != 200:
        raise ValueError(f"SPARQL endpoint answered with status {response.status_code}")

    rows = response.json()["results"]["bindings"]
    if not rows:
        raise ValueError(f"The query returned no directives for {name} ({subject_matter})")

    directives = pd.DataFrame([{key: cell["value"] for key, cell in row.items()} for row in rows])
    if directives["celex_id"].duplicated().any():
        raise ValueError(f"The query for {name} returned the same directive more than once")
    directives["domain"] = name
    logger.info("%s: %s directives", name, len(directives))
    return directives


def fetch_directives(settings: dict) -> pd.DataFrame:
    """Fetch the directives of every policy area. Returns one row per directive."""
    areas = settings["domains"]["areas"]
    directives = pd.concat(
        [fetch_area(name, code, settings) for name, code in areas.items()], ignore_index=True
    )
    # A directive in two areas is kept once, for the first area in settings.yaml
    in_two_areas = directives["celex_id"].duplicated()
    if in_two_areas.any():
        logger.info("%s directives are in more than one area, counted once", in_two_areas.sum())
    directives = directives[~in_two_areas].copy()

    act_page = settings["sources"]["act_page"]
    directives["date_adopted"] = pd.to_datetime(directives["date_adopted"]).dt.date
    directives["act_type"] = settings["domains"]["resource_type"]
    directives["url"] = [act_page.format(celex_id=celex_id) for celex_id in directives["celex_id"]]
    directives["ingested_at"] = pd.Timestamp.now("UTC")
    return directives.sort_values("celex_id", ignore_index=True)


def save_directives(directives: pd.DataFrame, bronze: Path, day: date) -> Path:
    """Save the list as one Parquet file per day. Running again on the same day replaces it."""
    folder = bronze / "metadata"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"directives_{day.isoformat()}.parquet"

    # Write to a temporary name first, so a crash never leaves a half-written file
    temporary = path.with_suffix(".tmp")
    directives.to_parquet(temporary, index=False)
    temporary.replace(path)

    logger.info("Saved %s directives to %s", len(directives), path.name)
    return path
