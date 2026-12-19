-- Each obligation together with its sentence, its law and the LLM's answer (if there is one)
SELECT
    obligations.*,
    sentences.article_no,
    sentences.paragraph_no,
    sentences.text,
    sentences.is_amendment,
    acts.title,
    acts.domain,
    acts.url,
    acts.year_adopted,
    answers.is_obligation AS llm_is_obligation,
    answers.addressee AS llm_addressee,
    answers.obligation_type AS llm_obligation_type,
    answers.action AS llm_action,
    answers.deadline AS llm_deadline,
    answers.reason AS llm_reason,
    answers.model AS llm_model
FROM {{ ref('stg_obligations') }} AS obligations
INNER JOIN {{ ref('stg_sentences') }} AS sentences USING (sentence_id)
INNER JOIN {{ ref('stg_acts') }} AS acts ON obligations.celex_id = acts.celex_id
-- An answer only counts if it was given for the current text of the sentence
LEFT JOIN {{ ref('stg_llm_answers') }} AS answers
    ON obligations.sentence_id = answers.sentence_id AND sentences.text = answers.text
