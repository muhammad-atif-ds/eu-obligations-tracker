"""Find Belgian measures in Codex Vlaanderen, the open database of Flemish law, and download them.

EUR-Lex gives each Belgian measure a title, a date and a reference, but no link to Codex.
So we look each one up in two ways:
1. by NUMAC, the number the Belgian Official Journal gives each law, when the reference has one
2. by the date in the title: Codex lists all laws of a day, and we keep the one whose title
   shares the most words with the EUR-Lex title, if that is enough words
"""

import json
import logging
import re
from datetime import date
from pathlib import Path

from src.utils import http

logger = logging.getLogger(__name__)

MONTHS = {
    "januari": 1, "februari": 2, "feberuari": 2, "maart": 3, "april": 4, "mei": 5, "juni": 6,
    "juli": 7, "augustus": 8, "september": 9, "oktober": 10, "november": 11, "december": 12,
}  # fmt: skip
DUTCH_DATE = re.compile(r"\b(\d{1,2})\s+(" + "|".join(MONTHS) + r")\s+((?:19|20)\d\d)\b", re.I)
# A Dutch law title names its kind: "Besluit van de Vlaamse Regering", "Decreet", "Wet", ...
LAW_KIND = re.compile(r"\b(besluit|decreet|wet|ordonnantie|samenwerkingsakkoord)\b", re.I)
# Words that may stand between the kind and its own date: "Besluit van de Vlaamse Regering van"
OWN_DATE_WORDS = {"van", "de", "vlaamse", "regering", "executieve"}
# A reference such as "2015/36022" or "2004/35537": a year and a number
REFERENCE = re.compile(r"\b((?:19|20)\d\d)\s*[/-]\s*(\d{4,6})\b")


def is_dutch(title: str | None) -> bool:
    """True if the title looks like a Dutch law title. Codex only has laws in Dutch."""
    return bool(title and LAW_KIND.search(title))


def numac_candidates(references: list[str | None]) -> list[int]:
    """Turn references such as "2015/36022" into NUMACs such as 2015036022."""
    numacs = []
    for reference in references:
        if not isinstance(reference, str):  # an empty cell (None or NaN)
            continue
        for year, number in REFERENCE.findall(reference):
            numac = int(year) * 1_000_000 + int(number)
            if numac not in numacs:
                numacs.append(numac)
    return numacs


def law_date(title: str) -> date | None:
    """The date the law was made, from a title such as "VLAAMSE OVERHEID - 21 MEI 2010. - Besluit".

    A date after the kind of law only counts in "Besluit van de Vlaamse Regering van <date>".
    In "Decreet tot wijziging van het decreet van 18 juli 2003" the date belongs to the older
    law that is changed, not to this one.
    """
    found = DUTCH_DATE.search(title)
    kind = LAW_KIND.search(title)
    if found is None:
        return None
    if kind is not None and kind.start() < found.start():
        between = words(title[kind.end() : found.start()])
        if not set(between) <= OWN_DATE_WORDS:
            return None
    day, month, year = found.groups()
    try:
        return date(int(year), MONTHS[month.lower()], int(day))
    except ValueError:  # a typo such as "31 april"
        return None


def words(text: str) -> list[str]:
    """Lower-case words, without punctuation."""
    return re.findall(r"[a-zà-ÿ0-9]+", text.lower())


def word_overlap(codex_title: str, eurlex_title: str) -> float:
    """Share of the first 25 words of the Codex title that also appear in the EUR-Lex title.

    Codex titles start after the kind of law ("tot wijziging van ..."). Text in brackets is left
    out: a short name in round brackets, or square brackets around words added by later laws.
    EUR-Lex has the title as first published, without either.
    """
    codex_words = words(re.sub(r"\(.*?\)|\[.*?\]", " ", codex_title or ""))[:25]
    if not codex_words:
        return 0.0
    eurlex_words = set(words(eurlex_title))
    return sum(word in eurlex_words for word in codex_words) / len(codex_words)


class Codex:
    """Asks the Codex API, politely, and remembers the day lists it already has."""

    def __init__(self, settings: dict):
        self.api = settings["codex"]["api"]
        self.fetching = settings["fetching"]
        self.min_overlap = settings["codex"]["min_word_overlap"]
        self.days: dict[date, list[dict]] = {}

    def get(self, path: str) -> dict | None:
        """GET one API path. None when Codex doesn't have it."""
        headers = {"Accept": "application/json"}
        response = http.get(f"{self.api}/{path}", self.fetching, headers=headers)
        if response.status_code == 404 or not response.text.strip().startswith(("{", "[")):
            return None
        if response.status_code != 200:
            raise ValueError(f"Codex answered with status {response.status_code} for {path}")
        return response.json()

    def laws_of_day(self, day: date) -> list[dict]:
        """All laws Codex has from one day, as a list of {"Id", "Opschrift", ...}."""
        if day not in self.days:
            answer = self.get(f"WetgevingDocument/Datum/{day.year}/{day.month}/{day.day}")
            self.days[day] = (answer or {}).get("ResultatenLijst", [])
        return self.days[day]

    def find(self, title: str, references: list[str | None]) -> dict | None:
        """Find one EUR-Lex measure in Codex. Returns codex_id, how it was found and the score."""
        for numac in numac_candidates(references):
            law = self.get(f"WetgevingDocument/numac/{numac}")
            # A wrong number can point to another law: the title must agree too
            if law and word_overlap(law["Opschrift"], title) >= self.min_overlap:
                score = word_overlap(law["Opschrift"], title)
                return {"codex_id": law["Id"], "found_by": "numac", "word_overlap": score}

        day = law_date(title)
        if day is None:
            return None
        laws = self.laws_of_day(day)
        scored = [(word_overlap(law["Opschrift"], title), law["Id"]) for law in laws]
        if not scored:
            return None
        best_score, best_id = max(scored)
        if best_score < self.min_overlap:
            return None
        return {"codex_id": best_id, "found_by": "date and title", "word_overlap": best_score}

    def download(self, codex_id: int, folder: Path, force: bool = False) -> Path:
        """Save the full law (details, chapters and article texts) as JSON. Kept as a cache."""
        path = folder / f"{codex_id}.json"
        if path.exists() and not force:
            return path
        law = self.get(f"v2/WetgevingDocument/{codex_id}/VolledigDocument")
        if law is None or "Document" not in law:
            raise ValueError(f"Codex has no full text for law {codex_id}")
        folder.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(".tmp")
        temporary.write_text(json.dumps(law, ensure_ascii=False), encoding="utf-8")
        temporary.replace(path)
        return path


def law_details(path: Path, page: str) -> dict:
    """The facts about one law that we keep in raw.flemish_laws, read from its saved JSON."""
    document = json.loads(path.read_text(encoding="utf-8"))["Document"]
    return {
        "codex_id": document["Id"],
        "title": document["Opschrift"],
        "law_type": document["WetgevingDocumentType"],
        "date_made": (document["Datum"] or "")[:10] or None,
        "date_published": (document["BSDatum"] or "")[:10] or None,
        "numac": document["Numac"],
        "is_federal": document["IsFederaal"],
        "in_force": document["EindDatum"] is None,
        "url": page.format(codex_id=document["Id"]),
    }
