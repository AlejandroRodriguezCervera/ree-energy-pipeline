select
    month_start,
    count(*)                                                     as days,
    sum(demand_mwh) / 1e6                                        as demand_twh,
    sum(generation_mwh) / 1e6                                    as generation_twh,
    sum(renewable_share * generation_mwh) / sum(generation_mwh)  as renewable_share,
    sum(solar_share * generation_mwh) / sum(generation_mwh)      as solar_share,
    sum(wind_share * generation_mwh) / sum(generation_mwh)       as wind_share,
    avg(spot_avg_eur_mwh)                                        as spot_avg_eur_mwh,
    avg(pvpc_avg_eur_mwh)                                        as pvpc_avg_eur_mwh,
    avg(spot_intraday_spread_eur_mwh)                            as avg_intraday_spread_eur_mwh,
    sum(zero_or_negative_hours)                                  as zero_or_negative_hours,
    sum(emissions_tco2) / 1e6                                    as emissions_mtco2,
    1000 * sum(emissions_tco2) / sum(generation_mwh)             as carbon_intensity_g_kwh
from {{ ref('fct_market_daily') }}
group by 1
order by 1
