-- Fails if a call-duration column ever reaches the propensity mart.
select column_name from (describe select * from {{ ref('mart_propensity_features') }})
where lower(column_name) similar to '.*(duration|call_seconds).*'
