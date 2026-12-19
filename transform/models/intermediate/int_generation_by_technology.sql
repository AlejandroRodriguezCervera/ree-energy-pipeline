-- Attach the curated technology dimension. Unknown names (REE occasionally adds series,
-- e.g. batteries in 2024) fall back to the API's own renewable flag so nothing is lost.
select
    g.date_day,
    g.technology_es,
    coalesce(t.technology_en, g.technology_es)                         as technology,
    coalesce(t.category, 'Unmapped')                                   as category,
    coalesce(t.is_renewable, g.ree_renewable_flag = 'Renovable')       as is_renewable,
    t.technology_es is not null                                        as is_mapped,
    g.generation_mwh
from {{ ref('stg_ree__generation') }} g
left join {{ ref('technologies') }} t using (technology_es)
where not g.is_total
