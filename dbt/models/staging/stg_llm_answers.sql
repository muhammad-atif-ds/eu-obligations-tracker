-- The LLM's answer for each sentence
SELECT
    sentence_id,
    text,
    model,
    prompt_version,
    is_obligation,
    addressee,
    obligation_type,
    action,
    deadline,
    reason
FROM {{ source('raw', 'llm_answers') }}
