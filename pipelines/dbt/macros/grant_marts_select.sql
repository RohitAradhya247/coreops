{% macro grant_marts_select() -%}
    grant usage on schema marts to coreops_app, coreops_chatbot_ro;
    grant select on all tables in schema marts to coreops_app, coreops_chatbot_ro;
{%- endmacro %}
