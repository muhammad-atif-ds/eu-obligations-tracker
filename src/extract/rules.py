"""Rules that find obligations in legal sentences, and say who must act, what kind and by when.

The idea: EU law writes duties with "shall" or "must". We look at the first one in the sentence:
- the words before it tell us who must act
- the words after it tell us what must be done, or that it is not really a duty
"""

import re

# "shall", "must", or a limit such as "may be hunted only in ..."
DUTY = re.compile(r"\b(?:shall|must)\b|\bmay (?:\w+ ){0,4}?only\b|\bmay only\b", re.IGNORECASE)

# Definitions: "'waste' means ...", "For the purposes of this Directive, ... definitions apply"
DEFINITION = re.compile(
    r"^(?:\(\w+\)\s*)?[‘“\"'`][^’”\"'`]+[’”\"'`],? (?:\([^)]*\) )?(?:means|shall mean)\b"
    r"|\bfollowing definitions\b|\bshall mean\b",
    re.IGNORECASE,
)

# What can follow "shall" without creating a duty for anyone
NOT_A_DUTY = re.compile(
    r"^(?:(?:also|only|not(?! be (?:required|obliged))|hereby|therefore|thus|then|accordingly"
    r"|no longer|in any case) )*"
    r"(?:apply|enter into force|affect|prejudice|remain|cease|expire|count|constitute"
    r"|have the right|take effect|prevent|preclude|not be (?:required|obliged)"
    r"|be (?:(?:hereby|also|no longer|thereby) )*"
    r"(?:replaced|inserted|added|deleted|amended|substituted|repealed"  # edits to a law
    r"|applicable|affected|without prejudice|valid|entitled|empowered|conferred|assisted|deemed"
    r"|considered|regarded|understood|construed|doubled|extended|exempt(?:ed)?|tacitly"
    r"|an? |the ))\b",
    re.IGNORECASE,
)

# Who must act. These names are looked up in the words before "shall".
ADDRESSEES = {
    "member_state": r"Member States?|(?:competent|national|public|local) authorit(?:y|ies)",
    "eu_institution": r"Commission|Council|European Parliament|Agency|ECHA|EEA|EMSA",
    "business": r"(?:economic |aircraft )?operators?|producers?|manufacturers?|compan(?:y|ies)"
    r"|undertakings?|importers?|distributors?|suppliers?|enterprises?|owners?|employers?",
    "citizen": r"citizens?|consumers?|natural persons?|applicants?",
}
ANY_ADDRESSEE = re.compile(
    r"\b(?:" + "|".join(f"(?P<{name}>{words})" for name, words in ADDRESSEES.items()) + r")\b",
    re.IGNORECASE,
)

# The words before "shall" end with someone who can act
SOMEONE = re.compile(r"\b(?:they|Member States?|Commission|operators?|authorit(?:y|ies))$", re.I)

PASSIVE = re.compile(
    r"^(?:\w+ ){0,3}?be (?:\w+ ){0,2}?\w+(?:ed|en|de|wn|pt|ld|nt|id)\b", re.IGNORECASE
)

# The kind of duty. The first match wins, so the order matters.
TYPES = {
    "prohibition": r"^not\b|^(?:\w+ )?be prohibited|\bprohibit\b|\bonly$",
    "reporting": r"\b(?:submit|send|sent|report to|notify|inform|communicate|transmit"
    r"|forward(?:ed)?|publish"
    r"|submitted|notified|informed|communicated|transmitted|published)\b"
    r"|\b(?:made|make|making) (?:\w+ ){0,4}?available\b"
    r"|\bprovided? (?:\S+ ){0,8}?(?:information|reports?|justification|data)\b",
    "record_keeping": r"\b(?:keep|maintain|retain|establish)\b.{0,40}"
    r"\b(?:records?|registers?|registry|inventor(?:y|ies)|documentation)\b",
    "permit": r"\b(?:permits?|licen[cs]es?|authorisations?)\b",
}

MONTH = "(?:January|February|March|April|May|June|July|August|September|October|November|December)"
DATE = rf"\d{{1,2}} {MONTH} \d{{4}}"
PERIOD = r"(?:\w+ )?(?:calendar |working )?(?:hours?|days?|weeks?|months?|years?)"
DEADLINE = re.compile(
    rf"\b(?:by|before|until|not later than|no later than|at the latest by) {DATE}"
    rf"|\b(?:within|not later than|no later than) (?:a period of )?{PERIOD}"
    rf"|\b(?:at least )?(?:once )?every {PERIOD}"
    r"|\b(?:annually|each year|once a year|without delay|immediately)\b",
    re.IGNORECASE,
)


def find_duty(text: str) -> re.Match | None:
    """Return the first "shall", "must" or "may only", or None if the sentence has no duty."""
    duty = DUTY.search(text)
    if duty is None or DEFINITION.search(text):
        return None
    before, after = text[: duty.start()].strip(), text[duty.end() :].strip()
    # "Article 5 shall apply" is not a duty, but "They shall apply those provisions" is
    someone_applies = SOMEONE.search(before) and after.startswith("apply ")
    if NOT_A_DUTY.match(after) and not someone_applies:
        return None
    return duty


def find_addressee(text: str, duty: re.Match) -> str:
    """Return who must act, or "other" when the sentence does not say it."""
    before, after = text[: duty.start()], text[duty.end() :].strip()
    if PASSIVE.match(after):
        # "shall be assessed by the competent authority": the actor comes after "by"
        match = re.search(r"^.{0,50}?\bby (?:an? |the )?(.{0,40})", after)
        actor = ANY_ADDRESSEE.match(match.group(1)) if match else None
        return actor.lastgroup if actor else "other"

    # The name closest to "shall" is the subject: "Where a company fails, Member States shall"
    subject = before.split(",")[-1] if ANY_ADDRESSEE.search(before.split(",")[-1]) else before
    if re.search(r"\b(?:it|they|this|these|those)\s*$", before, re.IGNORECASE):
        return "other"
    actors = list(ANY_ADDRESSEE.finditer(subject))
    return actors[-1].lastgroup if actors else "other"


def find_type(text: str, duty: re.Match) -> str:
    """Return the kind of duty. Only the main action counts, so long lists are cut off."""
    if duty.group().lower().startswith("may"):
        return "prohibition"
    action = text[duty.end() :].strip()[:150]
    subject = text[: duty.start()].strip()[-40:]
    if re.search(r"\breports?$", subject, re.IGNORECASE):  # "The report shall include ..."
        return "reporting"
    if re.search(r"\b(?:records?|registers?)$", subject, re.IGNORECASE):
        return "record_keeping"
    for name, pattern in TYPES.items():
        if re.search(pattern, action, re.IGNORECASE):
            return name
    return "other"


def extract_obligation(text: str) -> dict | None:
    """Return the details of the obligation in this sentence, or None if there is none."""
    duty = find_duty(text)
    if duty is None:
        return None
    addressee = find_addressee(text, duty)
    deadline = DEADLINE.search(text)
    return {
        "addressee": addressee,
        "obligation_type": find_type(text, duty),
        "deadline_text": deadline.group() if deadline else None,
        "method": "rule",
        # We trust a sentence more when it says who must act
        "confidence": "medium" if addressee == "other" else "high",
    }
