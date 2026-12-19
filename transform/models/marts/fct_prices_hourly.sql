select
    hour_utc,
    hour_local,
    hour_local::date                                 as date_day,
    hour(hour_local)                                 as hour_of_day,
    spot_eur_mwh,
    pvpc_eur_mwh,
    spot_eur_mwh <= 0                                as is_zero_or_negative_price,
    spot_intervals
from {{ ref('int_prices_hourly') }}
