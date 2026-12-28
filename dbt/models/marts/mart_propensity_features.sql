-- No call_seconds (known only after the call) and no month (a stand-in for time with one training year).
select
    call_id, call_period, time_split,
    age, job, marital, education, credit_default, housing_loan, personal_loan,
    contact_type, day_of_week, contacts_this_campaign,
    case when days_since_previous is null then 0 else 1 end as contacted_before,
    previous_contacts, previous_outcome,
    emp_var_rate, cons_price_idx, cons_conf_idx, euribor_3m, nr_employed,
    subscribed
from {{ ref('int_bank_calendar') }}
order by call_id
