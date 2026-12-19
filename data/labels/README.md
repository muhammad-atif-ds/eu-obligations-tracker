# Labelled sentences

`labelled_sentences.csv` has 300 sentences, drawn at random from all parsed sentences. They measure
how well the extraction rules work.

- `dev` (200): used while writing the rules
- `test` (100): drawn after the rules were finished, and only used for the final score

**The labels were made by Claude, not by a person.** Claude also wrote the rules, so the scores are
probably too high. Until a person has checked the labels, they show how well the rules agree with
Claude's reading of the law. After checking a row, correct it if needed and set `reviewed_by_human` to `True`.

To check only the sentences that matter, run `streamlit run dashboard/review.py`. It shows the test
sentences where the rules, the LLM and the label do not all agree (11 of 100), and saves each answer
here, marked as checked by a person. Then recalculate the scores with
`python -m src.extract.compare test`.

## What counts as an obligation?

A sentence that requires someone to do something, or not to do something.

| Counts | Does not count |
|---|---|
| Duties: "Member States shall report..." | Permissions: "Member States may..." |
| Passive duties: "Waste shall be treated..." | Definitions: "'waste' means..." |
| Limits: "may be hunted only in..." | Edits to a law: "Article 3 shall be replaced by..." |
| Duties of the Commission and other EU bodies | Scope and start dates: "This Directive shall apply..." |

`addressee` is who must act **according to the sentence itself**. It is `other` when the sentence
does not name anyone, for example "It shall be made public".
