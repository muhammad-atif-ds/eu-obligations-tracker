-- The LLM's comparison of each Flemish obligation with the closest EU obligations
SELECT
    flemish_obligation_id,
    text,
    verdict,
    verdict IN ('stricter', 'extra') AS goes_beyond_eu,
    creates_duty,
    addressee,
    eu_match_sentence_id,
    flemish_rule,
    eu_rule,
    comparison,
    reason,
    model,
    prompt_version
FROM {{ source('raw', 'goldplating_answers') }}
