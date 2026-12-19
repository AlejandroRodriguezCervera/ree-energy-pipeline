with source as (
    select * from {{ source('ree', 'ree_observations') }}
    where dataset = 'demand'
)

select
    left(ts_local, 10)::date                         as date_day,
    value                                            as demand_mwh
from source
where series_title ilike 'demanda%'
