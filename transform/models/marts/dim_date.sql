with bounds as (
    select min(date_day) as lo, max(date_day) as hi from {{ ref('stg_ree__demand') }}
),
days as (
    select unnest(generate_series(lo, hi, interval 1 day))::date as date_day from bounds
)
select
    date_day,
    year(date_day)                                   as year,
    quarter(date_day)                                as quarter,
    month(date_day)                                  as month,
    date_trunc('month', date_day)::date              as month_start,
    isodow(date_day)                                 as iso_weekday,
    isodow(date_day) in (6, 7)                       as is_weekend,
    case
        when month(date_day) in (12, 1, 2) then 'winter'
        when month(date_day) in (3, 4, 5)  then 'spring'
        when month(date_day) in (6, 7, 8)  then 'summer'
        else 'autumn'
    end                                              as season
from days
