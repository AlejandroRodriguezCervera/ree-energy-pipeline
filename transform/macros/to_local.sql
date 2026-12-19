{#- Convert a naive UTC timestamp to naive Europe/Madrid wall-clock time (DST-aware). -#}
{% macro to_local(ts_utc) -%}
    (({{ ts_utc }} at time zone 'UTC') at time zone '{{ var("local_tz") }}')::timestamp
{%- endmacro %}
