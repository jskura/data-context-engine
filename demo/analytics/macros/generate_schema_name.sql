{% macro generate_schema_name(custom_schema_name, node) -%}
    {#
        Custom schema name generation for demo_analytics.

        This macro determines the schema name for each model based on:
        - The target environment (dev/prod)
        - The custom schema configured in the model

        In development: schema = target_schema (e.g., demo_analytics_dev)
        In production: schema = target_schema_custom_schema (e.g., demo_analytics_staging)

        This ensures models are organized by layer in production while
        keeping everything in a single schema during development.
    #}

    {%- set default_schema = target.schema -%}

    {%- if custom_schema_name is none -%}
        {{ default_schema }}

    {%- else -%}
        {# In production, use separate schemas per layer #}
        {%- if target.name == 'prod' -%}
            {{ default_schema }}_{{ custom_schema_name | trim }}
        {%- else -%}
            {# In dev/ci, keep everything in target schema for simplicity #}
            {{ default_schema }}
        {%- endif -%}

    {%- endif -%}

{%- endmacro %}
