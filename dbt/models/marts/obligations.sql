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
    url,
    -- The LLM's check. Empty when the LLM has not answered yet (or is switched off).
    -- Sentences the LLM rejects are kept and marked, so a person can still review them.
    llm_is_obligation,
    llm_addressee,
    llm_obligation_type,
    llm_action,
    llm_deadline,
    llm_reason,
    llm_model
FROM {{ ref('int_obligations_with_context') }}
