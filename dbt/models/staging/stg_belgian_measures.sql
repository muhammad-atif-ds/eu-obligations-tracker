-- One row per Belgian measure and directive, from EUR-Lex. codex_id is filled when the
-- measure was found in Codex Vlaanderen.
SELECT
    measure_id,
    celex_id,
    title,
    act_type,
    CAST(date_document AS DATE) AS date_document,
    codex_id,
    found_by,
    word_overlap
FROM {{ source('raw', 'belgian_measures') }}
