-- The file is in calendar order (May 2008 - Nov 2010) but has no year column.
-- The year goes up each time the month number goes down.
with m as (
    select *,
        list_position(['jan','feb','mar','apr','may','jun','jul','aug','sep','oct','nov','dec'], month_name) as month_num
    from {{ ref('stg_bank_calls') }}
),
flagged as (
    select *, case when month_num < lag(month_num) over (order by call_id) then 1 else 0 end as new_year
    from m
),
dated as (
    select *, 2008 + sum(new_year) over (order by call_id) as call_year from flagged
)
select * exclude (new_year),
    cast(call_year as integer) * 100 + month_num as call_period,
    case
        when call_year * 100 + month_num < 200905 then 'train'
        when call_year * 100 + month_num = 200905 then 'validation'
        else 'test'
    end as time_split
from dated
