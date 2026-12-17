{# A test for text columns: returns the rows where the text is empty or only has spaces. #}
{% test not_blank(model, column_name) %}
    SELECT * FROM {{ model }} WHERE trim({{ column_name }}) = ''
{% endtest %}
