"""Rules that find obligations in Flemish (Dutch) legal sentences.

The same idea as the English rules: a duty is written with a few fixed words, such as "moet",
"is verplicht" or "is verboden". The words around them tell who must act and what kind of duty
it is. These rules are simpler: the LLM checks every candidate in the next step anyway.
"""

import re

DUTY = re.compile(
    r"\b(?:moet|moeten|dient|dienen)\b"
    r"|\b(?:is|zijn|wordt|worden)\s+(?:\w+\s+){0,2}?(?:verplicht|gehouden|verboden)\b"
    r"|\bverplicht\s+(?:om|tot|te)\b|\bverboden\b"
    r"|\b(?:mag|mogen)\s+(?:\w+\s+){0,4}?(?:niet|geen|alleen|enkel|slechts)\b"
    r"|\bis\s+(?:\w+\s+){0,2}?onderworpen\s+aan\b",
    re.IGNORECASE,
)

# Definitions and texts that only change another law are not duties themselves
NOT_A_DUTY = re.compile(
    r"\bwordt\s+(?:\w+\s+){0,3}?verstaan\b|\bin de zin van dit\b.*\bverstaan\b"
    r"|^(?:in|aan)\s+artikel\b.*\b(?:wordt|worden)\s+(?:\S+\s+){0,6}?"
    r"(?:vervangen|ingevoegd|toegevoegd|opgeheven)\b",
    re.IGNORECASE,
)

ADDRESSEES = {
    "government": r"Vlaamse Regering|minister|OVAM|VMM|afdeling|agentschap|departement"
    r"|gemeente|provincie|overheid|toezichthouder|administratie|college van burgemeester"
    r"|deputatie|bevoegde (?:dienst|instantie|autoriteit)|Vlaams Energie",
    "business": r"exploitant|onderneming|ondernemer|producent|fabrikant|bedrijf|handelaar"
    r"|leverancier|netbeheerder|vergunninghouder|importeur|werkgever|verkoper"
    r"|inrichting|aannemer|erkende|installateur|transporteur|vervoerder",
    "citizen": r"burger|eigenaar|bewoner|consument|natuurlijke persoon|aanvrager|landbouwer"
    r"|jager|gebruiker|bestuurder",
}
# No \b at the start: Dutch glues words together, as in "distributienetbeheerder"
ANY_ADDRESSEE = re.compile(
    r"(?:" + "|".join(f"(?P<{name}>{words})" for name, words in ADDRESSEES.items()) + r")",
    re.IGNORECASE,
)

# The kind of duty. The first match wins, so the order matters.
TYPES = {
    "prohibition": r"\bverboden\b|\b(?:mag|mogen)\s+(?:\w+\s+){0,4}?(?:niet|geen)\b",
    "reporting": r"\b(?:meld|melden|melding|rapporte\w*|verslag|bezorg\w*|bezorgen|mee te delen"
    r"|meedelen|kennisgeving|in kennis|informeren|bekendmaken|bekend te maken|aangifte)\b",
    "record_keeping": r"\b(?:register|registreren|bijhouden|bij te houden|bewaren|te bewaren"
    r"|logboek|boekhouding)\b",
    "permit": r"\b(?:vergunning\w*|erkenning\w*|toelating\w*|machtiging\w*|certificaat|attest)\b",
}

DEADLINE = re.compile(
    r"\bbinnen(?: een termijn van)? \w+ "
    r"(?:werk)?(?:dagen|dag|weken|week|maanden|maand|jaar|jaren)\b"
    r"|\buiterlijk (?:op )?\d{1,2} \w+ \d{4}\b|\b(?:jaarlijks|onmiddellijk|onverwijld)\b"
    r"|\bvoor \d{1,2} \w+ (?:van elk jaar|\d{4})\b",
    re.IGNORECASE,
)


def extract_obligation(text: str) -> dict | None:
    """Return who must act, the kind of duty and the deadline, or None if it is no duty."""
    duty = DUTY.search(text)
    if duty is None or NOT_A_DUTY.search(text):
        return None

    # Who must act: the last name before the duty word, else the first one after it
    before = list(ANY_ADDRESSEE.finditer(text[: duty.start()]))
    found = before[-1] if before else ANY_ADDRESSEE.search(text, duty.end())
    addressee = found.lastgroup if found else "other"

    obligation_type = "other"
    for name, pattern in TYPES.items():
        if re.search(pattern, text, re.IGNORECASE):
            obligation_type = name
            break

    deadline = DEADLINE.search(text)
    return {
        "addressee": addressee,
        "obligation_type": obligation_type,
        "deadline_text": deadline.group(0) if deadline else None,
    }
