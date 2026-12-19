-- One row per law found in Codex Vlaanderen. Codex also holds some federal laws: is_federal.
SELECT
    codex_id,
    title,
    law_type,
    CAST(date_made AS DATE) AS date_made,
    CAST(date_published AS DATE) AS date_published,
    numac,
    is_federal,
    in_force,
    url
FROM {{ source('raw', 'flemish_laws') }}
