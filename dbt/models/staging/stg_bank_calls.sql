-- Typed and renamed only; one row per call record. call_seconds is kept here for the leak
-- ablation and must never reach the propensity mart.
select
    cast(row_id as integer)            as call_id,
    cast(age as integer)               as age,
    job, marital, education,
    "default"                          as credit_default,
    housing                            as housing_loan,
    loan                               as personal_loan,
    contact                            as contact_type,
    lower(month)                       as month_name,
    day_of_week,
    cast(duration as integer)          as call_seconds,
    cast(campaign as integer)          as contacts_this_campaign,
    nullif(cast(pdays as integer), 999) as days_since_previous,
    cast(previous as integer)          as previous_contacts,
    poutcome                           as previous_outcome,
    cast("emp.var.rate" as double)     as emp_var_rate,
    cast("cons.price.idx" as double)   as cons_price_idx,
    cast("cons.conf.idx" as double)    as cons_conf_idx,
    cast(euribor3m as double)          as euribor_3m,
    cast("nr.employed" as double)      as nr_employed,
    case when y = 'yes' then 1 else 0 end as subscribed
from {{ source('raw', 'bank') }}
