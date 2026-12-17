-- Each obligation together with its sentence and its law
SELECT
    obligations.*,
    sentences.article_no,
    sentences.paragraph_no,
    sentences.text,
    sentences.is_amendment,
    acts.title,
    acts.domain,
    acts.url,
    acts.year_adopted
FROM {{ ref('stg_obligations') }} AS obligations
INNER JOIN {{ ref('stg_sentences') }} AS sentences USING (sentence_id)
INNER JOIN {{ ref('stg_acts') }} AS acts ON obligations.celex_id = acts.celex_id
