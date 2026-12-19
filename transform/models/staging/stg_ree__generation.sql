with source as (
    select * from {{ source('ree', 'ree_observations') }}
    where dataset = 'generation_mix'
)

select
    -- Daily values are stamped at local midnight; the date part of the local string is the day.
    left(ts_local, 10)::date                         as date_day,
    series_title                                     as technology_es,
    series_title = 'Generación total'                as is_total,
    series_type                                      as ree_renewable_flag,
    value                                            as generation_mwh,
    percentage                                       as ree_share
from source
