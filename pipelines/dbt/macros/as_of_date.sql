{#- The single "today" for every current metric. No default: a missing COREOPS_AS_OF_DATE
    fails the build rather than silently using the current date. -#}
{% macro as_of_date() -%}
    date '{{ env_var("COREOPS_AS_OF_DATE") }}'
{%- endmacro %}

{#- Last purchase date whose delivery and review outcomes count (as-of date - N). -#}
{% macro outcome_mature_through() -%}
    ({{ as_of_date() }} - {{ var("outcome_maturity_days") | int }})
{%- endmacro %}
