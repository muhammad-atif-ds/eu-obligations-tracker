-- Every directive must have sentences. If not, the parser missed its text.
SELECT celex_id
FROM {{ ref('stg_acts') }}
WHERE celex_id NOT IN (SELECT celex_id FROM {{ ref('stg_sentences') }})
