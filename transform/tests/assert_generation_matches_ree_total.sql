-- Reconciliation test: the sum of our per-technology rows must match REE's own
-- "Generación total" within 1%. Catches series silently dropped by the parser or staging.
with ours as (
    select date_day, sum(generation_mwh) as mwh
    from {{ ref('int_generation_by_technology') }}
    group by 1
),
ree as (
    select date_day, generation_mwh as mwh
    from {{ ref('stg_ree__generation') }}
    where is_total
)
select ours.date_day, ours.mwh as ours_mwh, ree.mwh as ree_mwh
from ours
join ree using (date_day)
where abs(ours.mwh - ree.mwh) > 0.01 * abs(ree.mwh)
