-- No obligation may get lost on the way from the rules to the two final tables
WITH totals AS (
    SELECT
        (SELECT count(*) FROM {{ ref('stg_obligations') }}) AS from_rules,
        (SELECT count(*) FROM {{ ref('obligations') }}) AS in_obligations,
        (SELECT sum(obligations) FROM {{ ref('obligations_per_act') }}) AS in_summary
)
SELECT * FROM totals
WHERE from_rules != in_obligations OR from_rules != in_summary
