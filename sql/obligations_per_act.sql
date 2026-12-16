-- One row per directive, with its number of obligations. Directives without any show 0.
CREATE OR REPLACE TABLE gold.obligations_per_act AS
SELECT
    acts.celex_id,
    acts.title,
    acts.domain,
    year(acts.date_adopted) AS year_adopted,
    count(obligations.obligation_id) AS obligations,
    count(*) FILTER (WHERE obligations.addressee = 'member_state') AS for_member_states,
    count(*) FILTER (WHERE obligations.addressee = 'business') AS for_businesses,
    count(*) FILTER (WHERE obligations.obligation_type = 'reporting') AS reporting
FROM silver.acts AS acts
LEFT JOIN gold.obligations AS obligations USING (celex_id)
GROUP BY ALL
ORDER BY obligations DESC;
