-- Every complete day must have 23, 24 or 25 priced hours (DST days included).
-- The latest day is excluded because it may still be in progress.
{{ config(severity='warn') }}
select date_day, priced_hours
from {{ ref('fct_market_daily') }}
where priced_hours is not null
  and priced_hours not between 23 and 25
  and date_day < (select max(date_day) from {{ ref('fct_market_daily') }})
