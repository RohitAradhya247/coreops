{#- The approved window flag, from a purchase DATE:
      launch_2016          before core_window_start
      core                 core_window_start .. as-of date (inclusive)
      censored_tail_2018   after the as-of date
    Used in two places only: per order in int_orders__windowed and per calendar day in
    dim_date. Everything else reads those columns. -#}
{% macro window_period(purchase_date) -%}
    case
        when {{ purchase_date }} < date '{{ var("core_window_start") }}' then 'launch_2016'
        when {{ purchase_date }} <= {{ as_of_date() }} then 'core'
        else 'censored_tail_2018'
    end
{%- endmacro %}
