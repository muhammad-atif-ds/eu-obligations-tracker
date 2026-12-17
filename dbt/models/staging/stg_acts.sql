SELECT
    celex_id,
    title,
    act_type,
    CAST(date_adopted AS DATE) AS date_adopted,
    year(date_adopted) AS year_adopted,
    domain,
    url,
    ingested_at
FROM {{ source('raw', 'acts') }}
