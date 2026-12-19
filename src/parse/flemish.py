"""Split a Flemish law, as saved from Codex Vlaanderen, into sentences."""

import html
import json
import re
from pathlib import Path

# Sentence ends: . or ; or : followed by a space and a capital, a number or "§"
SENTENCE_END = re.compile(r"(?<=[.;:])\s+(?=[A-Z0-9§À-Ý(])")
# ...but not after these abbreviations, which are common in Flemish law
ABBREVIATION = re.compile(
    r"\b(?:art|artt|nr|nrs|bv|bijv|o\.a|enz|resp|vgl|blz|par|al|lid|[a-z])\.$", re.I
)
# Words that show that an article only changes another law
AMENDING = re.compile(
    r"\b(?:wordt|worden)\s+(?:\S+\s+){0,6}?(?:vervangen|ingevoegd|toegevoegd|opgeheven|aangevuld)",
    re.I,
)


def clean_text(raw_html: str) -> list[str]:
    """Turn the HTML of one article into plain lines of text."""
    text = re.sub(r"<br\s*/?>|</p>|</li>|</tr>", "\n", raw_html or "", flags=re.I)
    text = html.unescape(re.sub(r"<[^>]+>", " ", text))
    lines = (re.sub(r"\s+", " ", line).strip() for line in text.split("\n"))
    return [line for line in lines if line]


def split_sentences(line: str) -> list[str]:
    """Split one line into sentences, without breaking on abbreviations such as "art. 5"."""
    sentences: list[str] = []
    for part in SENTENCE_END.split(line):
        if sentences and ABBREVIATION.search(sentences[-1]):
            sentences[-1] += f" {part}"
        else:
            sentences.append(part)
    # Keep real sentences: at least three words of letters
    return [s for s in sentences if len(re.findall(r"[A-Za-zÀ-ÿ]{2,}", s)) >= 3]


def current_articles(path: Path) -> list[dict]:
    """The articles of a law as they are today: no repealed versions, no annexes."""
    law = json.loads(path.read_text(encoding="utf-8"))
    articles = []
    for item in law["Inhoud"]["ArtikelVersies"] or []:
        version = item["ArtikelVersie"] or {}
        kind = (version.get("ArtikelType") or "").upper()
        if version.get("EindDatum") is not None or not kind.startswith("ART"):
            continue
        articles.append({"article_no": version.get("ArtikelNummer"), "html": version.get("Tekst")})
    return articles


def sentences_of_law(codex_id: int, path: Path) -> list[dict]:
    """All sentences of one law, ready for raw.flemish_sentences."""
    rows = []
    for article in current_articles(path):
        lines = clean_text(article["html"])
        is_amendment = bool(lines) and bool(AMENDING.search(lines[0]))
        for line in lines:
            for text in split_sentences(line):
                rows.append(
                    {
                        "flemish_sentence_id": f"{codex_id}-{len(rows) + 1:05d}",
                        "codex_id": codex_id,
                        "article_no": article["article_no"],
                        "text": text,
                        "is_amendment": is_amendment,
                    }
                )
    return rows
