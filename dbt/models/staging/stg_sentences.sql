SELECT
    sentence_id,
    celex_id,
    CAST(article_no AS INTEGER) AS article_no,
    paragraph_no,  -- stays text, because "2a" is possible
    text,
    is_amendment
FROM {{ source('raw', 'sentences') }}
