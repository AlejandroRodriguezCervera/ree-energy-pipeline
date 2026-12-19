-- Normalise prices to one row per local hour. Before Oct 2025 the market was hourly;
-- afterwards it clears in 15-minute periods, so we average the four quarters.
-- Grouping by UTC hour (not local) keeps the two 02:00 hours of the October DST change apart.
select
    date_trunc('hour', ts_utc)                                         as hour_utc,
    {{ to_local("date_trunc('hour', ts_utc)") }}                       as hour_local,
    avg(price_eur_mwh) filter (where price_type = 'spot')              as spot_eur_mwh,
    avg(price_eur_mwh) filter (where price_type = 'pvpc')              as pvpc_eur_mwh,
    count(*) filter (where price_type = 'spot')                        as spot_intervals
from {{ ref('stg_ree__market_prices') }}
group by 1
