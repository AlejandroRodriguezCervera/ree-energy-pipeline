{#- Fails for every calendar day missing between the min and max of a date column. -#}
{% test no_date_gaps(model, column_name) %}
with bounds as (
    select min({{ column_name }}) as lo, max({{ column_name }}) as hi from {{ model }}
),
calendar as (
    select unnest(generate_series(lo, hi, interval 1 day))::date as d from bounds
)
select d as missing_date
from calendar
where d not in (select distinct {{ column_name }} from {{ model }})
{% endtest %}
