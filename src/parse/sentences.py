"""Split paragraphs into sentences."""

import re

# A sentence ends with . ! or ? followed by a space and a capital letter, bracket or quote...
SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[A-Z(‘“\"'])")
# ...but not after these abbreviations, which are common in EU law
ABBREVIATION = re.compile(r"(?:\b(?:No|Nos|Art|Arts|e\.g|i\.e|cf|p|pp|vol|etc)|\b[A-Z])\.$")


def split_sentences(text: str) -> list[str]:
    """Split a text into sentences, without breaking on abbreviations such as "No. 5"."""
    sentences: list[str] = []
    for part in SENTENCE_END.split(text.strip()):
        if sentences and ABBREVIATION.search(sentences[-1]):
            sentences[-1] += f" {part}"
        else:
            sentences.append(part)
    return [sentence for sentence in sentences if re.search(r"[A-Za-z]{2}", sentence)]
