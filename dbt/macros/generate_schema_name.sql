{# Use "silver" and "gold" as they are. By default dbt would name them "main_silver" and "main_gold". #}
{% macro generate_schema_name(custom_schema_name, node) -%}
    {{ custom_schema_name or target.schema }}
{%- endmacro %}

