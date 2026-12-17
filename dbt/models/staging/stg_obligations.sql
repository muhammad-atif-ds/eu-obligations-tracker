SELECT
    obligation_id,
    sentence_id,
    celex_id,
    addressee,
    obligation_type,
    deadline_text,
    method,
    confidence
FROM {{ source('raw', 'obligations') }}
