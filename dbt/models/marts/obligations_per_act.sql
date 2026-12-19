-- One row per directive, with its number of obligations. Directives without any show 0.
SELECT
    acts.celex_id,
    acts.title,
    acts.domain,
    acts.year_adopted,
    count(obligations.obligation_id) AS obligations,
    count(*) FILTER (WHERE obligations.addressee = 'member_state') AS for_member_states,
    count(*) FILTER (WHERE obligations.addressee = 'business') AS for_businesses,
    count(*) FILTER (WHERE obligations.obligation_type = 'reporting') AS reporting,
    count(*) FILTER (WHERE obligations.llm_is_obligation) AS confirmed_by_llm
FROM {{ ref('stg_acts') }} AS acts
LEFT JOIN {{ ref('int_obligations_with_context') }} AS obligations USING (celex_id)
GROUP BY ALL
