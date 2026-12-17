-- Returns a row, and so fails, when there are no obligations at all
SELECT count(*) AS obligations
FROM {{ ref('obligations') }}
HAVING count(*) = 0
