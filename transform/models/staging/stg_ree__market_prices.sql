-- One row per price series per market interval (hourly, or 15-minute since the
-- October 2025 switch of the Iberian day-ahead market to quarter-hour products).
with source as (
    select * from {{ source('ree', 'ree_observations') }}
    where dataset = 'market_prices'
)

select
    ts_utc,
    {{ to_local('ts_utc') }}                         as ts_local,
    case
        when series_title ilike '%spot%' then 'spot'
        when series_title ilike '%pvpc%' then 'pvpc'
        else 'other'
    end                                              as price_type,
    series_title                                     as source_series,
    value                                            as price_eur_mwh
from source
where value is not null
