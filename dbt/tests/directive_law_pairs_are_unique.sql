-- Each directive and Flemish law appear together only once in the linking table.
SELECT celex_id, codex_id
FROM {{ ref('directive_flemish_laws') }}
GROUP BY ALL
HAVING count(*) > 1
