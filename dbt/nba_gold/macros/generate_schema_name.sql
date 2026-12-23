{# Use the custom schema name as-is ("gold"), not dbt's default "<target>_gold". #}
{% macro generate_schema_name(custom_schema_name, node) -%}
  {{ custom_schema_name if custom_schema_name else target.schema }}
{%- endmacro %}
