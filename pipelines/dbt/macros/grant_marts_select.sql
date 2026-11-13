{#- Backstop for ALTER DEFAULT PRIVILEGES: marts are dropped and recreated on every run.
    Role names come from coreops_pipelines.dbt_run (PipelineSettings), no defaults. -#}
{% macro grant_marts_select() -%}
    {%- set app = adapter.quote(env_var("COREOPS_APP_ROLE")) -%}
    {%- set bot = adapter.quote(env_var("COREOPS_CHATBOT_ROLE")) -%}
    grant usage on schema marts to {{ app }}, {{ bot }};
    grant select on all tables in schema marts to {{ app }}, {{ bot }};
{%- endmacro %}
