-- One row per day: the analytical "wide table" behind the dashboard.
with prices as (
    select
        date_day,
        avg(spot_eur_mwh)                                        as spot_avg_eur_mwh,
        min(spot_eur_mwh)                                        as spot_min_eur_mwh,
        max(spot_eur_mwh)                                        as spot_max_eur_mwh,
        avg(pvpc_eur_mwh)                                        as pvpc_avg_eur_mwh,
        count(*) filter (where is_zero_or_negative_price)        as zero_or_negative_hours,
        count(spot_eur_mwh)                                      as priced_hours
    from {{ ref('fct_prices_hourly') }}
    group by 1
),
mix as (
    select
        date_day,
        sum(greatest(generation_mwh, 0))                                        as generation_mwh,
        sum(greatest(generation_mwh, 0)) filter (where is_renewable)            as renewable_mwh,
        sum(greatest(generation_mwh, 0)) filter (where category = 'Solar')      as solar_mwh,
        sum(greatest(generation_mwh, 0)) filter (where category = 'Wind')       as wind_mwh,
        sum(greatest(generation_mwh, 0)) filter (where category = 'Fossil')     as fossil_mwh,
        sum(greatest(generation_mwh, 0)) filter (where category = 'Nuclear')    as nuclear_mwh,
        sum(greatest(generation_mwh, 0)) filter (where technology_es = 'Ciclo combinado')
                                                                                as gas_cc_mwh
    from {{ ref('fct_generation_daily') }}
    group by 1
),
co2 as (
    select date_day, sum(emissions_tco2) as emissions_tco2
    from {{ ref('stg_ree__co2_emissions') }}
    group by 1
)
select
    d.date_day,
    d.year,
    d.month,
    d.month_start,
    d.is_weekend,
    d.season,
    dem.demand_mwh,
    mix.generation_mwh,
    mix.renewable_mwh / nullif(mix.generation_mwh, 0)            as renewable_share,
    mix.solar_mwh / nullif(mix.generation_mwh, 0)                as solar_share,
    mix.wind_mwh / nullif(mix.generation_mwh, 0)                 as wind_share,
    mix.fossil_mwh / nullif(mix.generation_mwh, 0)               as fossil_share,
    mix.nuclear_mwh / nullif(mix.generation_mwh, 0)              as nuclear_share,
    mix.gas_cc_mwh / nullif(mix.generation_mwh, 0)               as gas_cc_share,
    co2.emissions_tco2,
    -- grams of CO2eq per kWh generated (= tCO2/MWh * 1000)
    1000 * co2.emissions_tco2 / nullif(mix.generation_mwh, 0)    as carbon_intensity_g_kwh,
    p.spot_avg_eur_mwh,
    p.spot_min_eur_mwh,
    p.spot_max_eur_mwh,
    p.spot_max_eur_mwh - p.spot_min_eur_mwh                      as spot_intraday_spread_eur_mwh,
    p.pvpc_avg_eur_mwh,
    p.zero_or_negative_hours,
    p.priced_hours
from {{ ref('dim_date') }} d
left join {{ ref('stg_ree__demand') }} dem using (date_day)
left join mix using (date_day)
left join co2 using (date_day)
left join prices p using (date_day)
