-- One row per sentence in a Flemish law that the Dutch rules see as an obligation
SELECT
    obligations.flemish_obligation_id,
    obligations.flemish_sentence_id,
    obligations.codex_id,
    sentences.article_no,
    sentences.text,
    sentences.is_amendment,
    obligations.addressee AS rule_addressee,
    obligations.obligation_type,
    obligations.deadline_text
FROM {{ source('raw', 'flemish_obligations') }} AS obligations
JOIN {{ source('raw', 'flemish_sentences') }} AS sentences USING (flemish_sentence_id)
