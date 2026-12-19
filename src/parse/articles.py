"""Turn the raw HTML of a directive into a list of paragraphs, each linked to its article.

Only the articles are kept, because that is where the obligations are. The introduction
("recitals") is not binding, and the annexes are mostly technical tables.
"""

import re
import warnings
from dataclasses import dataclass

from bs4 import BeautifulSoup, XMLParsedAsHTMLWarning

# The newer texts are XHTML, which is both XML and HTML. Reading them as HTML works for all acts.
warnings.filterwarnings("ignore", category=XMLParsedAsHTMLWarning)

QUOTE_OPEN = "‘“'\""
QUOTE_CLOSE = "’”'\""

# "Article 5", or "Article 5 Scope" in some older texts
ARTICLE_HEADING = re.compile(r"^Article (\d+)(?: [A-Z][^.:;]{0,60})?$")
# The start of a list item: (a), (12), (iv), or a dash
LIST_MARKER = re.compile(rf"^[{QUOTE_OPEN}]?(?:\([0-9a-z]{{1,5}}\)|[—–-])(?=\s|$)")
# The start of a numbered paragraph: "1. " or "2a. "
PARAGRAPH_NUMBER = re.compile(rf"^[{QUOTE_OPEN}]?(\d+[a-z]?)\.\s+")
# A line that announces changes to another law, such as "Article 3 is replaced by the following:"
AMENDMENT = re.compile(
    r"\b(?:amended|replaced|inserted|added|deleted|substituted)\b.*:$"
    r"|\bfollowing (?:\w+ )?(?:articles?|paragraphs?|points?|subparagraphs?|annex(?:es)?)\b.*:$",
    re.IGNORECASE,
)


@dataclass
class Paragraph:
    """One paragraph of an article, including the list items that belong to it."""

    article_no: str
    paragraph_no: str | None
    text: str
    is_amendment: bool  # True for new text that this act puts into another law


def read_blocks(raw: bytes) -> list[str]:
    """Return the text of every <p> in the page, without footnotes and data tables."""
    soup = BeautifulSoup(raw, "lxml")
    for marker in soup.select(".oj-note-tag, .note-tag"):
        (marker.find_parent("a") or marker).decompose()  # footnote numbers inside the text

    blocks = []
    for p in soup.find_all("p"):
        css = " ".join(p.get("class", []))
        if "note" in css or "tbl" in css:
            continue
        text = " ".join(p.get_text().split())  # also replaces non-breaking spaces
        if text:
            blocks.append(text)
    return blocks


def keep_articles_only(blocks: list[str]) -> list[str]:
    """Keep what is between "HAS ADOPTED THIS DIRECTIVE" and the signature ("Done at ...")."""
    start = next((i for i, b in enumerate(blocks) if re.search(r"HA(S|VE) ADOPTED", b)), None)
    if start is None:
        raise ValueError("Start of the articles not found")
    # Usually "Done at" starts its own paragraph. In some older texts it follows the last
    # sentence in the same paragraph, so the text before it is kept.
    end = next((i for i, b in enumerate(blocks) if i > start and "Done at " in b), None)
    if end is None:
        raise ValueError("End of the articles not found")
    last_words = blocks[end].split("Done at ")[0].strip()
    return blocks[start + 1 : end] + ([last_words] if last_words else [])


def join_list_markers(blocks: list[str]) -> list[str]:
    """Join a marker that stands alone, such as "(a)", with the text that follows it."""
    joined: list[str] = []
    waiting = ""
    for block in blocks:
        match = LIST_MARKER.match(block)
        if match and match.end() == len(block):
            waiting = f"{waiting} {block}".strip()
        elif ARTICLE_HEADING.match(block):
            joined.append(block)  # the marker belonged to a data table that we skipped
            waiting = ""
        else:
            joined.append(f"{waiting} {block}".strip())
            waiting = ""
    return joined


def is_title(block: str) -> bool:
    """True for short lines without end punctuation, such as "Definitions" or "CHAPTER II"."""
    return (
        len(block) < 150
        and block[-1] not in ".:;," + QUOTE_CLOSE
        and not LIST_MARKER.match(block)
        and not PARAGRAPH_NUMBER.match(block)
        and block not in {"and", "or"}
    )


def parse_articles(raw: bytes) -> list[Paragraph]:
    """Split one directive into paragraphs."""
    paragraphs: list[Paragraph] = []
    article = 0
    in_list = False  # the current paragraph has a list that is still running
    in_quote = False  # we are inside new text for another law
    after_amendment = False  # the previous line announced such new text

    for block in join_list_markers(keep_articles_only(read_blocks(raw))):
        # Articles are numbered 1, 2, 3, ... A heading with another number is quoted text.
        heading = ARTICLE_HEADING.match(block)
        if heading and int(heading.group(1)) == article + 1:
            article += 1
            in_list = in_quote = after_amendment = False
            continue

        marker = LIST_MARKER.match(block)
        text = block[marker.end() :].strip() if marker else block
        starts_quote = block[0] in QUOTE_OPEN or text[:1] in tuple(QUOTE_OPEN)
        if after_amendment and starts_quote:
            in_quote = True
            in_list = False
        ends_quote = in_quote and re.search(rf"[{QUOTE_CLOSE}][;.,]?(?: and)?$", block)

        is_heading = heading or re.match(rf"^[{QUOTE_OPEN}]?Article \d+[a-z]*$", block)
        if article and not is_heading and not is_title(block):
            announces_amendment = AMENDMENT.search(block) is not None
            if in_list and (marker or block in {"and", "or"}) and not announces_amendment:
                paragraphs[-1].text += f" {block}"
            else:
                number = PARAGRAPH_NUMBER.match(block)
                paragraphs.append(
                    Paragraph(
                        article_no=str(article),
                        paragraph_no=number.group(1) if number else None,
                        text=block[number.end() :] if number else block,
                        is_amendment=in_quote,
                    )
                )
                in_list = block.endswith(":") and not announces_amendment
            after_amendment = announces_amendment

        if ends_quote:
            in_quote = in_list = False

    if not paragraphs:
        raise ValueError("No articles found")
    return paragraphs
