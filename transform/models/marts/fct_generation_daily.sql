with gen as (
    select * from {{ ref('int_generation_by_technology') }}
),
totals as (
    -- Shares are computed over positive output only: pumped-storage and battery charging
    -- appear as negative generation and would otherwise push shares above 100%.
    select date_day, sum(greatest(generation_mwh, 0)) as total_mwh from gen group by 1
)
select
    gen.date_day,
    gen.technology,
    gen.technology_es,
    gen.category,
    gen.is_renewable,
    gen.is_mapped,
    gen.generation_mwh,
    greatest(gen.generation_mwh, 0) / nullif(totals.total_mwh, 0) as share_of_generation
from gen
join totals using (date_day)
