-- The table behind the dashboard: one row per obligation, ready to use without joins
SELECT
    obligation_id,
    sentence_id,
    celex_id,
    title,
    domain,
    year_adopted,
    article_no,
    paragraph_no,
    text,
    addressee,
    obligation_type,
    deadline_text,
    is_amendment,
    method,
    confidence,
    url
FROM {{ ref('int_obligations_with_context') }}
