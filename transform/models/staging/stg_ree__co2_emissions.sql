with source as (
    select * from {{ source('ree', 'ree_observations') }}
    where dataset = 'co2_emissions'
)

select
    left(ts_local, 10)::date                         as date_day,
    series_title                                     as technology_es,
    value                                            as emissions_tco2
from source
-- Keep per-technology series only; totals and intensity ratios are recomputed in marts
-- so that every metric has one, testable definition.
where series_title not ilike '%total%'
  and series_title not ilike '%/MWh%'
