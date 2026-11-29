{% macro safe_duration_min(start_ts, end_ts) %}
    CASE
        WHEN {{ start_ts }} IS NOT NULL
         AND {{ end_ts }} IS NOT NULL
         AND {{ end_ts }} > {{ start_ts }}
        THEN EXTRACT(EPOCH FROM ({{ end_ts }} - {{ start_ts }})) / 60.0
        ELSE NULL
    END
{% endmacro %}
