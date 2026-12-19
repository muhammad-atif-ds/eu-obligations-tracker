-- One row per Flemish obligation, with the LLM's verdict: does Flanders ask more than the EU?
-- goes_beyond_eu marks the gold-plating candidates (verdict "stricter" or "extra"). They are
-- candidates for a person to review, not legal conclusions.
WITH law_directive AS (
    -- A law can implement several directives: the first one stands for the law
    -- when no EU sentence was matched
    SELECT codex_id, min(celex_id) AS celex_id
    FROM {{ ref('stg_belgian_measures') }}
    WHERE codex_id IS NOT NULL
    GROUP BY codex_id
),

best_match AS (
    SELECT flemish_obligation_id, sentence_id, similarity
    FROM {{ source('raw', 'goldplating_matches') }}
    WHERE rank = 1
)

SELECT
    obligations.flemish_obligation_id,
    obligations.codex_id,
    laws.title AS law_title,
    laws.law_type,
    laws.url AS law_url,
    obligations.article_no,
    obligations.text,
    obligations.is_amendment,
    obligations.obligation_type,
    answers.verdict,
    coalesce(answers.goes_beyond_eu, false) AS goes_beyond_eu,
    answers.addressee,
    answers.flemish_rule,
    answers.eu_rule,
    answers.reason,
    answers.eu_match_sentence_id,
    eu.text AS eu_text,
    best_match.similarity AS closest_similarity,
    acts.celex_id,
    acts.title AS directive_title,
    acts.domain,
    answers.model AS llm_model
FROM {{ ref('stg_flemish_obligations') }} AS obligations
JOIN {{ ref('stg_flemish_laws') }} AS laws USING (codex_id)
LEFT JOIN {{ ref('stg_goldplating_answers') }} AS answers
    ON answers.flemish_obligation_id = obligations.flemish_obligation_id
    AND answers.text = obligations.text  -- only an answer about the current text counts
LEFT JOIN best_match ON best_match.flemish_obligation_id = obligations.flemish_obligation_id
LEFT JOIN {{ ref('stg_sentences') }} AS eu ON eu.sentence_id = answers.eu_match_sentence_id
LEFT JOIN law_directive ON law_directive.codex_id = obligations.codex_id
LEFT JOIN {{ ref('stg_acts') }} AS acts
    ON acts.celex_id = coalesce(eu.celex_id, law_directive.celex_id)
