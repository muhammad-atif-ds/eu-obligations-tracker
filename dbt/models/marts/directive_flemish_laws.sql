-- One row per directive and Flemish law that puts it (partly) into Flemish law.
-- EUR-Lex sometimes lists the same law twice for one directive: such rows become one.
SELECT
    acts.celex_id,
    acts.title AS directive_title,
    acts.domain,
    laws.codex_id,
    laws.title AS law_title,
    laws.law_type,
    laws.date_made,
    laws.date_published,
    laws.in_force,
    min(measures.found_by) AS found_by,
    min(measures.word_overlap) AS word_overlap,
    count(*) AS eurlex_entries,
    laws.url AS law_url,
    acts.url AS directive_url
FROM {{ ref('stg_belgian_measures') }} AS measures
JOIN {{ ref('stg_flemish_laws') }} AS laws USING (codex_id)
JOIN {{ ref('stg_acts') }} AS acts USING (celex_id)
WHERE NOT laws.is_federal
GROUP BY ALL
